"""The hook a worker session's CLI runs after its tool calls: it hands the session the messages that wait for it.

A session that receives messages has the folder WAITING in its session folder. launch.py makes that folder,
names this file in the worker's configuration and writes the messages. A message waits as one JSON file with
the keys `from` and `text`, under a name that sorts by the time it was sent, and is moved to DELIVERED
when it is handed over. The CLI's stream does not show what a hook returned, so while a session runs that
folder is the record of what it was told. The CLI's own transcript holds the text as well, and from there it
enters the readable conversation of a session that has ended (retention.conversation).

The Claude CLI starts this file after every batch of tool calls of every such session, and the Codex CLI
after every tool call, so it imports nothing of the runtime. It ends with exit code 2 on no path: at these
events a CLI takes that code as an order of the hook, the Claude CLI to end the turn, which it then reports
as a success, and the Codex CLI to put what the hook wrote in the place of the tool's result.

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
HANDED = 'Message from the %s of this research:\n%s'
# The events at which a CLI starts this file to hand messages over, as each names itself to the hook: the
# Claude CLI after a batch of tool calls, the Codex CLI after one tool call.
HANDING = ('PostToolBatch', 'PostToolUse')
# The event at which the Codex CLI starts it before a compaction, and the file the hook leaves in the folder
# of the running turn when it has ended the turn there (retention.context_limit reads it).
COMPACTING = 'PreCompact'
HELD = 'context-limit.json'


def deliver(session):
    """Move the messages that wait for a session to DELIVERED, oldest first, and return their texts as one
    text, each under a line that names its sender; None when none was moved. A message that cannot be read
    or moved now, as while another process holds its file, stays where it waits, with those after it, so
    that none is handed over before one that was sent earlier. So does a message that would carry the text
    past WHOLE, with those after it: they are handed over after a later batch, so that no message is cut
    because another waited with it. A message that is longer than WHOLE by itself is handed over alone. A
    file that does not hold a message is passed over.

    Two calls of a Codex session that end together start this program twice at once. A message that one of
    them has moved is gone for the other, which stops there, so each message is handed over once."""
    waiting = os.path.join(session, WAITING)
    texts = []
    for name in sorted(os.listdir(waiting)):
        if not name.endswith('.json'):
            continue  # the folder DELIVERED, or a message that is still being written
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
    numbered = sorted(name for name in os.listdir(turns) if name.isdigit()) if os.path.isdir(turns) else []
    return os.path.join(turns, numbered[-1]) if numbered else session


def hold(session, event):
    """End the turn of a Codex session at the point where its CLI would compact the conversation, and return
    what the CLI is told.

    The file left in the turn's folder is what tells the session host why the turn ended: the CLI ends such
    a turn with an error code and writes nothing about it to its stream. The file is written first, so the
    turn is not ended without it."""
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
    main()
