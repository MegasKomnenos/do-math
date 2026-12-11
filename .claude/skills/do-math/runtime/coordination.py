"""Live coordination information, element and question leases, and session-owned declarations.

A section is an exact part of what an element of the canon asserts, up to the whole of it, or a
statement not yet in the canon together with the element it is aimed at; an attempt or peer works
on it. A question is an object of understanding that one explorer at a time occupies whole. Both
are kept in the declaration.json of the session that registered them or was assigned them by the
runner, and last until that session's pipeline finishes review. Where a producing session's task is
handed over, the runner copies the declaration to the session that continues it (Runner.dispatch),
and the board reads it there. Choosing is serialized per element or question: one session at a
time holds the lease, registers and so passes the lease to the next waiting session. Leases and
registrations are decided first-wins under one instance lock. A producing session gives work it has
established to a peer from here as well, while its task goes on (submit)."""
import argparse
from collections import namedtuple
import json
from pathlib import Path
import shutil
import time
import uuid
from availability import availability_view, retain_snapshot
from knowledge import (ROOT_QUESTION, canonical_question, is_statement, look_from, replay, replay_stamp,
                       resolved_by)
from runtime_support import (InstanceLock, alive, copy_to_disk, file_stamp, read_bytes, read_json, read_json_cached,
                             remove_tree, rename_directory, write_json)
from settings import PRODUCERS

CLAIM_LOCK_SECONDS = 30.0
WAIT_POLL_SECONDS = 1.0
SECTION_ROLES = ('attempt', 'peer')
QUESTION_ROLES = ('explore',)
# A session in one of these states holds a concurrency slot: launched and not yet ended, failed or integrated.
# The runner counts its sessions by it, and the Lean broker does not exit while any session is in one.
ACTIVE_STATUSES = ('starting', 'running', 'publishing')


def claims_lock(instance):
    """One coordination change at a time per instance; the OS releases the lock if its holder dies."""
    return InstanceLock(Path(instance) / 'runner' / 'claims.lock', wait=CLAIM_LOCK_SECONDS,
                        refusal='another coordination change is still in progress; run the command again')


class Research:
    """The research that a coordination command decides against: built before the command takes the
    instance's lock, and confirmed under it.

    Every coordination command needs the research state, and building it reads megabytes in a long research
    and takes seconds (knowledge.replay). Built under the lock, it would hold back the coordination command
    of every other session for that time. So a command builds the model first and then takes the lock, and
    under the lock it asks whether anything that a replay reads has changed since the build began
    (knowledge.replay_stamp). The stamp is taken before the build begins: one taken after it would already
    hold a change that came while the build was reading, and would then compare equal under the lock. Where
    the two stamps are equal, the model is the one that a replay made under the lock would return, so the
    command decides against the research as it stands at that moment. Where they differ, a publication came
    between, and the model is built once more, under the lock, as it would be if nothing had been built
    beforehand.

    The commands of several sessions can therefore build at the same moment, each in its own process, as the
    commands that read the canon do."""

    def __init__(self, instance):
        self.instance, self.model = instance, None
        self.build()

    def build(self):
        # The model of an earlier build is let go first: held through the replay, the command would carry
        # two models of the research at once.
        self.model = None
        self.stamp = replay_stamp(self.instance)
        self.model = replay(self.instance)

    def stands(self):
        """Whether nothing that a replay reads has changed since the build of this model began."""
        return replay_stamp(self.instance) == self.stamp

    def held(self):
        """The model of the research as it stands now. Called under the instance's lock."""
        if not self.stands():
            self.build()
        return self.model


def session_live(state, sid):
    """The broker's rule for an ended session: its stage is over, or its host and CLI are both gone."""
    session = state['sessions'].get(sid)
    if session is None or session['status'] not in ('starting', 'running'):
        return False
    return session.get('cli') is None or alive(session.get('host')) or alive(session.get('cli'))


def section_entries(instance, sid, model):
    """Sections one session declared."""
    if not sid:
        return []
    # The runner draws the board on every pass; a declaration is read again only when it has changed.
    data = read_json_cached(Path(instance) / 'sessions' / sid / 'declaration.json')
    if data is None:
        return []
    return [{**row, 'session': sid} for row in data.get('sections', []) if row['element'] in model['elements']]


def question_entry(instance, sid, model):
    """The question one explorer declared, or None while it is still choosing."""
    if not sid:
        return None
    data = read_json_cached(Path(instance) / 'sessions' / sid / 'declaration.json')
    if data is None:
        return None
    held = data.get('question')
    if not held or (held['id'] not in model['questions'] and held['id'] not in model['question_aliases']):
        return None
    return {**held, 'id': canonical_question(model, held['id']), 'session': sid}


def pipeline_sessions(pipeline):
    """The sessions whose sections belong to a pipeline, each once: its producer, its earlier peers and its
    present peer."""
    return list(dict.fromkeys(sid for sid in (pipeline['producer'], *pipeline['previous_peers'], pipeline['peer'])
                              if sid))


def board(instance, state=None, model=None):
    """Producing work and its sections or question. A pipeline's occupancy ends with its review.

    An exploration's question is its producer's declared question, or the question the runner
    assigned in its job while the explorer has not yet been launched."""
    instance = Path(instance)
    state = state or read_json(instance / 'runner/state.json')
    model = model or replay(instance)
    rows = []
    for pid, pipeline in state['pipelines'].items():
        if pipeline['stage'] == 'done':
            continue
        sections = [s for sid in pipeline_sessions(pipeline) for s in section_entries(instance, sid, model)]
        question = None
        if pipeline['role'] == 'explore':
            held = question_entry(instance, pipeline['producer'], model)
            assigned = state['jobs'][pid + ':producer']['task'].get('question')
            if held:
                question = held['id']
            elif assigned and (assigned in model['questions'] or assigned in model['question_aliases']):
                question = canonical_question(model, assigned)
        rows.append({'pipeline': pid, 'session': pipeline['producer'], 'role': pipeline['role'],
                     'stage': pipeline['stage'] if pipeline['producer'] else 'queued',
                     'elements': sorted({s['element'] for s in sections}), 'sections': sections,
                     'question': question})
    return rows


def question_availability(instance, state=None, model=None, rows=None):
    """Which questions an explorer could take now, and how many explorers are still choosing.

    A question is free when it is open, no unfinished exploration holds or was assigned it, and
    no live session holds or waits for its lease. Explorers still producing, or waiting to launch,
    whose pipelines have no question yet are choosing; an exploration that reached peer without one
    chooses nothing more. The runner launches another explorer only while free questions outnumber
    the choosing ones, so that each explorer launched can find a question. When it launches a
    pending exploration, it passes board rows without every pending exploration's pipeline, except
    one whose task was handed over and waits for the session that continues it: what a failed
    earlier launch of any of the others held or was assigned is held by no live explorer and is
    free to whichever of them launches first (Runner.question_view).

    occupied maps each held question to the sessions of the explorations holding it. That is one
    session, except after an organizer merges two questions that explorations already held: both
    keep the merged question until each pipeline ends, as sections continue on a statement that has several proofs. The
    question is not free while either holds it, and is free again once both have ended."""
    instance = Path(instance)
    state = state or read_json(instance / 'runner/state.json')
    model = model or replay(instance)
    rows = board(instance, state, model) if rows is None else rows
    occupied = {}
    for row in rows:
        if row['role'] == 'explore' and row['question']:
            occupied.setdefault(row['question'], []).append(row['session'])
    leases = question_lease_table(instance, state, model)
    free = [qid for qid, q in model['questions'].items()
            if q['canonical'] == qid and q['state'] == 'open' and qid not in occupied and qid not in leases]
    choosing = [row['pipeline'] for row in rows
                if row['role'] == 'explore' and not row['question'] and row['stage'] in ('producing', 'queued')]
    return {'free': free, 'occupied': occupied, 'choosing': choosing}


def normalize(table, state):
    """Drop holders and waiters whose sessions ended and give a free lease to the longest waiter."""
    result = {}
    for element, entry in table.items():
        holders = [h for h in entry['holders'] if session_live(state, h['session'])]
        present = {h['session'] for h in holders}
        queue = []
        for waiter in sorted(entry['queue'], key=lambda w: w['since']):
            if session_live(state, waiter['session']) and waiter['session'] not in present:
                present.add(waiter['session'])
                queue.append(waiter)
        if not holders and queue:
            head = queue.pop(0)
            holders = [{'session': head['session'], 'since': time.time(), 'waited_since': head['since']}]
        if holders or queue:
            result[element] = {'holders': holders, 'queue': queue}
    return result


def lease_table(instance, state=None, model=None):
    """Leases in force, keyed by element."""
    instance = Path(instance)
    state = state or read_json(instance / 'runner/state.json')
    model = model or replay(instance)
    path = instance / 'runner' / 'leases.json'
    table = {name: entry for name, entry in (read_json(path) if path.exists() else {}).items()
             if name in model['elements']}
    return normalize(table, state)


def question_lease_table(instance, state=None, model=None):
    """Question leases in force, keyed by canonical question; kept apart from the leases of elements."""
    instance = Path(instance)
    state = state or read_json(instance / 'runner/state.json')
    model = model or replay(instance)
    path = instance / 'runner' / 'question-leases.json'
    merged = {}
    for question, entry in (read_json(path) if path.exists() else {}).items():
        if question in model['questions'] or question in model['question_aliases']:
            target = merged.setdefault(canonical_question(model, question), {'holders': [], 'queue': []})
            target['holders'] += entry['holders']
            target['queue'] += entry['queue']
    return normalize(merged, state)


def blocked(model, rows, element, pipeline):
    """Why no session of this pipeline can register on the element, or None."""
    entry = model['elements'][element]
    if not is_statement(entry):
        return 'This element is a definition; sections are registered on statements.'
    if entry['statement_settled']:
        return 'This statement is settled; no work on it remains to be taken on.'
    if entry['contested']:
        return ('This statement is contested: it and its negation both carry settled proofs. A comprehensive '
                'review locates the failure before work on it is taken on.')
    if entry['refuted_by']:
        return 'This statement is refuted by ' + ', '.join(entry['refuted_by']) + '; no work on it remains.'
    whole = [s for r in rows if r['pipeline'] != pipeline for s in r['sections'] if s['element'] == element and s['whole']]
    if whole:
        return 'Session ' + whole[0]['session'] + ' holds this whole element; no other section can be registered on it.'
    return None


def context(session):
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    if inp['role'] not in SECTION_ROLES:
        raise ValueError('only attempts and peers register sections; other roles pursue their assigned responsibilities')
    return inp, Path(inp['instance'])


def known(model, element):
    if element not in model['elements']:
        raise ValueError('unknown element; use the declaration name as the canon shows it')
    # A statement with several proofs is held under the declaration that carries the statement itself.
    return model['elements'][element]['statement_of'] or element


def leave(table, sid, keep=None):
    """A session stands in at most one lease relation, so taking or joining one ends any other."""
    for element, entry in table.items():
        if element != keep:
            entry['holders'] = [h for h in entry['holders'] if h['session'] != sid]
            entry['queue'] = [w for w in entry['queue'] if w['session'] != sid]


def save(instance, table, state):
    write_json(Path(instance) / 'runner' / 'leases.json', normalize(table, state))


def view(element, table, rows):
    entry = table.get(element, {'holders': [], 'queue': []})
    return {'element': element, 'holders': [h['session'] for h in entry['holders']],
            'queue': [w['session'] for w in entry['queue']],
            'sections': [s for r in rows for s in r['sections'] if s['element'] == element]}


# Taking a lease, waiting for one and giving one up go the same way for an element and for a question, so
# lease, wait and release are written once. A Leases names what differs: the word for what is leased, the
# command that waits, and the functions that read the session, resolve the name, load the table, give the
# reason for a refusal, show the answer and save. `blocked` receives (model, rows, table, name, pipeline, sid).
Leases = namedtuple('Leases', 'noun wait_command context known table blocked view save')
ELEMENT_LEASES = Leases('element', 'wait', context, known, lease_table,
                        lambda model, rows, table, element, pipeline, sid: blocked(model, rows, element, pipeline),
                        view, save)


def lease(session, name, kind=ELEMENT_LEASES):
    """Take the lease of an element, or of a question (question_lease), if no one holds it. A refusal records nothing."""
    inp, instance = kind.context(session)
    sid = inp['session']
    research = Research(instance)
    with claims_lock(instance):
        model, state = research.held(), read_json(instance / 'runner/state.json')
        name = kind.known(model, name)
        rows, table = board(instance, state, model), kind.table(instance, state, model)
        reason = kind.blocked(model, rows, table, name, inp.get('pipeline'), sid)
        entry = table.get(name, {'holders': [], 'queue': []})
        mine = any(h['session'] == sid for h in entry['holders'])
        if reason is None and entry['holders'] and not mine:
            reason = (f"Another session holds this {kind.noun}'s lease. Wait for it with commands.{kind.wait_command} "
                      f'or choose another {kind.noun}.')
        if reason:
            return {'leased': False, 'reason': reason, **kind.view(name, table, rows)}
        leave(table, sid, keep=name)
        if not mine:
            table[name] = {'holders': [{'session': sid, 'since': time.time()}], 'queue': entry['queue']}
        kind.save(instance, table, state)
        return {'leased': True, **kind.view(name, table, rows)}


def wait(session, name, timeout=None, kind=ELEMENT_LEASES):
    """Join the queue of an element, or of a question (question_wait), and return once the lease is this
    session's, or at the timeout."""
    inp, instance = kind.context(session)
    sid = inp['session']
    deadline = None if timeout is None else time.monotonic() + timeout
    stamp = model = state = research = None
    fresh = looked = False
    while True:
        if research is None:
            # Built here, before the lock is taken, and `fresh` until a look under the lock has used it.
            research, fresh = Research(instance), True
        with claims_lock(instance):
            # The canon's index and the runner's state grow to megabytes in a long run, and this loop looks
            # once a second while it holds the lock that every coordination command takes. The runner saves
            # its state when a session starts or ends and at the end of every publication, so that state is
            # read again only when its file has changed, as a waiting host reads it (ending.wait_to_resume),
            # and only then is it asked whether the research still stands as the model has it
            # (Research.stands). The sections and the leases, which the commands of sessions change without
            # the runner, are read at every look.
            current = file_stamp(instance / 'runner/state.json')
            if current != stamp:
                if not research.stands():
                    if not fresh:
                        # A publication has changed the research since the model was built. The model is
                        # let go and the lock is left, and the research is built again before the next look,
                        # which follows at once. This look has changed nothing.
                        research = model = None
                        continue
                    # The research changed again while it was being built outside the lock. It is built
                    # under the lock this time, as in every other command (Research.held).
                    research.build()
                stamp, model, state = current, research.model, read_json(instance / 'runner/state.json')
            fresh = False
            name = kind.known(model, name)
            rows, table = board(instance, state, model), kind.table(instance, state, model)
            reason = kind.blocked(model, rows, table, name, inp.get('pipeline'), sid)
            if reason:
                # Only the place on this element or question ends; a place on another one is kept.
                entry = table.get(name)
                if entry:
                    entry['holders'] = [h for h in entry['holders'] if h['session'] != sid]
                    entry['queue'] = [w for w in entry['queue'] if w['session'] != sid]
                    kind.save(instance, table, state)
                return {'leased': False, 'reason': reason, **kind.view(name, table, rows)}
            entry = table.setdefault(name, {'holders': [], 'queue': []})
            joined = not any(x['session'] == sid for x in entry['holders'] + entry['queue'])
            if joined and looked:
                # The place this wait took is gone. For a session still at work, a later command of its own did
                # that: a release, or a lease or a wait elsewhere, which ends every other place of the session
                # (leave). Such a command can come while this one still waits, because a shell tool returns to
                # its session and leaves the command running. Joining again would undo the release, or end the
                # place that command took, so the wait ends here and leaves the table as that command wrote it.
                return {'leased': False,
                        'reason': f'A later command of your session gave up its place on this {kind.noun}.',
                        **kind.view(name, table, rows)}
            looked = True
            if joined:
                leave(table, sid, keep=name)
                entry['queue'].append({'session': sid, 'since': time.time()})
            table = normalize(table, state)
            leased = any(h['session'] == sid for h in table.get(name, {}).get('holders', []))
            # The table is written when this look changed this session's place in it: the session joined the
            # queue, or the lease is now its own. A look that finds the session still waiting writes nothing.
            # Every reader of the table drops the sessions that ended and passes a free lease on for itself
            # (normalize), so the table reads the same whether or not it was written again.
            if joined or leased:
                kind.save(instance, table, state)
            if leased:
                return {'leased': True, **kind.view(name, table, rows)}
            position = [w['session'] for w in table[name]['queue']].index(sid) + 1
        if deadline is not None and time.monotonic() >= deadline:
            return {'leased': False, 'waiting': True, 'position': position, 'timeout': True,
                    'hint': f'Your place is kept; run commands.{kind.wait_command} again, or choose another {kind.noun}.',
                    **kind.view(name, table, rows)}
        time.sleep(WAIT_POLL_SECONDS)


def release(session, name, kind=ELEMENT_LEASES):
    """Give up the lease of an element, or of a question (question_release), or leave its queue, without
    registering a section or taking the question."""
    inp, instance = kind.context(session)
    research = Research(instance)
    with claims_lock(instance):
        model, state = research.held(), read_json(instance / 'runner/state.json')
        name = kind.known(model, name)
        table = kind.table(instance, state, model)
        entry = table.get(name, {'holders': [], 'queue': []})
        entry['holders'] = [h for h in entry['holders'] if h['session'] != inp['session']]
        entry['queue'] = [w for w in entry['queue'] if w['session'] != inp['session']]
        kind.save(instance, table, state)
        return {'released': True, **kind.view(name, normalize(table, state), board(instance, state, model))}


def section(session, element, request_file):
    """Register a section while holding the element's lease; registration ends the lease.

    A section is the whole element, an exact part of what it asserts, or a statement the session
    has formulated that is not yet in the canon, registered with the element it is aimed at. The
    tool refuses what it can decide: no lease, a statement that is settled, contested or refuted, a conflict with
    a whole-element section, an identical statement, or a missing non-overlap reason. Overlap
    itself is the registering session's judgement, recorded with its reasons."""
    inp, instance = context(session)
    sid = inp['session']
    source = Path(request_file).resolve()
    if not source.is_file():
        raise ValueError(f'{source} is not a file; write the section request in a file and name that file after '
                         '--file. A relative path is read from the folder in which the command is run')
    try:
        request = read_json(source)
    except ValueError as exc:
        # The parser's own sentence names no file, and the command reads several.
        raise ValueError(f'{source} is not UTF-8 JSON: {exc}') from None
    if not isinstance(request, dict):
        raise ValueError('a section request is an object')
    whole = request.get('whole', False)
    reasons = request.get('reasons', {})
    new = request.get('new')
    if type(whole) is not bool or not isinstance(reasons, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in reasons.items()):
        raise ValueError('the request needs "whole" as Boolean and "reasons" mapping section IDs to text')
    if new is not None:
        if whole or not isinstance(new, dict) or set(new) != {'lean', 'statement'} or not all(
                isinstance(new[k], str) and new[k].strip() for k in ('lean', 'statement')):
            raise ValueError('a new statement is registered as "new": {"lean": "<its Lean statement>", '
                             '"statement": "<the same in words>"}, without "whole"')
    statement = None if whole else new['lean'] if new else request.get('statement')
    if not whole and not (isinstance(statement, str) and statement.strip()):
        raise ValueError('a section needs its exact "statement", "new" for a statement not yet in the canon, '
                         'or "whole": true for the whole element')
    research = Research(instance)
    with claims_lock(instance):
        model, state = research.held(), read_json(instance / 'runner/state.json')
        element = known(model, element)
        rows, table = board(instance, state, model), lease_table(instance, state, model)

        def refuse(reason):
            return {'registered': False, 'reason': reason, **view(element, table, rows)}

        if not any(h['session'] == sid for h in table.get(element, {}).get('holders', [])):
            return refuse('Take the element\'s lease with commands.lease or commands.wait before registering.')
        reason = blocked(model, rows, element, inp.get('pipeline'))
        if reason:
            return refuse(reason)
        existing = [s for r in rows for s in r['sections'] if s['element'] == element]
        others = [s for r in rows if r['pipeline'] != inp.get('pipeline') for s in r['sections'] if s['element'] == element]
        if whole and others:
            return refuse('Sections of other sessions exist on this element, so the whole element cannot be registered.')
        if whole and any(s['whole'] for s in existing):
            return refuse('Your pipeline already holds this whole element.')
        if not whole and any(s['statement'] and ' '.join(s['statement'].split()) == ' '.join(statement.split())
                             for s in existing):
            return refuse('A section with this exact statement is already registered on this element.')
        missing = [s['id'] for s in others if not reasons.get(s['id'], '').strip()]
        if missing:
            return refuse('State why your section does not overlap each of these sections: ' + ', '.join(missing))
        path = Path(session).resolve() / 'declaration.json'
        data = read_json(path) if path.exists() else {'sections': [], 'at': time.time()}
        entry = {'id': f'{sid}-{len(data["sections"]) + 1}', 'element': element, 'whole': whole, 'statement': statement,
                 'new': new, 'reasons': {s['id']: reasons[s['id']] for s in others}, 'at': time.time()}
        data['sections'].append(entry)
        write_json(path, data)
        table[element]['holders'] = [h for h in table[element]['holders'] if h['session'] != sid]
        save(instance, table, state)
        rows = board(instance, state, model)
        return {'registered': True, 'section': entry, **view(element, normalize(table, state), rows)}


def question_context(session):
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    if inp['role'] not in QUESTION_ROLES:
        raise ValueError('only explorers occupy questions; other roles pursue their assigned responsibilities')
    return inp, Path(inp['instance'])


def known_question(model, question):
    if question not in model['questions'] and question not in model['question_aliases']:
        raise ValueError('unknown question')
    return canonical_question(model, question)


def question_blocked(model, rows, table, question, pipeline, sid):
    """Why no session of this pipeline can take the question, or None.

    While question 0 is free, a narrower question is refused: an explorer takes the root problem as
    a whole whenever no exploration holds it, and the runner's assignment at launch cannot reach an
    explorer that is already choosing when question 0 becomes free.

    Once the root is formally proved or refuted, question 0 is resolved by that settlement. It is then
    neither taken nor free, so it no longer holds back a narrower question; an exploration that
    already held it keeps it through its peer and review, since occupancy is read from declarations.

    After an organizer merges two held questions, both explorations hold the merged one; neither
    occupancy is cut short, and no further explorer can take the question while either lasts."""
    if model['questions'][question]['state'] != 'open':
        if question == ROOT_QUESTION:
            return ('Question ' + ROOT_QUESTION + ' is resolved: the root is formally settled, as the frontier shows. '
                    'It is no longer taken up.')
        return ('This question is resolved by ' + ', '.join(resolved_by(model['questions'][question]))
                + '; read what resolved it instead of occupying it.')
    holders = [r['session'] or r['pipeline'] for r in rows
               if r['role'] == 'explore' and r['pipeline'] != pipeline and r['question'] == question]
    if len(holders) == 1:
        return 'Exploration ' + holders[0] + ' holds this question; one explorer at a time occupies a question.'
    if holders:
        return ('Explorations ' + ' and '.join(holders) + ' hold this question; no further explorer occupies it '
                'while either does.')
    if (question != ROOT_QUESTION and model['questions'][ROOT_QUESTION]['state'] == 'open'
            and root_free(rows, table, sid)):
        return ('Question ' + ROOT_QUESTION + ', the root problem as a whole, is free, and an explorer takes it '
                'before any narrower question. Lease and take ' + ROOT_QUESTION + ' instead.')
    return None


def root_free(rows, table, sid):
    """Whether no exploration holds question 0 and no other session holds or waits for its lease.

    With question 0 open, this is the runner's count of it as free; the caller checks that it is open."""
    if any(r['role'] == 'explore' and r['question'] == ROOT_QUESTION for r in rows):
        return False
    entry = table.get(ROOT_QUESTION, {'holders': [], 'queue': []})
    return not any(x['session'] != sid for x in entry['holders'] + entry['queue'])


def question_view(question, table, rows):
    entry = table.get(question, {'holders': [], 'queue': []})
    return {'question': question, 'holders': [h['session'] for h in entry['holders']],
            'queue': [w['session'] for w in entry['queue']],
            'occupied_by': [r['session'] for r in rows if r['role'] == 'explore' and r['question'] == question]}


def save_question_leases(instance, table, state):
    write_json(Path(instance) / 'runner' / 'question-leases.json', normalize(table, state))


QUESTION_LEASES = Leases('question', 'question_wait', question_context, known_question, question_lease_table,
                         question_blocked, question_view, save_question_leases)


def question_lease(session, question):
    """Take a question's lease if no one holds it. A refusal records nothing."""
    return lease(session, question, QUESTION_LEASES)


def question_wait(session, question, timeout=None):
    """Join the question's queue and return once the lease is this session's, or at the timeout."""
    return wait(session, question, timeout, QUESTION_LEASES)


def question_release(session, question):
    """Give up a question's lease, or leave its queue, without taking the question."""
    return release(session, question, QUESTION_LEASES)


def question_take(session, question):
    """Occupy the whole question while holding its lease; taking it ends the lease.

    An explorer holds one question for its whole pipeline. The tool refuses what it can decide:
    no lease, a resolved question, a question another exploration holds, a question other than q0
    while q0 is free, or a second question."""
    inp, instance = question_context(session)
    sid = inp['session']
    research = Research(instance)
    with claims_lock(instance):
        model, state = research.held(), read_json(instance / 'runner/state.json')
        question = known_question(model, question)
        rows, table = board(instance, state, model), question_lease_table(instance, state, model)

        def refuse(reason):
            return {'taken': False, 'reason': reason, **question_view(question, table, rows)}

        if not any(h['session'] == sid for h in table.get(question, {}).get('holders', [])):
            return refuse("Take the question's lease with commands.question_lease or commands.question_wait before occupying it.")
        reason = question_blocked(model, rows, table, question, inp.get('pipeline'), sid)
        if reason:
            return refuse(reason)
        path = Path(session).resolve() / 'declaration.json'
        data = read_json(path) if path.exists() else {'at': time.time()}
        if data.get('question'):
            return refuse('This session already occupies question ' + data['question']['id'] + '; an explorer holds one question.')
        data['question'] = {'id': question, 'at': time.time(), 'by': 'session'}
        write_json(path, data)
        table[question]['holders'] = [h for h in table[question]['holders'] if h['session'] != sid]
        save_question_leases(instance, table, state)
        rows = board(instance, state, model)
        return {'taken': True, 'question': question, 'at': data['question']['at'],
                **{k: v for k, v in question_view(question, normalize(table, state), rows).items() if k != 'question'}}


def updates(session):
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    instance = Path(inp['instance'])
    research = Research(instance)
    with claims_lock(instance):
        model = research.held()
        goal = inp.get('task', {}).get('goal')  # of a subinstance's session, for which it stands for the root
        model = look_from({**model}, goal) if goal else model
        state = read_json(instance / 'runner/state.json')
        rows = board(instance, state, model)
        snapshot = (retain_snapshot(session, availability_view(
            model, rows, state['attempt_availability_epoch']))
            if inp['role'] == 'attempt' else None)
    # A message is sent to a session, and a section goes on naming the session that registered it after that
    # session has ended and another holds its work. What other sessions sent to the sessions that held this
    # session's work before it is therefore returned with its own inbox, each message with the session it was
    # sent to under `to`: the sessions that handed the task over (`continues` in the task of the pipeline's
    # producing job), the producer whose work a peer took over, and the earlier peers. The notices of
    # publications in their inboxes told those sessions that the canon had changed, and are left out. A review
    # holds none of that work and is given its own inbox alone.
    inboxes = [(session / 'inbox', None)]
    if inp.get('pipeline') and inp['role'] != 'review':
        held = state['pipelines'][inp['pipeline']]
        handed = state['jobs'][inp['pipeline'] + ':producer']['task'].get('continues', [])
        before = [*(Path(folder).name for folder in handed), *pipeline_sessions(held)]
        inboxes += [(instance / 'sessions' / sid / 'inbox', sid)
                    for sid in dict.fromkeys(before) if sid and sid != inp['session']]
    # In the order of arrival. The name of a file is the random ID of a message or the ID of a publication, so
    # in the order of the names a correction can stand before the message it corrects.
    arrived = sorted(((path, to) for folder, to in inboxes for path in folder.glob('*.json')),
                     key=lambda item: (item[0].stat().st_mtime_ns, item[0].name))
    received = [entry if to is None else {**entry, 'to': to}
                for entry, to in ((read_json(path), to) for path, to in arrived)
                if to is None or 'from' in entry]
    availability = question_availability(instance, state, model, rows)
    # Who holds each question, and whether it is free. What a question asks is not sent again with every call:
    # the frontier lists the open questions with their statements, and the canon commands print any question.
    questions = [{'id': qid, 'state': q['state'],
                  'occupied_by': availability['occupied'].get(qid, []), 'free': qid in availability['free']}
                 for qid, q in model['questions'].items() if q['canonical'] == qid]
    # The reasons of a section, which its session gave against the sections it found on the element, are left
    # out of the board here. Sessions ask for this answer again and again, and nothing reads the reasons from
    # it: a session that chooses on an element is given them with the lease and with its registration (view),
    # and declaration.json keeps them.
    shown = [{**row, 'sections': [{key: value for key, value in item.items() if key != 'reasons'}
                                  for item in row['sections']]} for row in rows]
    return {'revision': model['sequence'], 'root_state': model['root_state'],
            'board': shown, 'leases': lease_table(instance, state, model),
            'questions': questions, 'question_leases': question_lease_table(instance, state, model),
            'availability_snapshot': snapshot,
            'concerns': model['concerns'],
            # The comprehensive reviews that wait or are at work. The runner keeps every job it has made, and what a
            # review that has ended found is published, where the concerns above and the views of the canon show it.
            'comprehensive_reviews': [{k: j.get(k) for k in ('id', 'status', 'session', 'task')}
                                      for j in state['jobs'].values() if j['role'] == 'review'
                                      and j['task']['kind'] == 'comprehensive' and j['status'] in ('pending', 'running')],
            'messages': received}


def message(session, target, message_file):
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    instance = Path(inp['instance'])
    state = read_json(instance / 'runner/state.json')
    # The folder of a submission is named as the session of its pipeline on the board and in a search, and the
    # peer of that pipeline reads its inbox/ with its own (updates), so a message to it reaches that peer while
    # the work is with a peer or a review. No session of that ID ever ran (Runner.take_submission).
    submitted = any(pipeline['role'] == 'submission' and pipeline['producer'] == target
                    and pipeline['stage'] in ('peer', 'review') for pipeline in state['pipelines'].values())
    if target not in state['sessions'] and not submitted:
        raise ValueError('unknown recipient session')
    source = Path(message_file).resolve()
    if not source.is_file():
        raise ValueError(f'{source} is not a file; write the message in a file and name that file after --file. A '
                         'relative path is read from the folder in which the command is run')
    try:
        text = source.read_text(encoding='utf-8-sig')
    except UnicodeDecodeError:
        # The decoder's own sentence names no file.
        raise ValueError(f'{source} is not UTF-8; write the message as UTF-8 text') from None
    if not text.strip():
        raise ValueError('empty coordination message')
    directory = instance / 'sessions' / target / 'inbox'
    directory.mkdir(exist_ok=True)
    name = uuid.uuid4().hex
    write_json(directory / (name + '.json'), {'id': name, 'from': inp['session'], 'at': time.time(), 'text': text})
    return {'delivered': str(directory / (name + '.json'))}


def submission_folder(folder):
    """Check a folder that is submitted to a peer (submit, runner.main `submit` and `intake`), and return it;
    ValueError where it is not one.

    A submission is laid out as the output/ of a producing session, and its report.md is the entry point of the
    peer that is given it, as the report of a producing session is (Runner.take_submission). So the folder holds
    a report.md at its top with more than white space in it. It holds no filesystem link either: the copy that
    the peer is given would take in what the link leads to, which can lie anywhere. The runner checks the copy
    once more when it collects the request (Runner.ingest_inputs)."""
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError(f'{folder} is not a folder; name the folder that holds what you submit')
    for path in (folder, *folder.rglob('*')):
        if path.is_symlink() or path.is_junction():
            raise ValueError(f'{path} is a filesystem link; a submission holds files and folders only, so put a copy '
                             'of what the link leads to in its place')
    report = folder / 'report.md'
    # Read as a file that another process can hold for a moment is read (read_bytes): the session that
    # submitted the folder goes on writing in its own.
    if not report.is_file() or not read_bytes(report).decode('utf-8-sig', errors='replace').strip():
        raise ValueError(f'{folder} holds no report.md at its top with text in it; the peer that is given the work '
                         'starts from that report, so write there what the work establishes and where its files are')
    return folder


def copy_submission(instance, places, kind='submission'):
    """Copy folders that submission_folder has checked into the instance's requests:
    (the ID of the request, the copy, the number of files copied).

    The copy is control/requests/<request ID>-<kind>/, so that what a peer is given does not depend on a
    folder staying as it was: the session that submitted it goes on with its task, and its files go on changing.
    `places` maps a path inside the copy to the folder copied there: '' to the one folder of a submission, which
    is the copy itself, and '1', '2' and so on to the parts of an intake, in their order (runner.main `intake`).
    The copy is made under another name, with each file through to the disk (copy_to_disk), and takes its name
    when it is complete, before any request names it: the runner collects a request as soon as its file is
    there, as for the descriptions of the command `describe` (runner.main). Where the copy fails, what it made
    is removed and the error goes on to the caller."""
    rid = 'request' + uuid.uuid4().hex
    copy = Path(instance) / 'control/requests' / f'{rid}-{kind}'
    staging = copy.with_name(copy.name + '.part')
    try:
        for place, folder in places.items():
            shutil.copytree(folder, staging / place, copy_function=copy_to_disk)
    except BaseException:
        # A copy that stopped part-way is named by no request, and nothing else would remove it.
        if staging.exists():
            remove_tree(staging)
        raise
    rename_directory(staging, copy)
    return rid, copy, sum(1 for path in copy.rglob('*') if path.is_file())


def submission_in_process(instance, state, task):
    """Why a task cannot submit now, or None: the reason names the submission of the task that is in process.

    A task has one submission in process at a time. One is in process while its pipeline stands in the state at
    a stage other than `done`, and before that while its request waits for the runner to collect it, which the
    request's name missing from `seen_requests` says. The state is read before the requests: the runner records
    a request as seen in the save that adds its pipeline (Runner.take_submission) and leaves the file in place,
    so a request collected between the two readings is found among the requests."""
    for pid, pipeline in state['pipelines'].items():
        if (pipeline.get('submission') or {}).get('task') == task and pipeline['stage'] != 'done':
            return (f"your task already has a submission in process, the pipeline {pid}, at the stage "
                    f"{pipeline['stage']}; a task has one submission in process at a time, so submit again once the "
                    'board no longer lists that pipeline')
    seen = set(state['seen_requests'])
    for path in sorted((Path(instance) / 'control/requests').glob('*.json')):
        if path.name not in seen:
            request = read_json(path)
            if request.get('kind') == 'submission' and request.get('task') == task:
                return (f'your task already has a submission that the runner has not collected yet, {path}; a task '
                        'has one submission in process at a time. Once the runner has collected it, the board lists '
                        'it under the role submission, as the entry whose session folder holds a submission.json '
                        f'that names {path.name} under "request"; submit again once the board no longer lists '
                        'that entry')
    return None


def submit(session, folder):
    """Give a folder of a producing session's work to a peer while the session's task goes on: (the request, the
    number of files copied).

    The folder is laid out as an output/ (submission_folder) and lies inside the session's own folder. Its copy
    becomes a request of the kind `submission` (copy_submission), and the runner gives a copy of that to a peer of
    a pipeline of its own (Runner.take_submission). The task of the session is not touched: it stays at the stage
    `producing` with its sections or its question. Refused, with the reason: a session of another role, a
    session that is not running, a folder outside the session's folder, a folder that submission_folder refuses,
    and a task that has a submission in process (submission_in_process).

    Nothing is written into the session's own folder. Whether the work of a producing session that was cut off
    goes to a peer is read from the times of the files under its output/ (runner.finished_before_reconsideration),
    and the command leaves them as they were."""
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    instance, sid, role = Path(inp['instance']), inp['session'], inp['role']
    if role not in PRODUCERS:
        raise ValueError('only an attempt, an exploration or a formalizer submits work to a peer while its task goes '
                         f'on; a {role} session hands its work on as its role guide says')
    if not session_live(read_json(instance / 'runner/state.json'), sid):
        raise ValueError(f"session {sid} is not running by the runner's state, and only a running session submits work")
    folder = Path(folder).resolve()
    if session not in folder.parents:
        raise ValueError(f'{folder} is not a folder inside your session folder {session}; copy what you submit into a '
                         'folder under your session folder and name that folder')
    submission_folder(folder)
    # Asked before the copy, so that a refused submission costs no copy, and again under the lock below.
    held = submission_in_process(instance, read_json(instance / 'runner/state.json'), inp['pipeline'])
    if held is not None:
        raise ValueError(held)
    rid, copy, files = copy_submission(instance, {'': folder})
    # Under the lock, so that two commands of the task given at the same moment do not both find no submission
    # in process. The copy is made before, so that a large folder does not hold back the coordination commands
    # of other sessions while it is copied.
    written = None
    try:
        with claims_lock(instance):
            held = submission_in_process(instance, read_json(instance / 'runner/state.json'), inp['pipeline'])
            if held is None:
                path = instance / 'control/requests' / (rid + '.json')
                write_json(path, {'kind': 'submission', 'folder': str(copy), 'reason': None, 'by': sid,
                                  'role': role, 'task': inp['pipeline']})
                written = path
    finally:
        if written is None:
            # No request names the copy: refused, or the lock or the write failed. Left in place, it would stay
            # under control/requests/ for good.
            remove_tree(copy)
    if written is None:
        raise ValueError(held)
    return {'request': str(written), 'files': files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('updates', 'lease', 'wait', 'release', 'section', 'message',
                 'question-lease', 'question-wait', 'question-release', 'question-take', 'submit'):
        p = sub.add_parser(name)
        p.add_argument('session', type=Path)
        if name in ('lease', 'wait', 'release', 'section'):
            p.add_argument('element', metavar='element')
        if name.startswith('question-'):
            p.add_argument('question')
        if name in ('wait', 'question-wait'):
            # Without --timeout the command waits until the lease is its session's, the wait is refused, or a
            # later command of the session gives the place up (wait).
            p.add_argument('--timeout', type=float, default=None)
        if name == 'section':
            p.add_argument('--file', required=True, type=Path)
        if name == 'message':
            p.add_argument('target')
            p.add_argument('--file', required=True, type=Path)
        if name == 'submit':
            p.add_argument('--folder', required=True, type=Path)
    args = parser.parse_args()
    try:
        code = 0
        if args.command == 'lease':
            result = lease(args.session, args.element)
            code = 0 if result['leased'] else 1
        elif args.command == 'wait':
            result = wait(args.session, args.element, args.timeout)
            code = 0 if result['leased'] else 124 if result.get('timeout') else 1
        elif args.command == 'release':
            result = release(args.session, args.element)
        elif args.command == 'section':
            result = section(args.session, args.element, args.file)
            code = 0 if result['registered'] else 1
        elif args.command == 'question-lease':
            result = question_lease(args.session, args.question)
            code = 0 if result['leased'] else 1
        elif args.command == 'question-wait':
            result = question_wait(args.session, args.question, args.timeout)
            code = 0 if result['leased'] else 124 if result.get('timeout') else 1
        elif args.command == 'question-release':
            result = question_release(args.session, args.question)
        elif args.command == 'question-take':
            result = question_take(args.session, args.question)
            code = 0 if result['taken'] else 1
        elif args.command == 'message':
            result = message(args.session, args.target, args.file)
        elif args.command == 'submit':
            result = submit(args.session, args.folder)
        else:
            result = updates(args.session)
        print(json.dumps(result, ensure_ascii=True))
        return code
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(json.dumps({'error': str(exc)}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
