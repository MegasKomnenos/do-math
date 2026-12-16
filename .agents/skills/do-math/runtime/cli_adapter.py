"""Base CLI commands and account usage-limit detection. Worker isolation is in launch.py."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
import json
import math
import os
from pathlib import Path
import re
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

Provider = Literal["codex", "claude"]
PathLike = str | os.PathLike[str]


@dataclass(frozen=True)
class Command:
    provider: Provider
    argv: list[str]
    cwd: Path


@dataclass(frozen=True)
class UsageLimit:
    retry_at: float  # UTC Unix seconds
    source: Literal["provider", "fallback"]
    # "model" where the limit counts the use of the session's model alone, so that the provider's other models
    # still take sessions; "provider" where it is a limit of the account as a whole.
    scope: Literal["provider", "model"] = "provider"


def codex_home() -> Path:
    """The folder in which the Codex CLI keeps its files: the list of its models (launch.codex_model_list)
    and the transcripts of its conversations (retention.codex_transcripts)."""
    return Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex')))


def provider_for_model(model: str) -> Provider:
    """Use the explicit protocol provider; leave model availability to the CLI."""
    if isinstance(model, str):
        provider, separator, name = model.partition("/")
        if provider in ("codex", "claude") and separator and name.strip():
            return provider
    raise ValueError(f"Expected codex/<model> or claude/<model>: {model!r}")


def build_command(
    cli_path: PathLike, model: str, effort: str, cwd: PathLike
) -> Command:
    """Build an unattended command for a new conversation; caller supplies stdin and log files.

    The native conversation persists: retention copies its transcript and the session
    host resumes it (launch.py), so no ephemeral or no-persistence flag is set here."""
    provider = provider_for_model(model)
    model = model.partition("/")[2]
    executable = os.fspath(cli_path)
    if not isinstance(executable, str) or not executable.strip():
        raise ValueError("cli_path must be a nonempty executable path or name")
    if not isinstance(effort, str) or not effort.strip():
        raise ValueError("effort must be a nonempty string")
    workdir = Path(cwd).resolve()
    if provider == "codex":
        argv = [
            executable, "exec", "--model", model,
            "-c", "model_reasoning_effort=" + json.dumps(effort),
            "-c", 'approval_policy="never"',
            "--sandbox", "danger-full-access", "--cd", str(workdir),
            "--skip-git-repo-check", "--color", "never",
            "--json", "-",
        ]
    else:
        if effort not in ("low", "medium", "high", "xhigh", "max"):
            raise ValueError(f"Unsupported Claude effort: {effort!r}")
        argv = [
            executable, "--print", "--model", model, "--effort", effort,
            "--dangerously-skip-permissions", "--permission-prompts", "none",
            "--input-format", "text",
            "--output-format", "stream-json", "--verbose",
        ]
    return Command(provider, argv, workdir)


_CODEX_LIMIT = re.compile(
    r"^(?:You've hit your usage limit\b|Your workspace is out of credits\b|"
    r"You hit your spend cap\b)", re.IGNORECASE
)
# The Codex CLI names the model when the limit is that of one model ("You've hit your usage limit for
# <model>. Switch to another model now, or try again at ..."), and names none for a limit of the account.
_CODEX_MODEL_LIMIT = re.compile(r"^You've hit your usage limit for\b", re.IGNORECASE)
_RETRY = re.compile(
    r"\btry again at (?:(?P<month>[A-Za-z]{3}) (?P<day>\d{1,2})"
    r"(?:st|nd|rd|th), (?P<year>\d{4}) )?"
    r"(?P<hour>\d{1,2}):(?P<minute>\d{2}) (?P<ampm>AM|PM)(?=\.|\s|$)",
    re.IGNORECASE,
)
# The reset that the Claude CLI writes into its message of a usage limit, as "You've hit your Fable limit ·
# resets Dec 18, 10am (Asia/Seoul)" or "resets 3pm": a date without a year or no date, a time on a 12-hour
# clock, and the time zone in which the CLI read the time.
_CLAUDE_RESET = re.compile(
    r"\bresets (?:(?P<month>[A-Za-z]{3})[a-z]*\.? (?P<day>\d{1,2})(?:st|nd|rd|th)?(?:,| at)? )?"
    r"(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))? ?(?P<ampm>am|pm)\b(?: \((?P<zone>[^()]+)\))?",
    re.IGNORECASE,
)
_MONTHS = {name: i for i, name in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1
)}
_WINDOWS = ("five_hour", "seven_day", "seven_day_opus", "seven_day_sonnet",
            "seven_day_overage_included")
# The windows of the Claude API that count the use of some models alone. Their refusal leaves the account's
# other models free: in one research, the window seven_day_overage_included refused Fable ("You've hit your
# Fable limit") while the account's seven_day window still allowed requests, and Opus sessions ran.
_MODEL_WINDOWS = ("seven_day_opus", "seven_day_sonnet", "seven_day_overage_included")


def _epoch(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = float(value)
        if not math.isfinite(result):
            return None
        datetime.fromtimestamp(result, timezone.utc)
        return result
    except (ValueError, OverflowError, OSError):
        return None


def _wall(year: int, month: int, day: int, hour: int, minute: int,
          zone: tzinfo | None) -> float | None:
    """The instant at which a clock in `zone` (None: this host's) shows this time, or None where the time does
    not exist or the clock shows it twice: a nonexistent or ambiguous DST time is unknown. Raises ValueError
    for a date or a time that no calendar has."""
    wall = datetime(year, month, day, hour, minute)
    candidates = set()
    for fold in (0, 1):
        stamp = wall.replace(tzinfo=zone, fold=fold).timestamp()
        if datetime.fromtimestamp(stamp, zone).replace(tzinfo=None) == wall:
            candidates.add(stamp)
    return candidates.pop() if len(candidates) == 1 else None


def _hour(match: re.Match) -> int | None:
    """The hour of a 12-hour clock with its AM or PM, on a 24-hour clock, or None where it is no such hour."""
    hour = int(match["hour"])
    if not 1 <= hour <= 12:
        return None
    return hour % 12 + (12 if match["ampm"].upper() == "PM" else 0)


def _codex_reset(
    message: str, now: float, started: float | None, zone: tzinfo | None
) -> float | None:
    match = _RETRY.search(message)
    if match is None:
        return None
    try:
        if match["year"]:
            year, month, day = (int(match["year"]), _MONTHS[match["month"].lower()],
                                int(match["day"]))
        else:
            # No per-event timestamp is provided by Codex exec. The entire
            # session must fit in one local date to infer the missing date.
            today = datetime.fromtimestamp(now, zone).date()
            if started is None or datetime.fromtimestamp(started, zone).date() != today:
                return None
            year, month, day = today.year, today.month, today.day
        hour = _hour(match)
        if hour is None:
            return None
        return _wall(year, month, day, hour, int(match["minute"]), zone)
    except (KeyError, ValueError, OverflowError, OSError):
        pass
    return None


def _claude_text_reset(text: str, seen: float, local: tzinfo | None) -> float | None:
    """The reset that the Claude CLI's message of a usage limit names, or None.

    `seen` is when the refusal came, in Unix seconds. The message gives no year, and may give no date: the
    date is the one nearest to `seen` that shows the month and the day, and without them the first time
    after `seen` at which the clock shows that time. The time zone is the one the message names in
    parentheses, and this host's (`local`, None for the current one) where it names none."""
    match = _CLAUDE_RESET.search(text)
    if match is None:
        return None
    try:
        zone = ZoneInfo(match["zone"].strip()) if match["zone"] else local
        hour, minute = _hour(match), int(match["minute"] or 0)
        if hour is None or minute > 59:
            return None
        when = datetime.fromtimestamp(seen, zone)
        if match["month"]:
            month, day = _MONTHS[match["month"].lower()], int(match["day"])
            stamps = []
            for year in (when.year - 1, when.year, when.year + 1):
                try:
                    stamps.append(_wall(year, month, day, hour, minute, zone))
                except ValueError:  # February 29 of a year that has none
                    pass
            stamps = [stamp for stamp in stamps if stamp is not None]
            return min(stamps, key=lambda stamp: abs(stamp - seen)) if stamps else None
        for days in (0, 1, 2):
            date = when.date() + timedelta(days=days)
            stamp = _wall(date.year, date.month, date.day, hour, minute, zone)
            if stamp is not None and stamp > seen:
                return stamp
    except (KeyError, ValueError, OverflowError, OSError, ZoneInfoNotFoundError):
        pass
    return None


def _claude_reset(info: object, now: float) -> float | None:
    """The reset that the record of a refused request gives, or None.

    Where the account cannot use usage beyond its plan, `overageDisabledReason` says why, and only the reset of
    the window that refused frees the account. A research met this: its refusals named "org_level_disabled",
    and their `resetsAt` was the reset the CLI's message named. A spending cap of a member or of a group
    (`limitScope`, `overageScope`) and an overage in use recover by rules that the record does not state."""
    if not isinstance(info, dict) or info.get("status") != "rejected":
        return None
    if any(info.get(key) is not None for key in ("limitScope", "overageScope")) or (
            info.get("isUsingOverage") is not None and info.get("isUsingOverage") is not False):
        return None
    kind = info.get("rateLimitType")
    if info.get("overageDisabledReason") is not None:
        if kind in _WINDOWS:
            return _epoch(info.get("resetsAt"))
    elif info.get("overageStatus") == "rejected" and kind in (*_WINDOWS, "overage"):
        values = [info[key] for key in ("resetsAt", "overageResetsAt")
                  if info.get(key) is not None]
        stamps = [_epoch(value) for value in values]
        # This is the ordinary overage rejection's earliest recovery branch.
        # Do not discard an expired/bad earlier value and pick a later window.
        if stamps and all(stamp is not None and stamp > now for stamp in stamps):
            return min(stamps)
    elif (kind in _WINDOWS and info.get("overageStatus") is None
          and info.get("overageResetsAt") is None):
        return _epoch(info.get("resetsAt"))
    return None


def _claude_limit_text(event: dict, params: dict) -> str:
    """The words in which the Claude CLI reported a usage limit: the line it shows for the plan's limit
    (`plan_limit_line`) and the text of its message, each on a line of its own."""
    parts = [params.get("plan_limit_line")]
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        parts.append(content)
    elif isinstance(content, list):
        parts += [block.get("text") for block in content if isinstance(block, dict)]
    return "\n".join(part for part in parts if isinstance(part, str))


def _claude_seen(event: dict, now: float) -> float:
    """When the CLI wrote an event, by its `timestamp`, or `now` where the event gives no time that can be
    read or gives one later than `now`."""
    try:
        written = datetime.fromisoformat(event.get("timestamp"))
        if written.tzinfo is None:
            return now
        stamp = written.timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return now
    return stamp if stamp <= now else now


def _claude_model_limit(info: object, text: str, model: str | None) -> bool:
    """Whether a Claude usage limit is that of the session's model alone: the window that refused counts
    the use of some models alone, or the CLI's words name the model, as in "You've hit your Fable limit"
    for the model claude-fable-5-2 or "Opus weekly limit" for claude/opus."""
    if isinstance(info, dict) and info.get("rateLimitType") in _MODEL_WINDOWS:
        return True
    if not model:
        return False
    name = model.partition("/")[2] or model
    words = {word for word in re.findall(r"[a-z]+", name.lower()) if len(word) > 1 and word != "claude"}
    return any(re.search(rf"\b{word}(?: \w+)? limit\b", text, re.IGNORECASE) for word in words)


def codex_error_message(event: dict) -> object:
    """The message of a failure that a Codex stream event reports, or None for any other event.

    An `error` event carries the message itself, and a `turn.failed` event carries it under `error`.
    The usage-limit detection below and retention.refusal both read this rule here, so a change of
    the stream's form is one edit."""
    if event.get("type") == "error":
        return event.get("message")
    error = event.get("error")
    if event.get("type") == "turn.failed" and isinstance(error, dict):
        return error.get("message")
    return None


def claude_answer(event: dict) -> bool:
    """Whether a Claude stream event is a response that a model gave to the session itself.

    A message that the CLI writes itself, as it does to report an error of the API, names the
    model `<synthetic>`. An event of a sub-agent names the tool call that
    started the agent. The usage-limit detection below, retention.refusal and
    command_sessions.stopped_by_safeguard read this rule here."""
    message = event.get("message")
    return (event.get("type") == "assistant" and not event.get("is_api_error_message")
            and not event.get("parent_tool_use_id") and isinstance(message, dict)
            and isinstance(message.get("model"), str) and message["model"] != "<synthetic>")


def stream_event(line: str) -> dict | None:
    """The JSON object that one line of a file written by a CLI holds, or None where it holds none.

    A CLI writes one JSON object on each line of its stream and of its transcript, and whatever it
    prints on each line of its error log. A line that is no JSON, that holds JSON other than an
    object, or whose JSON is nested more deeply than the decoder follows is passed over. The
    usage-limit detection below, retention.events and retention.conversation read this rule here,
    so every reader of such a file passes over the same lines."""
    try:
        event = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return event if isinstance(event, dict) else None


def detect_usage_limit(
    provider: Provider,
    stdout_path: PathLike,
    stderr_path: PathLike,
    *,
    now: float,
    fallback_seconds: float,
    session_started_at: float | None = None,
    local_timezone: tzinfo | None = None,
    model: str | None = None,
) -> UsageLimit | None:
    """Read finished logs; return no signal or a UTC deadline with its scope. Never sleep.

    Times are Unix seconds. local_timezone=None uses the CLI host's current
    local timezone. session_started_at permits same-date Codex time inference.
    File errors propagate as OSError. Malformed log records are ignored.
    See the operating guide for provider waits and model fallback.

    The reset is the one the provider's record of the refusal gives, else the one the CLI's message names,
    else unknown (`fallback`). A limit has the scope `model` where it counts the use of `model`, the
    session's model, alone: the Codex CLI then names a model in its message, and for Claude the refusing
    window counts some models alone or the message names the model (_claude_model_limit). Every other
    limit is one of the account, the scope `provider`. A limit of one model taken for one of the account
    would keep every other model of the provider from work until its reset, as a Fable limit once held
    Opus sessions for hours; a limit of the account taken for one of a model costs one refused session on
    each further model, each of which then sets its own block.

    A Claude refusal counts when no response of a model to the session itself follows it in
    the stream. The CLI writes an error of the API into the stream where it occurs, that of a
    sub-agent included, and the turn can go on after it: in the streams of one research a
    turn of a session went on to its end after such an error of its own, and another after a
    refusal that a sub-agent met. A response that follows shows that the turn went on, so
    the refusal before it did not end the turn and keeps no session from the provider. A
    provider that is at its limit refuses the session's next request as well, and that refusal
    is then the last.
    """
    if session_started_at is not None and session_started_at > now:
        # The clock moved back during the session, so no date is inferred.
        session_started_at = None

    result = None
    for path in (stdout_path, stderr_path):
        with open(path, encoding="utf-8", errors="replace") as stream:
            for line in stream:
                event = stream_event(line)
                if event is None:
                    continue
                reset = None
                if provider == "codex":
                    message = codex_error_message(event)
                    words = message.strip().replace("\u2019", "'") if isinstance(message, str) else ""
                    if not _CODEX_LIMIT.match(words):
                        continue
                    reset = _codex_reset(message, now, session_started_at, local_timezone)
                    scope = "model" if _CODEX_MODEL_LIMIT.match(words) else "provider"
                else:
                    if claude_answer(event):
                        result = None
                        continue
                    if not (event.get("type") == "assistant"
                            and event.get("is_api_error_message") is True
                            and event.get("api_error") == "usage_limit_reached"):
                        continue
                    params = event.get("api_error_params")
                    params = params if isinstance(params, dict) else {}
                    info = params.get("rate_limit_info")
                    text = _claude_limit_text(event, params)
                    reset = _claude_reset(info, now)
                    if reset is None or reset <= now:
                        reset = _claude_text_reset(text, _claude_seen(event, now), local_timezone)
                    child = event.get("parent_tool_use_id")
                    if child and any(_claude_model_limit(None, text, family)
                                     for family in ("opus", "sonnet", "haiku", "fable")):
                        continue
                    scope = "model" if _claude_model_limit(info, text, model) else "provider"
                    if scope == "model" and child:
                        # A sub-agent met the limit of its own model, which says nothing of the session's.
                        continue
                known = reset is not None and reset > now
                candidate = UsageLimit(reset if known else now + fallback_seconds,
                                       "provider" if known else "fallback", scope)
                # Multiple genuine refusals can describe separate windows.
                if result is None or candidate.retry_at > result.retry_at:
                    result = candidate
    return result
