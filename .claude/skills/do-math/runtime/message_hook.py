"""Deliver queued messages after the main session's tool calls.

launch.py sets up WAITING and writes one JSON file per message with the sender in
`from` and the message in `text`. DELIVERED records which files the hook picked up.
The hook moves a file before returning the text to the CLI. That move alone tells
the operator neither how much reached the session nor whether it acted on it.
The CLI stream can omit hook results. retention.conversation includes messages
from supported events when the native transcript is available.

Claude runs the hook after each batch of tool calls and Codex after each call.
Load the instance check only when there is work to do. Avoid exit code 2.
Claude would end the turn and report success. Codex would replace the tool
result with the hook's output.

The Codex CLI starts it at one more event, before it would put a summary in the place of the conversation
(hold). The conversation of a session that receives messages is not shortened, so the hook ends the turn
there.
"""
import json
import os
import sys
import time

WAITING = 'messages'
DELIVERED = 'delivered'  # a folder inside WAITING
# The Claude CLI passes on what a hook returns whole only up to this many characters. A longer text it writes
# to a file, and the session receives the path with the first 2,000 characters and is not asked to read the
# file. The Codex CLI is told to pass on whatever this hook returns (launch.codex_hooks), and has a measure
# of its own otherwise; one batch of messages keeps to this size on either.
WHOLE = 10_000
# A message as a session is handed it: its text under a line that names its sender. The operator's `message`
# command measures this text against WHOLE (runner.main).
HANDED = 'Message from the %s for this session:\n%s'
# The events at which a CLI starts this file to hand messages over, as each names itself to the hook: the
# Claude CLI after a batch of tool calls, the Codex CLI after one tool call.
HANDING = ('PostToolBatch', 'PostToolUse')
# The event at which the Codex CLI starts it before a compaction, and the file the hook leaves in the folder
# of the running turn when it has ended the turn there (retention.context_limit reads it).
COMPACTING = 'PreCompact'
HELD = 'context-limit.json'


def check_instance(session):
    """A running CLI can invoke a newly installed hook through its original path."""
    parent = os.path.dirname(os.path.abspath(session))
    instance = os.path.dirname(parent)
    if os.path.basename(parent) == 'sessions' or os.path.isfile(os.path.join(instance, 'instance.json')):
        from runtime_support import require_current_instance
        require_current_instance(instance)


def deliver(session):
    """Move the messages that wait for a session to DELIVERED, oldest first, and return their texts as one
    text, each under a line that names its sender; None when none was moved. A message that cannot be read
    or moved now, as while another process holds its file, stays where it waits, with those after it, so
    that none is handed over before one that was sent earlier. So does a message that would carry the text
    past WHOLE, with those after it: they are handed over after a later batch, so that no message is cut
    because another waited with it. A message that is longer than WHOLE by itself is handed over alone. A
    file that does not hold a message is passed over.

    A session can have concurrent hooks. Serialize pickup across processes, including
    the directory listing, so a later hook never returns a message already moved."""
    waiting = os.path.join(session, WAITING)
    if not any(name.endswith('.json') for name in os.listdir(waiting)):
        return None
    check_instance(session)
    from runtime_support import InstanceLock
    try:
        with InstanceLock(os.path.join(waiting, 'pickup.lock'), 'message delivery', wait=2):
            return collect_messages(waiting)
    except RuntimeError:
        return None  # another hook is still delivering this batch


def collect_messages(waiting):
    texts = []
    names = sorted(name for name in os.listdir(waiting) if name.endswith('.json'))
    for name in names:
        path = os.path.join(waiting, name)
        try:
            with open(path, encoding='utf-8') as stream:
                message = json.load(stream)
            text = HANDED % (message['from'], message['text'])
            if texts and len('\n\n'.join(texts + [text])) > WHOLE:
                break
            os.replace(path, os.path.join(waiting, DELIVERED, name))
        except OSError:
            break
        except (ValueError, KeyError, TypeError):
            continue
        texts.append(text)
    return '\n\n'.join(texts) or None


def turn_folder(session):
    """The folder of the turn that is running in a session: the last one under turns/, which the session host
    makes before it starts a resumed turn, and the session folder itself for the first turn (ending.py)."""
    turns = os.path.join(session, 'turns')
    names = os.listdir(turns) if os.path.isdir(turns) else ()
    latest = max((name for name in names if name.isdigit()), key=lambda name: (len(name), name), default=None)
    return os.path.join(turns, latest) if latest else session


def hold(session, event):
    """End the turn of a Codex session at the point where its CLI would compact the conversation, and return
    what the CLI is told.

    The file left in the turn's folder is what tells the session host why the turn ended: the CLI ends such
    a turn with an error code and writes nothing about it to its stream. The file is written first, so the
    turn is not ended without it."""
    check_instance(session)
    path = os.path.join(turn_folder(session), HELD)
    with open(path + '.part', 'w', encoding='utf-8') as stream:
        json.dump({'at': time.time(), 'trigger': event.get('trigger')}, stream)
    os.replace(path + '.part', path)
    # The host still checks for a decision written before the limit was reached.
    return {'continue': False, 'stopReason': 'Stopping this turn before the CLI compacts the conversation.'}


def main():
    """Read the event to its end, since it carries the results of the tool calls, and print what the CLI is to
    do with it. The session's folder is the last argument."""
    try:
        event = json.loads(sys.stdin.buffer.read())
        # Inside a sub-agent the event names that agent. A message is for the session itself, and waits, and the
        # turn of the session is not ended for what happens to a sub-agent's conversation.
        if not isinstance(event, dict) or 'agent_id' in event:
            return
        name = event.get('hook_event_name')
        if name == COMPACTING:
            # The event of a sub-agent was seen to give the session's own identity with the record of the
            # sub-agent's conversation, whose name holds another (CLI 0.173.0). Where both are given, the
            # turn is ended only for the conversation that the session's identity names.
            identity, record = event.get('session_id'), event.get('transcript_path')
            if not (isinstance(identity, str) and isinstance(record, str)) or identity in os.path.basename(record):
                print(json.dumps(hold(sys.argv[-1], event)))
            return
        text = deliver(sys.argv[-1])
    except (OSError, ValueError):
        return
    if text:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': name if name in HANDING else HANDING[0],
                                                 'additionalContext': text}}))


if __name__ == '__main__':
    # The isolated interpreter runs HOOK_STARTER with the absolute hook path
    # immediately before the session path. Only add the installed runtime.
    if len(sys.argv) < 2:
        sys.exit(1)
    sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[-2])))
    main()
