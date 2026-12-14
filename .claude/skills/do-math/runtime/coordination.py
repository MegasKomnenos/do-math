"""Coordinate research with other sessions. Run updates to see the board, questions and messages.
Use the command arrays in input.json. For example, commands.question_wait runs question-wait."""
import argparse
import json
from pathlib import Path
import shutil
import time
import uuid
from availability import availability_view, retain_snapshot
from canon import Canon
from knowledge import (ROOT_QUESTION, canonical_question, look_from, replay, replay_stamp, resolved_by,
                       statement_now)
from runtime_support import (InstanceLock, alive, copy_to_disk, file_stamp, read_bytes, read_json, read_json_cached,
                             remove_tree, rename_directory, write_json)
from settings import PRODUCERS

CLAIM_LOCK_SECONDS = 30.0
WAIT_POLL_SECONDS = 1.0
WORK_ROLES = ('attempt', 'peer')
WORK_FIELDS = ('objective', 'investigation', 'elements')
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


def work_entry(instance, sid, model=None):
    """Return the work description stored in this session's folder, or None if no description is available.

    The session ID identifies the folder that supplied the description. An attempt can inherit the text
    from its predecessor. With `model`, omit elements that are no longer in the canon."""
    if not sid:
        return None
    # The runner draws the board on every pass; a declaration is read again only when it has changed.
    data = read_json_cached(Path(instance) / 'sessions' / sid / 'declaration.json')
    if not data or not data.get('work'):
        return None
    work = data['work']
    return {**work, 'elements': [name for name in work['elements'] if model is None or name in model['elements']],
            'session': sid}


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
    """The sessions that have worked on a pipeline's task, each once: its producer, its earlier peers and its
    present peer."""
    return list(dict.fromkeys(sid for sid in (pipeline['producer'], *pipeline['previous_peers'], pipeline['peer'])
                              if sid))


def pipeline_work(instance, pipeline, model=None):
    """Return the description with the latest `at` timestamp among the producer and its peers, or None.

    When an attempt changes hands, Runner.dispatch copies any existing declaration to the new producer's
    folder, so the board can show the successor's ID for unchanged text. A peer's post stays in that peer's
    folder and keeps the posting peer's ID across handovers until a newer description takes its place."""
    written = [entry for entry in (work_entry(instance, sid, model) for sid in pipeline_sessions(pipeline)) if entry]
    return max(written, key=lambda entry: entry['at']) if written else None


def assigned_element(model, pipeline):
    """The statement that the runner gave the pipeline's task, a formalizer's, as its own declaration names it now
    (knowledge.statement_now), or None. A pipeline of another role is given none."""
    name = pipeline.get('element')
    if not name:
        return None
    try:
        return statement_now(model, name)
    except KeyError:
        return None


def board(instance, state=None, model=None):
    """The work under way: for each pipeline that is not done, its role and stage, its current description
    (pipeline_work), the elements it bears on, and its question. A pipeline stays on the board until its review
    has ended.

    `elements` are those its description names, with the statement assigned to a formalizer (`element`). An
    exploration's question is its producer's declared question, or the question the runner assigned in its job
    while the explorer has not yet been launched."""
    instance = Path(instance)
    state = state or read_json(instance / 'runner/state.json')
    model = model or replay(instance)
    rows = []
    for pid, pipeline in state['pipelines'].items():
        if pipeline['stage'] == 'done':
            continue
        work = pipeline_work(instance, pipeline, model)
        element = assigned_element(model, pipeline)
        question = None
        if pipeline['role'] == 'explore':
            held = question_entry(instance, pipeline['producer'], model)
            assigned = state['jobs'][pid + ':producer']['task'].get('question')
            if held:
                question = held['id']
            elif assigned and (assigned in model['questions'] or assigned in model['question_aliases']):
                question = canonical_question(model, assigned)
        elif (pipeline.get('submission') or {}).get('held_question'):
            # When publication defers an explorer's account, the peer reconciling it carries the question.
            question = canonical_question(model, pipeline['submission']['held_question'])
        rows.append({'pipeline': pid, 'session': pipeline['producer'], 'role': pipeline['role'],
                     'stage': pipeline['stage'] if pipeline['producer'] else 'queued', 'work': work,
                     'element': element,
                     'elements': sorted({*(work['elements'] if work else ()), *([element] if element else ())}),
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
    keep the merged question until each pipeline ends. The question is not free while either holds it,
    and is free again once both have ended."""
    instance = Path(instance)
    state = state or read_json(instance / 'runner/state.json')
    model = model or replay(instance)
    rows = board(instance, state, model) if rows is None else rows
    occupied = {}
    for row in rows:
        if row['question']:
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
    for question, entry in table.items():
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
            result[question] = {'holders': holders, 'queue': queue}
    return result


def question_lease_table(instance, state=None, model=None):
    """Question leases in force, keyed by canonical question."""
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


def leave(table, sid, keep=None):
    """A session stands in at most one lease relation, so taking or joining one ends any other."""
    for question, entry in table.items():
        if question != keep:
            entry['holders'] = [h for h in entry['holders'] if h['session'] != sid]
            entry['queue'] = [w for w in entry['queue'] if w['session'] != sid]


def work(session, request_file):
    """Save a new work description in this session's declaration, replacing any inherited or earlier entry.

    The request is a JSON object with the three fields of WORK_FIELDS: `objective`, the mathematical objective
    the task has undertaken; `investigation`, free text on its approach, its current focus and its intermediate
    aims; and `elements`, the names of the elements of the canon the work bears on, which can be none. The
    runner copies an attempt's declaration to its successor. A peer posts in its own folder, and the board
    selects the latest description from the producer's and peers' declarations
    (pipeline_work). It holds nothing, so nothing of another session's work refuses it. The command refuses
    only what is no description: a field missing, empty or of the wrong kind, a field it does not know, and a
    name that is no element of the canon."""
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    if inp['role'] not in WORK_ROLES:
        raise ValueError('only attempts and peers describe the work of their task; an explorer occupies a question, '
                         'and other roles pursue their assigned responsibilities')
    source = Path(request_file).resolve()
    if not source.is_file():
        raise ValueError(f'{source} is not a file; write the description in a file and name that file after --file. '
                         'A relative path is read from the folder in which the command is run')
    try:
        request = read_json(source)
    except ValueError as exc:
        # The parser's own sentence names no file, and the command reads several.
        raise ValueError(f'{source} is not UTF-8 JSON: {exc}') from None
    if not isinstance(request, dict) or set(request) != set(WORK_FIELDS):
        raise ValueError('a description of work is an object with exactly the fields "objective", "investigation" '
                         'and "elements"')
    for field in ('objective', 'investigation'):
        if not (isinstance(request[field], str) and request[field].strip()):
            raise ValueError(f'"{field}" is the text of the description and cannot be empty')
    if not isinstance(request['elements'], list) or not all(isinstance(name, str) for name in request['elements']):
        raise ValueError('"elements" is a list of the names of elements of the canon, and can be empty')
    names = list(dict.fromkeys(name.strip() for name in request['elements']))
    # The names are asked of the index, which is all a replay would give of them here.
    entries = Canon(Path(inp['instance'])).load_index()['entries']
    unknown = [name for name in names if name not in entries]
    if unknown:
        raise ValueError('not elements of the canon: ' + ', '.join(unknown) + '; name each declaration as the canon '
                         'shows it, and state what is not in the canon yet in the objective or the investigation')
    entry = {'objective': request['objective'].strip(), 'investigation': request['investigation'].strip(),
             'elements': names, 'at': time.time()}
    # The session alone writes its declaration while it runs: the runner writes the declaration of a session
    # before launching it (Runner.dispatch), and an explorer, which takes its question into its own, describes no
    # work. So no lock is needed, and the file is replaced whole (write_json).
    path = session / 'declaration.json'
    data = read_json(path) if path.exists() else {'at': entry['at']}
    data['work'] = entry
    write_json(path, data)
    return {'described': True, 'work': entry}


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
               if r['pipeline'] != pipeline and r['question'] == question]
    if len(holders) == 1:
        return (holders[0] + ' holds this question. See occupied_by for the active work and holders for leases. '
                'Check the board for the exploration or reconciliation in progress and choose another open question.')
    if holders:
        return (' and '.join(holders) + ' hold this question. See occupied_by for the active work and holders '
                'for leases. Choose another open question '
                'while any of them still holds it.')
    if (question != ROOT_QUESTION and model['questions'][ROOT_QUESTION]['state'] == 'open'
            and root_free(rows, table, sid)):
        return ('The question about the whole problem has priority. Lease and take ' + ROOT_QUESTION + ' instead.')
    return None


def root_free(rows, table, sid):
    """Whether no exploration holds question 0 and no other session holds or waits for its lease.

    With question 0 open, this is the runner's count of it as free; the caller checks that it is open."""
    if any(r['question'] == ROOT_QUESTION for r in rows):
        return False
    entry = table.get(ROOT_QUESTION, {'holders': [], 'queue': []})
    return not any(x['session'] != sid for x in entry['holders'] + entry['queue'])


def question_view(question, table, rows):
    entry = table.get(question, {'holders': [], 'queue': []})
    return {'question': question, 'holders': [h['session'] for h in entry['holders']],
            'queue': [w['session'] for w in entry['queue']],
            'occupied_by': [r['session'] for r in rows if r['question'] == question]}


def save_question_leases(instance, table, state):
    write_json(Path(instance) / 'runner' / 'question-leases.json', normalize(table, state))


def question_lease(session, question):
    """Take a question's lease if no one holds it. A refusal records nothing."""
    inp, instance = question_context(session)
    sid = inp['session']
    research = Research(instance)
    with claims_lock(instance):
        model, state = research.held(), read_json(instance / 'runner/state.json')
        question = known_question(model, question)
        rows, table = board(instance, state, model), question_lease_table(instance, state, model)
        reason = question_blocked(model, rows, table, question, inp.get('pipeline'), sid)
        entry = table.get(question, {'holders': [], 'queue': []})
        mine = any(h['session'] == sid for h in entry['holders'])
        if reason is None and entry['holders'] and not mine:
            reason = ("Another session holds this question's lease. Wait for it with commands.question_wait "
                      'or choose another question.')
        if reason:
            return {'leased': False, 'reason': reason, **question_view(question, table, rows)}
        leave(table, sid, keep=question)
        if not mine:
            table[question] = {'holders': [{'session': sid, 'since': time.time()}], 'queue': entry['queue']}
        save_question_leases(instance, table, state)
        return {'leased': True, **question_view(question, table, rows)}


def question_wait(session, question, timeout=None):
    """Join the question's queue and return once the lease is this session's, or at the timeout."""
    inp, instance = question_context(session)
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
            # (Research.stands). The questions taken and the leases, which the commands of sessions change
            # without the runner, are read at every look.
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
            question = known_question(model, question)
            rows, table = board(instance, state, model), question_lease_table(instance, state, model)
            reason = question_blocked(model, rows, table, question, inp.get('pipeline'), sid)
            if reason:
                # Only the place on this question ends; a place on another one is kept.
                entry = table.get(question)
                if entry:
                    entry['holders'] = [h for h in entry['holders'] if h['session'] != sid]
                    entry['queue'] = [w for w in entry['queue'] if w['session'] != sid]
                    save_question_leases(instance, table, state)
                return {'leased': False, 'reason': reason, **question_view(question, table, rows)}
            entry = table.setdefault(question, {'holders': [], 'queue': []})
            joined = not any(x['session'] == sid for x in entry['holders'] + entry['queue'])
            if joined and looked:
                # The place this wait took is gone. For a session still at work, a later command of its own did
                # that: a release, or a lease or a wait elsewhere, which ends every other place of the session
                # (leave). Such a command can come while this one still waits, because a shell tool returns to
                # its session and leaves the command running. Joining again would undo the release, or end the
                # place that command took, so the wait ends here and leaves the table as that command wrote it.
                return {'leased': False,
                        'reason': 'A later command of your session gave up its place on this question.',
                        **question_view(question, table, rows)}
            looked = True
            if joined:
                leave(table, sid, keep=question)
                entry['queue'].append({'session': sid, 'since': time.time()})
            table = normalize(table, state)
            leased = any(h['session'] == sid for h in table.get(question, {}).get('holders', []))
            # The table is written when this look changed this session's place in it: the session joined the
            # queue, or the lease is now its own. A look that finds the session still waiting writes nothing.
            # Every reader of the table drops the sessions that ended and passes a free lease on for itself
            # (normalize), so the table reads the same whether or not it was written again.
            if joined or leased:
                save_question_leases(instance, table, state)
            if leased:
                return {'leased': True, **question_view(question, table, rows)}
            position = [w['session'] for w in table[question]['queue']].index(sid) + 1
        if deadline is not None and time.monotonic() >= deadline:
            return {'leased': False, 'waiting': True, 'position': position, 'timeout': True,
                    'hint': 'You kept your place. Run commands.question_wait again or give it up with commands.question_release.',
                    **question_view(question, table, rows)}
        time.sleep(WAIT_POLL_SECONDS)


def question_release(session, question):
    """Give up a question's lease, or leave its queue, without taking the question."""
    inp, instance = question_context(session)
    research = Research(instance)
    with claims_lock(instance):
        model, state = research.held(), read_json(instance / 'runner/state.json')
        question = known_question(model, question)
        table = question_lease_table(instance, state, model)
        entry = table.get(question, {'holders': [], 'queue': []})
        entry['holders'] = [h for h in entry['holders'] if h['session'] != inp['session']]
        entry['queue'] = [w for w in entry['queue'] if w['session'] != inp['session']]
        save_question_leases(instance, table, state)
        return {'released': True, **question_view(question, normalize(table, state), board(instance, state, model))}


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
            return refuse('You still have the lease. Release it with commands.question_release. ' + reason)
        path = Path(session).resolve() / 'declaration.json'
        data = read_json(path) if path.exists() else {'at': time.time()}
        if data.get('question'):
            return refuse('This session already occupies question ' + data['question']['id'] +
                          '. Release the unused lease with commands.question_release and continue your exploration.')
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
    # Messages stay in the original inbox even when the board shows a successor's ID.
    # Producers and peers can read messages sent to earlier producers listed in the producing job's
    # `continues`. A peer can also read messages sent to the pipeline's producer or submission folder
    # and to earlier peers. For messages from other inboxes, `to` identifies the original recipient.
    # We skip publication notices in those inboxes because they describe changes announced to the
    # earlier sessions. Only coordination messages have a `from` field.
    # Reviewers and sessions without a pipeline see only their own inbox.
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
    return {'revision': model['sequence'], 'root_state': model['root_state'], 'board': rows,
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


def repair_round(pipelines, pid):
    """Which repair the candidate of the pipeline `pid` is: 0 where it is no repair, and otherwise how many repairs
    that reviews asked for lead to it, this one included.

    A pipeline is a repair when its submission is what a review wanted repaired (`role` 'review', Runner.queue_repairs,
    also where one peer joins that repair to a reconciliation) or when its submission carries `repair` true: a
    reconciliation that follows up a repair is still that repair. The first repair is the ordinary one that every
    review may ask for. The review of a repair asks for another only by explaining, in `repair_exception` of its
    assessment, the outstanding defect that warrants it (check.repairs_check, Runner.repair_submission). A
    reconciliation alone repairs nothing and counts no round, and neither does a new session of the same pipeline,
    such as a peer that replaces one that failed. The rounds are counted along `task` of each submission, the pipeline
    that the work came from."""
    pipeline = pipelines.get(pid) if pid else None
    submission = (pipeline or {}).get('submission') or {}
    if submission.get('role') != 'review' and submission.get('repair') is not True:
        return 0
    rounds, seen = 0, set()
    while pid and pid not in seen and pid in pipelines:
        seen.add(pid)
        submission = pipelines[pid].get('submission') or {}
        rounds += submission.get('role') == 'review'
        pid = submission.get('task')
    return max(rounds, 1)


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
                    f"{pipeline['stage']}. Continue your work. You can submit another part once that pipeline "
                    'leaves the board.')
    seen = set(state['seen_requests'])
    for path in sorted((Path(instance) / 'control/requests').glob('*.json')):
        if path.name not in seen:
            request = read_json(path)
            if request.get('kind') == 'submission' and request.get('task') == task:
                return (f'your task already has a submission that the runner has not collected yet, {path}. '
                        'Keep working. Follow that request as described in context/reference/retained-work.md '
                        'under "Following a submission" before sending another part.')
    return None


def submit(session, folder):
    """Give a folder of a producing session's work to a peer while the session's task goes on: (the request, the
    number of files copied).

    The folder is laid out as an output/ (submission_folder) and lies inside the session's own folder. Its copy
    becomes a request of the kind `submission` (copy_submission), and the runner gives a copy of that to a peer of
    a pipeline of its own (Runner.take_submission). The task of the session is not touched: it stays at the stage
    `producing` with its description of its work or its question. Refused, with the reason: a session of another role, a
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
    help_text = {
        'updates': 'Read the current research state, board, questions and messages.',
        'work': 'As an attempt or peer, update your board description. Others can pursue the same problem.',
        'message': 'Send a UTF-8 text file to a session inbox. Delivery does not confirm that it was read.',
        'question-lease': 'As an explorer choosing a question, get the lease first. Then use question-take.',
        'question-wait': 'As an explorer, wait in the queue for a lease. Use question-take once you have it.',
        'question-release': 'As an explorer, give up a lease or queue place. A question already taken stays yours.',
        'question-take': 'As an explorer with a lease, take one question for the exploration.',
        'submit': 'As an attempt, explorer or formalizer, request a peer for a finished part and keep working.',
    }
    for name, description in help_text.items():
        p = sub.add_parser(name, help=description, description=description)
        p.add_argument('session', type=Path, help='your session folder')
        if name.startswith('question-'):
            p.add_argument('question', help='question ID from the frontier or updates')
        if name == 'question-wait':
            # Without --timeout the command waits until the lease is its session's, the wait is refused, or a
            # later command of the session gives the place up (question_wait).
            p.add_argument('--timeout', type=float, default=None, metavar='SECONDS',
                           help='return with exit code 124 and keep your place if the wait times out')
        if name == 'work':
            p.add_argument('--file', required=True, type=Path,
                           help='UTF-8 JSON with objective and investigation as text and elements as a list of '
                                'Lean names in the canon (see context/reference/work.md)')
        if name == 'message':
            p.add_argument('target', help='recipient session ID or the session field of an active submission row')
            p.add_argument('--file', required=True, type=Path, help='file containing your message')
        if name == 'submit':
            p.add_argument('--folder', required=True, type=Path,
                           help='self-contained folder inside your session with report.md at the top and no filesystem links')
    args = parser.parse_args()
    try:
        code = 0
        if args.command == 'work':
            result = work(args.session, args.file)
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
