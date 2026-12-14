"""Structured no-research outcomes and the state supporting an availability judgment.

The worker judges whether worthwhile work remains that would not reproduce work under way. These helpers
preserve the state that judgment was made against and detect changes that can open work; they never interpret
report prose.
"""
import hashlib
import json
from pathlib import Path
import re

from runtime_support import read_json, write_json

# The one status of an availability report: the attempt judged that no worthwhile work remains for it that would
# not reproduce work under way.
NO_NONDUPLICATIVE_WORK = 'no_nonduplicative_work'


def availability_view(model, rows, epoch):
    """Record the state an attempt uses to judge whether any worthwhile work remains that would avoid
    duplicating work under way. The board rows come from coordination.board.

    For each pipeline with a description, record its objective and the ID of the session folder that
    supplied the description (`by`). An attempt can inherit the text unchanged from its predecessor.
    Include formalizer pipelines with an assigned statement even before a peer posts a description.
    Until then, both `objective` and `by` are None."""
    return {'epoch': epoch, 'remaining': sorted(model['remaining']),
            'work': {row['pipeline']: {'objective': row['work']['objective'] if row['work'] else None,
                                       'by': row['work']['session'] if row['work'] else None}
                     for row in rows if row['work'] or row['element']}}


def snapshot_token(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def retain_snapshot(session, view):
    token = snapshot_token(view)
    path = Path(session) / 'availability' / (token + '.json')
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        write_json(path, view)
    return token


def opening_since(observed, current):
    """Why work may have opened since a report that no worthwhile nonduplicative work remained: new remaining
    work, or work under way that ended or took another objective.

    A description that is written where none was, and an investigation that moves on under the same objective,
    open nothing: the work that the report found under way goes on."""
    if set(current['remaining']) - set(observed['remaining']):
        return 'new_or_reopened_element'
    for pid, work in observed['work'].items():
        now = current['work'].get(pid)
        if now is None or (work['objective'] is not None and now['objective'] != work['objective']):
            return 'ended_or_changed_work'
    return None


def no_research_outcome(session, role):
    """An attempt that described no work, or an explorer that took no question, ends here.

    Either session described or took nothing and did nothing beyond assessing availability. Only an attempt
    judges whether worthwhile work remains that would not reproduce work under way, so only its outcome may
    report that none does.

    A session that continues a task (`continues` in the task of its input.json) holds no description and no
    question where the sessions before it wrote or took none, and those sessions can have undertaken research
    all the same. Where the folder of one of them holds a report, output/report.md, the outcome is refused:
    accepted, it would close the pipeline (Runner.finish_no_research), and what those sessions left would
    go to no peer and be read by no later search of the canon (search.unpublished_work)."""
    path = Path(session) / 'output/outcome.json'
    if not path.exists():
        return None
    value = read_json(path)
    if not isinstance(value, dict) or 'disposition' not in value:
        return None
    if role not in ('attempt', 'explore'):
        raise ValueError('only attempts and explorers may declare disposition: no_research')
    if value['disposition'] != 'no_research':
        raise ValueError('disposition can only be no_research; omit it from the outcome of a session that undertook research')
    declaration = Path(session) / 'declaration.json'
    held = read_json(declaration) if declaration.exists() else {}
    if held.get('work'):
        raise ValueError('no_research is incompatible with a description of work; omit the disposition from the '
                         'outcome, as a session that undertook research does')
    if held.get('question'):
        raise ValueError('no_research is incompatible with an occupied question; omit the disposition from the '
                         'outcome, as a session that undertook research does')
    if role == 'explore' and 'availability' in value:
        raise ValueError('only attempts report the availability of unresolved work')
    earlier = read_json(Path(session) / 'input.json')['task'].get('continues', [])
    if any((Path(folder) / 'output/report.md').is_file() for folder in earlier):
        raise ValueError('no_research is not open to a session that continues a task on which an earlier session '
                         'left a report; write the report of the task as a whole in output/report.md and omit the '
                         'disposition from the outcome, as a session that undertook research does')
    return value


def reported_availability(session, outcome):
    """Validate the optional signal separately from the terminal session outcome."""
    report = outcome.get('availability')
    if report is None:
        return None
    if not isinstance(report, dict) or set(report) != {'status', 'snapshot'}:
        raise ValueError('availability needs exactly the fields status and snapshot, and no others')
    if report['status'] != NO_NONDUPLICATIVE_WORK:
        raise ValueError(f'unknown availability status; the one status is {NO_NONDUPLICATIVE_WORK}, and an '
                         'outcome that does not report it leaves "availability" out')
    token = report['snapshot']
    well_formed = isinstance(token, str) and re.fullmatch(r'[0-9a-f]{64}', token)
    # A token of the right form that updates never retained for this session is equally not one of its tokens.
    path = Path(session) / 'availability' / (token + '.json') if well_formed else None
    if path is None or not path.exists():
        raise ValueError('availability.snapshot must be a token returned by commands.updates')
    observed = read_json(path)
    # retain_snapshot named the file by the token of its content, so content with that token is the view updates saved.
    if snapshot_token(observed) != token:
        raise ValueError('availability snapshot is invalid or changed')
    return observed
