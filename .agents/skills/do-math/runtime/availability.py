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
    # A conclusion can already appear under its own name (for example, a
    # conjecture with only alternative proofs). Losing the last route to it
    # can leave the list unchanged. Older snapshots lack this optional field.
    elements = model['elements']
    blocked = sorted(name for name, failed in model['blocked_proofs'].items()
                     if all(p in failed or elements[p]['standing'] == 'no_proof'
                            for p in elements[name]['proofs']))
    return {'epoch': epoch, 'remaining': sorted(model['remaining']),
            **({'all_blocked': blocked} if blocked else {}),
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
    """Identify a new or reopened element, a change of objective or the end of tracked work.

    A new description or a change of method alone does not trigger reassessment here.
    Runner.attempt_registered_since checks separately for an attempt's first description,
    which can lift the pause directly."""
    if set(current['remaining']) - set(observed['remaining']):
        return 'new_or_reopened_element'
    if set(current.get('all_blocked', ())) - set(observed.get('all_blocked', ())):
        return 'all_proofs_blocked'
    for pid, work in observed['work'].items():
        now = current['work'].get(pid)
        if now is None or (work['objective'] is not None and now['objective'] != work['objective']):
            return 'ended_or_changed_work'
    return None


def no_research_outcome(session, role):
    """Check the signals that rule out closing a task without a peer.

    Only the researcher can tell whether the task went beyond assessing available work. An earlier
    report rules out this ending even if the task has no work description or question. Closing the
    pipeline would also hide that report from searches of unpublished work.

    The session host checks this outcome separately from the optional request to pause new attempts.
    See reported_availability and Runner.finish_no_research for that request.
    """
    path = Path(session) / 'output/outcome.json'
    if not path.exists():
        return None
    value = read_json(path)
    if not isinstance(value, dict) or 'disposition' not in value:
        return None
    if role not in ('attempt', 'explore'):
        if role == 'peer':
            raise ValueError('Only attempts and explorers can use no_research. A peer submits a candidate. '
                             'Move output/outcome.json out of the candidate and keep any notes under work/. '
                             'If you already prepared the candidate with that file, run commands.prepare again '
                             'before submitting it for review.')
        raise ValueError('Only attempts and explorers can use no_research. For a formalization, omit disposition '
                         'and availability from output/outcome.json. Follow your role guide to finish or hand over.')
    if value['disposition'] != 'no_research':
        raise ValueError('The only valid disposition is "no_research". It closes the task without a peer. '
                         'Use it only if you and any predecessors did no more than assess the available work. '
                         'Check the other conditions in “Ending before research starts” in '
                         'context/reference/retained-work.md. If research began or another condition rules '
                         'out this exit, omit disposition and availability from output/outcome.json.')
    declaration = Path(session) / 'declaration.json'
    held = read_json(declaration) if declaration.exists() else {}
    if held.get('work'):
        raise ValueError('This task already has a work description. You cannot use no_research. '
                         'Omit disposition and availability from output/outcome.json. Keep output/report.md '
                         'up to date for the peer and use your role guide to decide when to finish.')
    if held.get('question'):
        raise ValueError('This exploration already holds a question. You cannot use no_research. '
                         'Omit disposition and availability from output/outcome.json. Keep output/report.md '
                         'current for the peer as you explore that question. You can finish a worthwhile '
                         'exploration even if the question remains open.')
    if role == 'explore' and 'availability' in value:
        raise ValueError('Explorers cannot request a pause in new attempts. If your exploration qualifies '
                         'for no_research, omit availability from output/outcome.json. Otherwise, omit both '
                         'disposition and availability and keep your report up to date for the peer.')
    earlier = read_json(Path(session) / 'input.json')['task'].get('continues', [])
    if any((Path(folder) / 'output/report.md').is_file() for folder in earlier):
        raise ValueError('An earlier session in task.continues left output/report.md. You cannot use no_research '
                         'because it would close the task without a peer to examine that work. Remove the '
                         'obsolete no_research outcome before continuing. Follow context/reference/taking-over.md '
                         'and keep output/report.md current for the whole task. When you finish, '
                         'omit disposition and availability from output/outcome.json.')
    return value


def reported_availability(session, outcome):
    """Validate the optional signal separately from the terminal session outcome."""
    report = outcome.get('availability')
    if report is None:
        return None
    consequence = (' As written, this report cannot pause new attempts. A valid no_research outcome can still close '
                   'the task without a peer. Before ending the turn, correct the report or omit availability '
                   'from output/outcome.json, then run commands.check again.')
    if not isinstance(report, dict) or set(report) != {'status', 'snapshot'}:
        raise ValueError('The optional availability report needs exactly two fields, status and snapshot.' + consequence)
    if report['status'] != NO_NONDUPLICATIVE_WORK:
        raise ValueError(f'Unknown availability status. Use availability.status "{NO_NONDUPLICATIVE_WORK}" '
                         'only if every worthwhile route you see toward solving the root would duplicate '
                         'work under way.' + consequence)
    token = report['snapshot']
    well_formed = isinstance(token, str) and re.fullmatch(r'[0-9a-f]{64}', token)
    # A token of the right form that updates never retained for this session is equally not one of its tokens.
    path = Path(session) / 'availability' / (token + '.json') if well_formed else None
    if path is None or not path.exists():
        raise ValueError('The snapshot token is invalid or unavailable in this session. '
                         'Set availability.snapshot to the availability_snapshot token from the commands.updates '
                         'result you assessed in this session. If you request a new snapshot, reassess the '
                         'work before using its token.' + consequence)
    observed = read_json(path)
    # retain_snapshot named the file by the token of its content, so content with that token is the view updates saved.
    if snapshot_token(observed) != token:
        raise ValueError('The saved snapshot no longer matches its token. Run commands.updates again and '
                         'reassess the work before reporting availability.' + consequence)
    return observed
