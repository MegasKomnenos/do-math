"""Small synthetic records derived from CLI implementations, not live limits."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cli_adapter import UsageLimit, build_command, detect_usage_limit, provider_for_model


KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 10, 21, 18, 0, tzinfo=KST).timestamp()


def refusal(info=None):
    return {"type": "assistant", "is_api_error_message": True,
            "api_error": "usage_limit_reached",
            "api_error_params": {"rate_limit_info": info}}


# The stream of a review on claude-fable-5-2 that the Fable limit refused at its first request, on 12 December
# 2026 at 12:14 KST (session s1929af795f3248b6ab521ebdd67e770d of the research happy-ending-20261212), with the
# fields that are read here, as the CLI wrote them. resetsAt is 18 December, 10:00 KST, the reset its message
# names. Nine such reviews were refused while the runner held every Claude model on a block of the provider with
# a fallback wait, and Opus took reviews once the operator moved the role there.
FABLE_REFUSED_AT = 1797045298.505
FABLE_RESET = 1797555600
FABLE_LINE = "You've hit your Fable limit \u00b7 resets Dec 18, 10am (Asia/Seoul)"
FABLE_LIMIT = [
    {"type": "system", "subtype": "init", "model": "claude-fable-5-2"},
    {"type": "rate_limit_event", "rate_limit_info": {
        "status": "rejected", "resetsAt": FABLE_RESET, "rateLimitType": "seven_day_overage_included",
        "overageStatus": "rejected", "overageDisabledReason": "org_level_disabled", "isUsingOverage": False,
        "unifiedWindows": {
            "seven_day": {"utilization": 0.94, "resetsAt": FABLE_RESET, "status": "allowed_warning",
                          "surpassedThreshold": 0.75},
            "seven_day_overage_included": {"utilization": 1, "resetsAt": FABLE_RESET, "status": "rejected",
                                           "surpassedThreshold": 1}}},
     "written_at": "2026-12-12T03:14:58.505Z"},
    {"type": "assistant", "parent_tool_use_id": None, "timestamp": "2026-12-12T03:14:58.505Z",
     "message": {"model": "<synthetic>", "role": "assistant", "content": [{"type": "text", "text": (
         FABLE_LINE + ". Switch to another model, or manage usage credits at "
         "https://claude.ai/settings/usage?from=cc_cli_limit_message, to continue.")}]},
     "error": "rate_limit", "is_api_error_message": True, "api_error_status": 429,
     "api_error": "usage_limit_reached",
     "api_error_params": {"rate_limit_info": {
         "status": "rejected", "resetsAt": FABLE_RESET, "rateLimitType": "seven_day_overage_included",
         "overageStatus": "rejected", "overageDisabledReason": "org_level_disabled", "isUsingOverage": False},
         "plan_limit_line": FABLE_LINE}},
    {"type": "result", "subtype": "success", "is_error": True, "terminal_reason": "api_error",
     "api_error": "usage_limit_reached", "total_cost_usd": 0, "modelUsage": {},
     "result": FABLE_LINE + ". Switch to another model, or manage usage credits at "
               "https://claude.ai/settings/usage?from=cc_cli_limit_message, to continue."},
]


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root / "stdout.jsonl"
        self.err = self.root / "stderr.log"

    def detect(self, provider, rows, *, stderr=b"", **kwargs):
        self.out.write_bytes("\n".join(
            row if isinstance(row, str) else json.dumps(row) for row in rows
        ).encode("utf-8"))
        self.err.write_bytes(stderr)
        return detect_usage_limit(provider, self.out, self.err, now=NOW,
                                  fallback_seconds=600, local_timezone=KST, **kwargs)

    def test_commands_preserve_paths_and_explicit_selection(self):
        workdir = self.root / "session 研究 é"  # non-ASCII on purpose: cwd must survive resolve() and argv
        codex = build_command(self.root / "program files" / "codex.exe",
                              "codex/gpt-6.1-sol", "high", workdir)
        self.assertEqual(codex.provider, "codex")
        self.assertEqual(codex.argv[0], str(self.root / "program files" / "codex.exe"))
        self.assertEqual(codex.argv[codex.argv.index("--cd") + 1], str(workdir.resolve()))
        self.assertEqual(codex.argv[codex.argv.index("--sandbox") + 1], "danger-full-access")
        self.assertEqual(codex.argv[-1], "-")
        # The runtime reads what the CLI prints as one JSON event on each line: the conversation to resume, whether
        # the session did anything, a usage limit and a refusal. These arguments make the CLI run once and print that.
        self.assertEqual(codex.argv[1], "exec")
        self.assertIn("--json", codex.argv)
        configs = [codex.argv[i + 1] for i, arg in enumerate(codex.argv) if arg == "-c"]
        self.assertEqual(tomllib.loads("\n".join(configs)),
                         {"model_reasoning_effort": "high", "approval_policy": "never"})
        self.assertEqual(codex.argv[codex.argv.index("--model") + 1], "gpt-6.1-sol")
        claude = build_command("claude.exe", "claude/sonnet", "max", workdir)
        self.assertEqual(claude.provider, "claude")
        self.assertEqual(claude.cwd, workdir.resolve())
        self.assertEqual(claude.argv[claude.argv.index("--effort") + 1], "max")
        self.assertIn("--print", claude.argv)
        self.assertEqual(claude.argv[claude.argv.index("--output-format") + 1], "stream-json")
        self.assertIn("--verbose", claude.argv)
        self.assertIn("--dangerously-skip-permissions", claude.argv)
        self.assertNotIn("--bare", claude.argv)
        self.assertEqual(claude.argv[claude.argv.index("--model") + 1], "sonnet")
        for model in ("claude/opus", "claude/fable", "claude/claude-sonnet-example"):
            self.assertEqual(provider_for_model(model), "claude")
        for model in ("unmapped-model", "gpt-6.1-sol", "sonnet", "codex/", "claude/ "):
            with self.assertRaises(ValueError):
                provider_for_model(model)
        custom = build_command("codex.exe", "codex/vendor/model", "high", workdir)
        self.assertEqual(custom.argv[custom.argv.index("--model") + 1], "vendor/model")
        with self.assertRaisesRegex(ValueError, "Unsupported Claude effort: 'ultra'"):
            build_command("claude.exe", "claude/sonnet", "ultra", workdir)
        # An executable or an effort that a settings file leaves blank is refused when the settings are read.
        for cli, effort, reason in ((" ", "high", "cli_path must be a nonempty executable path or name"),
                                    ("codex.exe", " ", "effort must be a nonempty string"),
                                    ("codex.exe", 5, "effort must be a nonempty string")):
            with self.subTest(cli=cli, effort=effort), self.assertRaisesRegex(ValueError, reason):
                build_command(cli, "codex/gpt-6.1-sol", effort, workdir)

    def test_codex_explicit_date_and_stderr(self):
        message = "You’ve hit your usage limit. Try again at Oct 22nd, 2026 7:11 PM."
        limit = self.detect("codex", [], stderr=json.dumps(
            {"type": "turn.failed", "error": {"message": message}}
        ).encode())
        self.assertEqual(limit.retry_at, datetime(2026, 10, 22, 19, 11, tzinfo=KST).timestamp())
        self.assertEqual(limit.source, "provider")

    def test_codex_time_only_requires_same_date_session(self):
        rows = [{"type": "error", "message":
                 "You've hit your usage limit for GPT. Switch models, or try again at 7:11 PM."}]
        known = self.detect("codex", rows, session_started_at=NOW - 60)
        self.assertEqual(known.retry_at, NOW + 71 * 60)
        for started in (None, NOW - 24 * 3600, NOW + 60):
            with self.subTest(started=started):
                limit = self.detect("codex", rows, session_started_at=started)
                self.assertEqual((limit.retry_at, limit.source), (NOW + 600, "fallback"))

    def test_codex_unknown_and_expired_times_keep_signal(self):
        for message in (
            "Your workspace is out of credits. Add credits to continue.",
            "You hit your spend cap set in your workspace. Increase your spend cap to continue.",
            "You’ve hit your usage limit. Try again later.",
            "You’ve hit your usage limit. Try again at Oct 20th, 2026 7:11 PM.",
            "You’ve hit your usage limit. Try again at Oct 32nd, 2026 7:11 PM.",
            "You’ve hit your usage limit. Try again at Oct 22nd, 2026 13:11 PM.",
        ):
            with self.subTest(message=message):
                limit = self.detect("codex", [{"type": "error", "message": message}])
                self.assertEqual((limit.retry_at, limit.source), (NOW + 600, "fallback"))

    def test_claude_windows_and_ordinary_overage(self):
        info = {"status": "rejected", "rateLimitType": "five_hour",
                "resetsAt": NOW + 3600, "isUsingOverage": False,
                "unifiedWindows": {"seven_day": {"resetsAt": NOW + 86400}}}
        limit = self.detect("claude", [refusal(info)])
        self.assertEqual((limit.retry_at, limit.source), (NOW + 3600, "provider"))
        info.update(overageStatus="rejected", overageResetsAt=NOW + 1800)
        self.assertEqual(self.detect("claude", [refusal(info)]).retry_at, NOW + 1800)
        for change in ({"limitScope": "group_pool"},
                       {"overageResetsAt": NOW - 1}, {"isUsingOverage": True}):
            with self.subTest(change=change):
                limit = self.detect("claude", [refusal(info | change)])
                self.assertEqual((limit.retry_at, limit.source), (NOW + 600, "fallback"))
        # Where the account cannot use overage, only the window's own reset frees it.
        limit = self.detect("claude", [refusal(info | {"overageDisabledReason": "org_level_disabled"})])
        self.assertEqual((limit.retry_at, limit.source), (NOW + 3600, "provider"))

    def test_claude_bad_or_missing_info_does_not_erase_refusal(self):
        for info in (None, [], {"status": []},
                     {"status": "rejected", "rateLimitType": []},
                     *({"status": "rejected", "rateLimitType": "five_hour", "resetsAt": value}
                       for value in (None, "tomorrow", [], {}, True, float("inf"), NOW - 1, 10**400))):
            with self.subTest(info=info):
                limit = self.detect("claude", [refusal(info)])
                self.assertEqual((limit.retry_at, limit.source), (NOW + 600, "fallback"))

    def test_quotes_warnings_generic_429_and_partial_logs_are_not_limits(self):
        quote = "You've hit your usage limit. Try again at 7:11 PM."
        rows = ["plain diagnostic", "{incomplete", "[]", "null", "42",
                {"type": "item.completed", "item": {"text": quote}},
                {"type": "assistant", "message": {"content": quote}},
                {"type": "user", "message": {"content": json.dumps(refusal())}},
                {"type": "error", "message": "429 rate_limit_reached"},
                {"type": "turn.failed", "error": []},
                {"type": "assistant", "error": "rate_limit", "is_api_error_message": True},
                {"type": "assistant", "is_api_error_message": False,
                 "api_error": "usage_limit_reached"},
                *({"type": "rate_limit_event", "rate_limit_info": {"status": status,
                    "isUsingOverage": True, "overageStatus": "allowed"}}
                  for status in ("allowed", "allowed_warning", "rejected"))]
        for provider in ("codex", "claude"):
            self.assertIsNone(self.detect(provider, rows, stderr=b"\xff\nERROR: quoted text\n"))
        # Unknown and duplicate keys follow ordinary json.loads semantics.
        rows.append('{"unknown":1,"unknown":2,"type":"error",'
                    '"message":"Your workspace is out of credits."}')
        self.assertEqual(self.detect("codex", rows).source, "fallback")
        rows.append(refusal())
        self.assertEqual(self.detect("claude", rows).source, "fallback")

    def test_a_claude_refusal_that_a_response_to_the_session_follows_did_not_end_the_turn(self):
        # The CLI writes an error of the API into the stream where it occurs, that of a sub-agent included,
        # and the turn can go on after it. The forms below are those of such a turn's stream: a response of a model
        # names that model, a message of the CLI's own names `<synthetic>`, and an event of a sub-agent names
        # the tool call that started the agent.
        def response(model="claude-model", parent=None, **extra):
            return {"type": "assistant", "parent_tool_use_id": parent,
                    "message": {"model": model, "role": "assistant", "content": [{"type": "text", "text": "A step."}]},
                    **extra}
        early = refusal({"status": "rejected", "rateLimitType": "seven_day_sonnet", "resetsAt": NOW + 86400})
        late = refusal({"status": "rejected", "rateLimitType": "five_hour", "resetsAt": NOW + 1800})
        result = {"type": "result", "subtype": "success", "is_error": False}
        # The session was answered after the refusal, so the turn went on and nothing is to be waited for.
        self.assertIsNone(self.detect("claude", [early, response(), result]))
        # A refusal after the last response to the session is the one that counts, with its own deadline.
        self.assertEqual(self.detect("claude", [early, response(), late]).retry_at, NOW + 1800)
        self.assertEqual(self.detect("claude", [response(), early]).retry_at, NOW + 86400)
        # What follows the refusal without being a response of a model to the session leaves it in force: the
        # response to a sub-agent, a message of the CLI's own, an error of the API, and the result of the turn.
        for later in (response(parent="toolu_1"), response(model="<synthetic>"),
                      response(model="<synthetic>", is_api_error_message=True, api_error="stream_idle_timeout"),
                      {"type": "assistant", "message": {"content": "A step."}}, result):
            with self.subTest(later=later):
                self.assertEqual(self.detect("claude", [early, later]).retry_at, NOW + 86400)
        # Codex has no such rule: its refusal counts wherever it stands in the stream.
        rows = [{"type": "error", "message": "You've hit your usage limit. Try again later."},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "A step."}}]
        self.assertEqual(self.detect("codex", rows).source, "fallback")

    def test_the_recorded_fable_limit_is_a_limit_of_fable_until_the_reset_it_names(self):
        def detect(rows, model="claude/claude-fable-5-2"):
            self.out.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
            self.err.write_bytes(b"")
            return detect_usage_limit("claude", self.out, self.err, now=FABLE_REFUSED_AT + 5,
                                      fallback_seconds=600, model=model)

        # The record of the refusal gives the reset: overage is disabled, so the window's own reset frees Fable.
        # The window counts some models alone, so the limit is Fable's and not the account's.
        self.assertEqual(detect(FABLE_LIMIT), UsageLimit(FABLE_RESET, "provider", "model"))
        # The CLI's words alone say the same: they name the model, and the reset in Seoul time.
        refused = json.loads(json.dumps(FABLE_LIMIT[2]))
        del refused["api_error_params"]["rate_limit_info"]
        self.assertEqual(detect([refused]), UsageLimit(FABLE_RESET, "provider", "model"))
        del refused["api_error_params"]["plan_limit_line"]
        self.assertEqual(detect([refused]), UsageLimit(FABLE_RESET, "provider", "model"))
        # Words that name another model and a window of the account make a limit of the account.
        self.assertEqual(detect([refused], model="claude/claude-opus-5-5").scope, "provider")
        # A sub-agent can use Fable while the parent runs on Opus.
        self.assertIsNone(detect([{**refused, "parent_tool_use_id": "toolu_1"}],
                                 model="claude/claude-opus-5-5"))
        account = json.loads(json.dumps(FABLE_LIMIT[2]))
        account["api_error_params"]["rate_limit_info"]["rateLimitType"] = "seven_day"
        account["api_error_params"]["plan_limit_line"] = "You've hit your limit \u00b7 resets Dec 18, 10am (Asia/Seoul)"
        account["message"]["content"][0]["text"] = "You've hit your limit"
        self.assertEqual(detect([account]), UsageLimit(FABLE_RESET, "provider", "provider"))

    def test_claude_limit_scope_by_window_and_by_the_model_named(self):
        def scope(info, text, model):
            row = refusal(info)
            row["api_error_params"]["plan_limit_line"] = text
            return self.detect("claude", [row], model=model).scope

        five_hour = {"status": "rejected", "rateLimitType": "five_hour", "resetsAt": NOW + 3600}
        self.assertEqual(scope(five_hour, "You've hit your usage limit", "claude/claude-opus-5-5"), "provider")
        self.assertEqual(scope(five_hour, "You've hit your session limit", "claude/sonnet"), "provider")
        self.assertEqual(scope(five_hour, "Opus weekly limit reached", "claude/claude-opus-5-5"), "model")
        self.assertEqual(scope(five_hour, "You've hit your Opus limit", "claude/opus"), "model")
        for window in ("seven_day_opus", "seven_day_sonnet", "seven_day_overage_included"):
            with self.subTest(window=window):
                self.assertEqual(scope({**five_hour, "rateLimitType": window}, "", "claude/opus"), "model")
        # Without the session's model only the window can say that a limit is one model's.
        self.assertEqual(scope(five_hour, "You've hit your Opus limit", None), "provider")
        # A sub-agent that met the limit of its own model says nothing of the session's model; one that met the
        # limit of the account says that the account is at its limit.
        agent = refusal({**five_hour, "rateLimitType": "seven_day_overage_included"})
        agent["parent_tool_use_id"] = "toolu_1"
        self.assertIsNone(self.detect("claude", [agent], model="claude/claude-opus-5-5"))
        agent["api_error_params"]["rate_limit_info"]["rateLimitType"] = "seven_day"
        self.assertEqual(self.detect("claude", [agent], model="claude/claude-opus-5-5").scope, "provider")

    def test_claude_reset_from_the_cli_s_words(self):
        # NOW is 21 October 2026, 18:00 in Seoul. The refusal's own `timestamp` dates the words; a refusal read
        # some hours after it was written still names the reset of that day.
        def reset(text, written=None):
            row = refusal(None)
            row["api_error_params"]["plan_limit_line"] = text
            if written is not None:
                row["timestamp"] = datetime.fromtimestamp(written, timezone.utc).isoformat()
            limit = self.detect("claude", [row])
            return limit.retry_at if limit.source == "provider" else None

        def at(month, day, hour, minute=0, year=2026, zone=KST):
            return datetime(year, month, day, hour, minute, tzinfo=zone).timestamp()

        self.assertEqual(reset("You've hit your limit \u00b7 resets 7pm (Asia/Seoul)"), at(10, 21, 19))
        self.assertEqual(reset("You've hit your limit \u00b7 resets 3pm (Asia/Seoul)"), at(10, 22, 15))
        self.assertEqual(reset("You've hit your limit \u00b7 resets 7:30pm"), at(10, 21, 19, 30))
        self.assertEqual(reset("You've hit your limit \u00b7 resets 9am (UTC)"), at(10, 22, 9, zone=timezone.utc))
        self.assertEqual(reset("You've hit your limit \u00b7 resets Oct 25, 10am (Asia/Seoul)"), at(10, 25, 10))
        self.assertEqual(reset("You've hit your limit \u00b7 resets Oct 25 at 10am (Asia/Seoul)"), at(10, 25, 10))
        self.assertEqual(reset("You've hit your weekly limit \u00b7 resets November 2, 1am"), at(11, 2, 1))
        # Written at 17:00 and read at 18:00: "7pm" is that day's, and a reset that has passed is unknown.
        self.assertEqual(reset("You've hit your limit \u00b7 resets 7pm (Asia/Seoul)", NOW - 3600), at(10, 21, 19))
        self.assertIsNone(reset("You've hit your limit \u00b7 resets 5:30pm (Asia/Seoul)", NOW - 3600))
        # A date that has passed, a time that no clock shows, a month, a date or a zone that does not exist, and
        # words without a reset leave the reset unknown.
        for text in ("You've hit your limit \u00b7 resets Oct 20, 10am (Asia/Seoul)",
                     "You've hit your limit \u00b7 resets 13pm", "You've hit your limit \u00b7 resets 7:75pm",
                     "You've hit your limit \u00b7 resets Foo 3, 10am", "You've hit your limit \u00b7 resets Feb 30, 10am",
                     "You've hit your limit \u00b7 resets 7pm (Mars/Olympus)", "You've hit your limit",
                     "You've hit your limit \u00b7 resets soon"):
            with self.subTest(text=text):
                self.assertIsNone(reset(text))

    def test_claude_reset_year_across_the_new_year(self):
        def reset(text, now):
            row = refusal(None)
            row["api_error_params"]["plan_limit_line"] = text
            self.out.write_text(json.dumps(row), encoding="utf-8")
            self.err.write_bytes(b"")
            limit = detect_usage_limit("claude", self.out, self.err, now=now, fallback_seconds=600,
                                       local_timezone=KST)
            return limit.retry_at if limit.source == "provider" else None

        december = datetime(2026, 12, 30, 12, 0, tzinfo=KST).timestamp()
        self.assertEqual(reset("resets Jan 2, 10am", december), datetime(2027, 1, 2, 10, 0, tzinfo=KST).timestamp())
        january = datetime(2027, 1, 1, 12, 0, tzinfo=KST).timestamp()
        self.assertIsNone(reset("resets Dec 31, 10am", january))  # passed the day before, not a year ahead

    def test_codex_limit_of_one_model_and_of_the_account(self):
        def detect(message):
            return self.detect("codex", [{"type": "error", "message": message}], model="codex/gpt-5.3-codex-spark")

        model = detect("You\u2019ve hit your usage limit for GPT-5.3-Codex-Spark. Switch to another model now, "
                       "or try again at Oct 22nd, 2026 7:11 PM.")
        self.assertEqual(model, UsageLimit(datetime(2026, 10, 22, 19, 11, tzinfo=KST).timestamp(), "provider", "model"))
        self.assertEqual(detect("You've hit your usage limit for GPT-5.3-Codex-Spark. Switch to another model now, "
                                "or try again later."), UsageLimit(NOW + 600, "fallback", "model"))
        for message in ("You've hit your usage limit. Try again at Oct 22nd, 2026 7:11 PM.",
                        "You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit "
                        "https://chatgpt.com/settings/usage to purchase more credits or try again later.",
                        "Your workspace is out of credits. Add credits to continue.",
                        "You hit your spend cap set in your workspace. Increase your spend cap to continue."):
            with self.subTest(message=message):
                self.assertEqual(detect(message).scope, "provider")

    def test_multiple_refusals_and_io_errors(self):
        # The latest deadline is kept, whether it is the first, the last or neither of the refusals read.
        rows = [refusal({"status": "rejected", "rateLimitType": "five_hour",
                         "resetsAt": NOW + offset}) for offset in (1800, 3600, 900)]
        self.assertEqual(self.detect("claude", rows).retry_at, NOW + 3600)
        with self.assertRaises(FileNotFoundError):
            detect_usage_limit("claude", self.root / "missing", self.err,
                               now=NOW, fallback_seconds=600)


if __name__ == "__main__":
    unittest.main()
