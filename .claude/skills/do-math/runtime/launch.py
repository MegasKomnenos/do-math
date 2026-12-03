"""Worker CLI configuration, separate from the operator's instructions and hooks, and the messages sent
into a worker while one of its turns runs."""
import calendar
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from cli_adapter import Command, build_command, codex_home
from message_hook import DELIVERED, WAITING
from runtime_support import popen_options, read_json, write_json


CONTEXT_WINDOW = 1_000_000
# The suffix by which a model name selects its context window on the Claude CLI. A worker is launched with
# `[1m]`, the window of CONTEXT_WINDOW, whatever suffix its model was given (worker_command), and a light
# session is launched without one (light.command).
WINDOW_SUFFIX = re.compile(r'\[(?:1m|200k)\]$', re.IGNORECASE)
# The size at which the CLI is asked to compact the conversation of a session that is sent no message and so
# still has a compaction (worker_command, worker_environment). The Claude CLI takes it as given. The Codex CLI
# compacts at nine tenths of the largest window its model list gives the model where that is less, as it is
# for the models of that list today (CODEX_WINDOW_FACTOR).
AUTO_COMPACT_TOKENS = 950_000
# The size of a Claude session's context, in tokens, at which its host sends it the message that asks it to
# decide its ending and, where its work is to go on, to hand its task over to a new session (ending.run_turn).
# Such a session runs with compaction off, so the room it has for that is the rest of CONTEXT_WINDOW. In the
# running research the context of the 186 sessions that were sent the present text grew by at most 133,196
# tokens from 800,000 to their end, so 840,000 would have left each of them at least 26,804 tokens of the window.
CONTEXT_MESSAGE_TOKENS = 840_000
# The same size for a Codex session, which the user who runs these researches set. What such a session has
# after it is what its provider still accepts. The provider's list gave the models 872,000 tokens when this
# was written; on 3 December 2026 a conversation of gpt-6.2-astra, at low effort, went on through a request of
# 909,007 tokens and was refused one of about 950,100. That leaves 92,000 tokens by the list and at least
# 129,007 by that run, beside the 133,196 of the comment above. The run was not repeated at the effort the
# sessions work at.
CODEX_CONTEXT_MESSAGE_TOKENS = 780_000
# What the largest window in the Codex CLI's model list is multiplied by for a session that receives messages
# (codex_model_list). The CLI compacts a conversation that is about to pass nine tenths of that window, however
# large a window and a compaction limit it is asked for: with a list that gave a model 40,000 tokens, a
# conversation was compacted between a request of 35,731 tokens and the next (CLI 0.173.0). The conversation
# of such a session is not to be shortened, as a Claude session's is not, so the point is put beyond what the
# provider accepts, which then is what ends a conversation that fills (retention.context_limit).
CODEX_WINDOW_FACTOR = 2
# The provider's limit on the output of one response, its reasoning included, for the models a worker is
# launched with: the most the CLI can be given, where its own default is lower. A long reasoning response
# must not end the turn, and one that reaches the cap is discarded and ends it (retention.output_limit).
MAX_OUTPUT_TOKENS = 128_000
# Milliseconds the Claude CLI waits for an MCP server to start before beginning the turn without it.
# Its default is about 30 seconds; sixteen literature servers starting at once took up to 41 (measured).
MCP_STARTUP_MS = 180_000
# The limit, in milliseconds, after which the Claude CLI in print mode stops background tasks that are
# still running once the main agent's turn has ended; the CLI's message names this variable, and its
# default is ten minutes. In the sessions of two instances the CLI did so when sub-agents were the only
# background work the main agent had left (32 of 35 stops). A main agent that had left a shell command
# of its own running was not stopped, twelve times for up to 45 minutes. 16 of 22 failed reviews ended
# this way: the reviewer ended its turn to wait, and ten minutes later its three sub-reviewers were
# stopped. A sub-agent that finishes while the CLI still runs starts the main agent's next turn (120
# cases), so two hours is meant to give sub-agents that time. Whether the CLI honours a value other
# than 0 has not been observed.
BACKGROUND_WAIT_MS = 7_200_000
# The longest time limit, in milliseconds, that a Claude worker may give one command of its Bash tool. The
# CLI's own is ten minutes, and a command that runs longer is moved to the background (measured on CLI
# 2.1.332: it goes on, and the session is told when it ends). A search of the canon waits for its answer, and
# its answer took longer than ten minutes when many searches were asked at once, so a session is to wait for
# it in one call (reference/canon.md, "How the answer reaches you"). Two hours is the CLI's own ceiling for a
# command that runs in the background; the tool description then states it as the longest limit. The default
# limit is left as it is, two minutes, so that a command given without a limit is still moved to the
# background after two minutes.
SHELL_MAX_TIMEOUT_MS = 7_200_000


def toml(value):
    if isinstance(value, dict):
        return '{' + ', '.join(json.dumps(k) + ' = ' + toml(v) for k, v in value.items()) + '}'
    if isinstance(value, list):
        return '[' + ', '.join(toml(v) for v in value) + ']'
    return json.dumps(value, ensure_ascii=False)


# The model list the runner gives the Codex CLI of a session that receives messages, and the record of what
# was read and what was given, both in the session folder (codex_model_list).
CODEX_MODELS = 'codex-models.json'
CODEX_WINDOW = 'codex-window.json'
# Seconds the CLI is given to bring its model list up to date before a launch (codex_refresh). It answered
# within a second where it was measured, from its provider or from a list it had fetched in the last minutes.
CODEX_REFRESH_SECONDS = 30
# The oldest list, in seconds, from which a session is given its entry once the CLI has been told to bring the
# list up to date. The CLI fetches anew a list that is older than five minutes, so an older one after that
# command was not brought up to date, whatever the command ended with.
CODEX_LIST_SECONDS = 3600
# How often the list is asked for and read before a launch is given up, and the seconds between two tries: the
# CLI rewrites the file while others read it, and its provider can fail to answer once.
CODEX_LIST_TRIES = 3
CODEX_LIST_PAUSE = 2
HOOK = Path(__file__).with_name('message_hook.py')
# What the interpreter is given to run in place of HOOK itself. The CLI ends a turn, and reports the turn
# as a success, when a hook of this event exits with code 2, and that is the code the interpreter gives
# when it cannot open the script it is told to run. Given this text, it opens the script itself, and a
# script that is missing or that fails ends it with code 1, which the CLI passes over.
HOOK_STARTER = "import sys;exec(open(sys.argv[1],encoding='utf-8').read())"
_last_sent = 0


def open_messages(session):
    """Make the folders of a session that is to receive messages while one of its turns runs. The runner
    does this at dispatch for every session it launches. No other session has them, and no other session is
    sent a message: a session of the paper command or of the finalize pipeline has none."""
    (Path(session) / WAITING / DELIVERED).mkdir(parents=True)


def receives_messages(session):
    return (Path(session) / WAITING).is_dir()


def send_message(session, sender, text):
    """Leave a message for a session that receives messages, from 'runner' or from 'operator'; returns its file.

    The session's hook (message_hook.py) hands it over after the session's next tool calls. The
    file appears whole, so the hook never reads half a message, and its name sorts by the time of sending,
    so messages are handed over in the order in which they were sent."""
    global _last_sent
    # Later than every message this process has sent, also where the clock has not moved between two.
    _last_sent = max(time.time_ns(), _last_sent + 1)
    path = Path(session) / WAITING / f'{_last_sent:020d}-{os.urandom(4).hex()}.json'
    write_json(path, {'from': sender, 'at': time.time(), 'text': text})
    return path


def codex_refresh(executable):
    """Have the Codex CLI bring its list of models up to date, by the command with which it prints that list.

    The CLI keeps the list it last fetched from its provider as `models_cache.json` in its folder and fetches
    it anew when it starts with a list older than a few minutes. A CLI that is given a list of the runner's
    own (codex_model_list) does not: with every session of a machine launched in that way the file would stay
    as it was, and each session would be given an entry of that age. `codex debug models` fetches it without
    a request to a model (seen on CLI 0.173.0: the file was rewritten once it was older than five minutes).
    What the command prints is not used. It adds to each entry the instructions as the CLI would make them
    up, and a CLI given an entry with those sends other instructions than it does by itself.

    ValueError where the CLI cannot be started, does not end in time or ends with an error."""
    try:
        done = subprocess.run([os.fspath(executable), 'debug', 'models'], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=CODEX_REFRESH_SECONDS,
                              **popen_options())
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f'the Codex CLI did not bring its model list up to date (`{executable} debug models`: '
                         f'{type(exc).__name__}: {exc})') from None
    if done.returncode:
        said = done.stderr.decode('utf-8', errors='replace').strip()[-500:]
        raise ValueError(f'the Codex CLI did not bring its model list up to date (`{executable} debug models` '
                         f'ended with code {done.returncode}: {said})')


def codex_listed(executable, name):
    """The Codex CLI's list of models, brought up to date, and the largest window it gives the model `name`.

    ValueError where the CLI does not bring its list up to date (codex_refresh), or the list cannot be read,
    is older than CODEX_LIST_SECONDS all the same, does not hold exactly one entry for the model, gives the
    model no window as a positive whole number, or gives it one that a session's conversation would fill
    before its host has asked it to decide its ending (CODEX_CONTEXT_MESSAGE_TOKENS)."""
    codex_refresh(executable)
    source = codex_home() / 'models_cache.json'
    try:
        listed = json.loads(source.read_text(encoding='utf-8'))
        entries = [entry for entry in listed['models'] if isinstance(entry, dict) and entry.get('slug') == name]
        fetched = listed['fetched_at']
        age = time.time() - calendar.timegm(time.strptime(fetched[:19], '%Y-%m-%dT%H:%M:%S'))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f'the model list of the Codex CLI, {source}, could not be read as a list of models with '
                         f'the time at which it was fetched ({type(exc).__name__}: {exc}); a Codex session is '
                         'given the entry of its model from that list') from None
    if age > CODEX_LIST_SECONDS:
        raise ValueError(f'the model list of the Codex CLI, {source}, was fetched at {fetched}, '
                         f'{int(age // 60)} minutes ago, although the CLI was told to bring it up to date; a Codex '
                         'session is not given an entry of that age')
    if len(entries) != 1:
        raise ValueError(f'the model list of the Codex CLI, {source}, holds {len(entries)} entries for the model '
                         f'{name}; a Codex session is given the one entry of its model from that list')
    window = entries[0].get('max_context_window')
    if type(window) is not int or window < 1:
        raise ValueError(f'the model list of the Codex CLI, {source}, gives the model {name} no largest window '
                         f'as a positive whole number (max_context_window: {window!r}); the runner raises that '
                         'value for a Codex session and passes the rest of the list on')
    if window <= CODEX_CONTEXT_MESSAGE_TOKENS:
        raise ValueError(f'the model list of the Codex CLI, {source}, gives the model {name} a window of {window} '
                         f'tokens, and a Codex session is asked to decide its ending at '
                         f'{CODEX_CONTEXT_MESSAGE_TOKENS} (CODEX_CONTEXT_MESSAGE_TOKENS in launch.py): its '
                         'conversation would fill before it is asked')
    return listed, window


def codex_model_list(executable, model, session):
    """Write the model list that the Codex CLI of a session that receives messages is given, and return its
    path and the window it gives the model.

    The CLI takes from its model list the largest window a model may be given, holds a requested window to
    it, and compacts a conversation before that window is full (CODEX_WINDOW_FACTOR). No option moves that
    point; a list given in the place of the CLI's own does (`model_catalog_json`). So the list written here
    is the CLI's own list as it stands at this launch, `models_cache.json` in the CLI's folder, brought up to
    date first (codex_listed), with one value changed: that window in the entry of the session's model,
    multiplied by CODEX_WINDOW_FACTOR. Everything else is the provider's, the instructions of each model
    among it, and is passed on as it stands, so the list is read anew for every turn and never kept.

    What was read and what was given is left beside the list as CODEX_WINDOW: the provider's window is what
    the session host states to the session when its conversation is nearly full (ending.context_message),
    and the file shows an operator what the latest turn of a session ran with.

    ValueError where the list cannot be had in the form the runner reads, after CODEX_LIST_TRIES tries: the
    CLI or its provider did not answer, the list has changed its form, or the provider has withdrawn the
    model or narrowed its window. A session launched all the same would run with a window nobody chose. The
    runner records the error as that of a launch that failed (Runner.dispatch), and a session host as a
    conversation that could not be resumed (ending.supervise)."""
    name = model.partition('/')[2] if model.startswith('codex/') else model
    for attempt in range(1, CODEX_LIST_TRIES + 1):
        try:
            listed, window = codex_listed(executable, name)
            break
        except ValueError:
            if attempt == CODEX_LIST_TRIES:
                raise
            time.sleep(CODEX_LIST_PAUSE)
    raised = window * CODEX_WINDOW_FACTOR
    path = Path(session) / CODEX_MODELS
    write_json(path, {'models': [{**entry, 'max_context_window': raised}
                                 if isinstance(entry, dict) and entry.get('slug') == name else entry
                                 for entry in listed['models']]})
    write_json(Path(session) / CODEX_WINDOW, {
        'model': name, 'source': str(codex_home() / 'models_cache.json'), 'fetched_at': listed['fetched_at'],
        'client_version': listed.get('client_version'), 'window': window, 'given': raised})
    return path, raised


def codex_window(session):
    """The window that the provider's list gave the model of a Codex session when the command of its latest turn
    was made (codex_model_list)."""
    return read_json(Path(session) / CODEX_WINDOW)['window']


def codex_hooks(session):
    """The hooks of a Codex session that receives messages, as the options that give them to the CLI.

    Two events start message_hook.py: the end of each tool call, at which it hands the session the messages
    that wait, and the moment before a compaction, at which it ends the turn. `additionalContextLimit` 0 has
    the CLI pass on whatever the hook returns; its own measure is a count of tokens that it estimates, and
    the hook keeps one batch of messages to a size of its own (message_hook.WHOLE).

    The CLI gives the command to a shell, on Windows to PowerShell (`pwsh -NoProfile -Command`, seen on CLI
    0.173.0), which runs a program named in quotes only after `&`, and takes what stands between single
    quotes as it is."""
    words = [sys.executable, '-I', '-c', HOOK_STARTER, str(HOOK), str(Path(session).resolve())]
    if os.name == 'nt':
        command = '& ' + ' '.join("'" + word.replace("'", "''") + "'" for word in words)
    else:
        command = shlex.join(words)
    hook = {'type': 'command', 'command': command, 'timeout': 60}
    return ['--enable', 'hooks', '--dangerously-bypass-hook-trust',
            '-c', 'hooks.PostToolUse=' + toml([{'hooks': [{**hook, 'additionalContextLimit': 0}]}]),
            '-c', 'hooks.PreCompact=' + toml([{'hooks': [hook]}])]


def worker_command(executable, model, effort, session, servers=None, *, resume_id=None, withheld=()):
    """The command of one worker session. `withheld` names tools of the Claude CLI that the session is
    launched without; the research roles are launched with none withheld."""
    base = build_command(executable, model, effort, session)
    argv = list(base.argv)
    servers = servers or {}
    if base.provider == 'codex':
        options = ['--ignore-user-config', '--ignore-rules', '-c', 'project_doc_max_bytes=0', '-c', 'developer_instructions=""',
                   '--enable', 'skip_host_skill_discovery', '-c', 'web_search="live"']
        told = receives_messages(session)
        if told:
            # Its host tells this session when its conversation is nearly full, and its task then goes on in a
            # new session (ending.CONTEXT_MESSAGE). The CLI therefore does not replace its conversation with a
            # summary: its compaction point is put out of reach, and a hook ends the turn should it be reached.
            # --ignore-user-config above keeps the operator's own configuration out, and the CLI was seen to take
            # no hooks from a project folder above the Git repository in which the session runs, which the
            # instance is (CLI 0.173.0). The hooks given here are then the only ones, and they run without the
            # trust that the CLI otherwise wants recorded for a hook.
            models, window = codex_model_list(executable, model, session)
            options += ['-c', f'model_context_window={window}', '-c', 'model_catalog_json=' + toml(models.as_posix()),
                        *codex_hooks(session)]
        else:
            # A session that cannot be sent that message: a compaction is its only way past the limit.
            options += ['-c', f'model_context_window={CONTEXT_WINDOW}',
                        '-c', f'model_auto_compact_token_limit={AUTO_COMPACT_TOKENS}']
        for name in ('memories', 'plugins', 'apps', 'multi_agent') + (() if told else ('hooks',)):
            options += ['--disable', name]
        # The CLI splits dotted override paths literally; quoted path components
        # become part of a server's name. Supply the whole TOML table instead.
        options += ['-c', 'mcp_servers=' + toml(servers)]
        # Codex accepts options before the stdin positional argument.
        argv[-1:-1] = options
    else:
        model_index = argv.index('--model') + 1
        argv[model_index] = WINDOW_SUFFIX.sub('', argv[model_index]) + '[1m]'
        config = Path(session) / 'worker-settings.json'
        settings = {'autoMemoryEnabled': False, 'claudeMdExcludes': ['**'], 'enabledPlugins': {}}
        if receives_messages(session):
            # The worker's one hook. With hooks on, --setting-sources '' below is what keeps the hooks of the
            # operator's project and account out. -I keeps the folder in which the hook is started off the
            # interpreter's module path, so that no file of the session is loaded in place of a library module.
            settings['hooks'] = {'PostToolBatch': [{'hooks': [{
                'type': 'command', 'command': sys.executable,
                'args': ['-I', '-c', HOOK_STARTER, str(HOOK), str(base.cwd)]}]}]}
        else:
            settings['disableAllHooks'] = True
        write_json(config, settings)
        mcp = Path(session) / 'worker-mcp.json'
        write_json(mcp, {'mcpServers': servers})
        argv += ['--setting-sources', '', '--settings', str(config), '--disable-slash-commands',
                 '--strict-mcp-config', '--mcp-config', str(mcp), '--no-chrome']
        if withheld:
            argv += ['--disallowedTools', ','.join(withheld)]
    if resume_id is not None:
        from uuid import UUID
        resume_id = str(UUID(resume_id))
        if base.provider == 'codex':
            argv[-1:] = ['resume', resume_id, '-']
        else:
            argv += ['--resume', resume_id]
    return Command(base.provider, argv, base.cwd)


def worker_environment(session=None):
    """The environment of a worker's CLI. `session` is the session folder of a worker of the runner; a
    session of the paper command or of the finalize pipeline has none to give."""
    environment = dict(os.environ)
    for key in ('CODEX_THREAD_ID', 'CODEX_SESSION_ID', 'CLAUDE_CODE_SESSION_ID', 'CLAUDECODE'):
        environment.pop(key, None)
    # Worker context policy is explicit, independent of the operator's shell.
    for key in ('CLAUDE_CODE_DISABLE_1M_CONTEXT', 'CLAUDE_AUTOCOMPACT_PCT_OVERRIDE',
                'CLAUDE_CODE_AUTO_COMPACT_WINDOW', 'DISABLE_AUTO_COMPACT', 'DISABLE_COMPACT',
                'BASH_DEFAULT_TIMEOUT_MS'):
        environment.pop(key, None)
    if session is not None and receives_messages(session):
        # Its host tells this session when its context is nearly full, and its task then goes on in a new
        # session (ending.CONTEXT_MESSAGE). The CLI therefore does not replace its conversation with a summary.
        environment['DISABLE_AUTO_COMPACT'] = '1'
    else:
        # A session that cannot be sent that message: a compaction is its only way past the limit.
        environment['CLAUDE_CODE_AUTO_COMPACT_WINDOW'] = str(AUTO_COMPACT_TOKENS)
    environment['CLAUDE_CODE_MAX_OUTPUT_TOKENS'] = str(MAX_OUTPUT_TOKENS)
    environment['MCP_TIMEOUT'] = str(MCP_STARTUP_MS)
    environment['CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS'] = str(BACKGROUND_WAIT_MS)
    environment['BASH_MAX_TIMEOUT_MS'] = str(SHELL_MAX_TIMEOUT_MS)
    return environment
