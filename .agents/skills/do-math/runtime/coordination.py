"""Coordinate with other researchers in this instance. Start with updates to see who is
working on what and read your messages. Use the command arrays in input.json. For example,
commands.question_wait runs question-wait."""
import argparse
import json
import os
from pathlib import Path
import shutil
import time
import uuid
from availability import availability_view, retain_snapshot
from canon import Canon
from knowledge import ROOT_QUESTION, canonical_question, replay, replay_stamp, resolved_by, statement_now
from runtime_support import (InstanceLock, alive, copy_to_disk, file_stamp, read_bytes, read_json, read_json_cached,
                             remove_tree, rename_directory, require_current_instance, write_json)
from settings import PRODUCERS

CLAIM_LOCK_SECONDS = 30.0
WAIT_POLL_SECONDS = 1.0
WORK_ROLES = ('attempt', 'peer')
WORK_FIELDS = ('objective', 'investigation', 'elements')
QUESTION_ROLES = ('explore',)
# The runner counts these sessions against its concurrency limit. They also keep the Lean broker running.
ACTIVE_STATUSES = ('starting', 'running', 'publishing')


def claims_lock(instance):
    """Serialize changes that need the instance lock. The OS releases it if the holder dies."""
    return InstanceLock(Path(instance) / 'runner' / 'claims.lock', wait=CLAIM_LOCK_SECONDS,
                        refusal='another coordination change is still in progress; run the command again')


class Research:
    """Build the research model before taking the coordination lock and validate it under the lock.

    Replaying a long run can take seconds. Let commands do that work concurrently. Record the
    input stamp before replay so a publication during replay invalidates the model too. If the
    inputs have changed when we acquire the lock, rebuild once while holding it.
    """

    def __init__(self, instance):
        self.instance, self.model = instance, None
        self.build()

    def build(self):
        # Release the previous model before replay to avoid holding two copies.
        self.model = None
        self.stamp = replay_stamp(self.instance)
        self.model = replay(self.instance)

    def stands(self):
        """Return whether the inputs still match the stamp taken before replay."""
        return replay_stamp(self.instance) == self.stamp

    def held(self):
        """The model of the research as it stands now. Called under the instance's lock."""
        if not self.stands():
            self.build()
        return self.model


def session_live(state, sid):
    """Treat a starting or running session as live until both known processes are gone."""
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
    """Return the question assigned to or taken by this explorer, using its current ID."""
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
    """List the current producer or submission folder and all peer IDs, each once."""
    return list(dict.fromkeys(sid for sid in (pipeline['producer'], *pipeline['previous_peers'], pipeline['peer'])
                              if sid))


def pipeline_work(instance, pipeline, model=None):
    """Return the latest description in pipeline order, or None if nobody has posted.

    Runner.dispatch copies an attempt's declaration to its successor. Each peer
    posts in its own folder. The sessions work in sequence, even if the clock
    moves back between posts.
    """
    for sid in reversed(pipeline_sessions(pipeline)):
        entry = work_entry(instance, sid, model)
        if entry:
            return entry
    return None


def assigned_element(model, pipeline):
    """Return the current name of the statement assigned for formalization, if any.

    The assigned proof may have its own name or may have moved since assignment.
    """

    name = pipeline.get('element')
    if not name:
        return None
    try:
        return statement_now(model, name)
    except KeyError:
        return None


def board(instance, state=None, model=None):
    """List every unfinished pipeline, including those waiting for publication.

    A row's session is its producer or submission folder. The description can come from a different
    folder (pipeline_work). Include the assigned statement in elements even without a description.
    A question can come from an exploration's declaration or assignment, or from a submission carrying
    an account deferred at publication. Use the surviving question ID after a merge.
    """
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
            # A deferred account keeps its question occupied through reconciliation. For q0,
            # the hold transfers only if the entire contribution was deferred.
            question = canonical_question(model, pipeline['submission']['held_question'])
        rows.append({'pipeline': pid, 'session': pipeline['producer'], 'role': pipeline['role'],
                     'stage': pipeline['stage'] if pipeline['producer'] else 'queued', 'work': work,
                     'element': element,
                     'elements': sorted({*(work['elements'] if work else ()), *([element] if element else ())}),
                     'question': question})
    return rows


def question_availability(instance, state=None, model=None, rows=None, *, leases=None):
    """List free questions, the folders holding each occupied question and the pipelines still choosing.

    A question is free if it is open, no row holds it and no live session holds or awaits its lease.
    Keep an entry even for an assigned question whose producer ID is still None. A merge can leave
    several pipelines holding the same question. A reconciliation can carry the hold to a new pipeline.

    Count explorations still choosing only at the queued and producing stages. For dispatch the
    runner can supply a different set of rows (Runner.question_view). In particular it skips stale
    assignments on launch retries but keeps the questions of tasks awaiting successors."""
    instance = Path(instance)
    state = state or read_json(instance / 'runner/state.json')
    model = model or replay(instance)
    rows = board(instance, state, model) if rows is None else rows
    occupied = {}
    for row in rows:
        if row['question']:
            occupied.setdefault(row['question'], []).append(row['session'])
    if leases is None:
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
    """Give up the session’s other leases and queue positions when it claims a new place."""
    for question, entry in table.items():
        if question != keep:
            entry['holders'] = [h for h in entry['holders'] if h['session'] != sid]
            entry['queue'] = [w for w in entry['queue'] if w['session'] != sid]


def work(session, request_file):
    """Replace this session's board description. Other work never blocks a post.

    Validate the entire request before replacing the file. An empty list of elements is legitimate
    when the investigator has no canon name for the work yet. See pipeline_work for inheritance."""
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    require_current_instance(inp['instance'])
    if inp['role'] not in WORK_ROLES:
        raise ValueError('On the board, only attempts and peers can post descriptions. '
                         'Check the board in commands.updates. It shows the statement assigned to a formalizer '
                         'and the question an explorer was assigned or has taken, if any.')
    source = Path(request_file).resolve()
    if not source.is_file():
        raise ValueError(f'{source} is not a file. Use --file with the path to your JSON description. '
                         'A relative path starts in the current directory.')
    try:
        request = read_json(source)
    except ValueError as exc:
        # The parser's own sentence names no file, and the command reads several.
        raise ValueError(f'{source} is not UTF-8 JSON: {exc}') from None
    if not isinstance(request, dict) or set(request) != set(WORK_FIELDS):
        raise ValueError('The board description must be a JSON object with exactly three fields, '
                         '"objective", "investigation" and "elements".')
    for field in ('objective', 'investigation'):
        if not (isinstance(request[field], str) and request[field].strip()):
            raise ValueError(f'Give "{field}" as a nonempty string in the board description.')
    if not isinstance(request['elements'], list) or not all(isinstance(name, str) for name in request['elements']):
        raise ValueError('Give "elements" as a list of full Lean names in the current canon. Use [] if none apply.')
    names = list(dict.fromkeys(name.strip() for name in request['elements']))
    # The current index suffices to validate declaration names.
    entries = Canon(Path(inp['instance'])).load_index()['entries']
    unknown = [name for name in names if name not in entries]
    if unknown:
        raise ValueError('These names are not elements of the canon: ' + ', '.join(unknown) + '. Use full Lean names '
                         'from the current canon. Describe proposed statements and definitions in "objective" '
                         'or "investigation". Use [] if no existing elements apply.')
    entry = {'objective': request['objective'].strip(), 'investigation': request['investigation'].strip(),
             'elements': names, 'at': time.time()}
    # Runner.dispatch writes an inherited declaration before launch. After that only the session
    # writes this file. Explorers use the separate question commands. Replace the whole file at once.
    path = session / 'declaration.json'
    data = read_json(path) if path.exists() else {'at': entry['at']}
    data['work'] = entry
    write_json(path, data)
    return {'described': True, 'work': entry}


def question_context(session):
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    if inp['role'] not in QUESTION_ROLES:
        raise ValueError('Any researcher can read a question, but only explorers can select one. '
                         'To read it, use question <id> with commands.canon.')
    return inp, Path(inp['instance'])


def known_question(model, question):
    if question not in model['questions'] and question not in model['question_aliases']:
        raise ValueError('unknown question')
    return canonical_question(model, question)


def question_blocked(model, rows, table, question, pipeline, sid):
    """Explain why the explorer cannot take the question, or return None.

    Check q0 priority again here. It can become available after an explorer starts choosing.
    Resolution prevents a new choice but leaves existing holds intact. After a merge, every
    exploration that held either question keeps its hold on the survivor.
    """

    if model['questions'][question]['state'] != 'open':
        if question == ROOT_QUESTION:
            return ('Question q0 is resolved. The root or its negation is formally settled. '
                    'Use question q0 with commands.canon to see which proofs settled it.')
        grounds = ', '.join(resolved_by(model['questions'][question]))
        return (f'Question {question} is resolved. See {grounds}. '
                f'Use question {question} with commands.canon to check the account and its evidence.')
    holders = [r['session'] or r['pipeline'] for r in rows
               if r['pipeline'] != pipeline and r['question'] == question]
    if holders:
        who = ' and '.join(holders)
        verb = 'holds' if len(holders) == 1 else 'hold'
        return (f'{who} {verb} this question. Look for the question ID on the board in commands.updates. '
                'In this response, occupied_by lists the producer or submission folders, with null for a '
                'queued assignment. The holders list identifies lease holders. A lease alone cannot '
                'give you a question held by another exploration or a peer reconciling its work.')
    if (question != ROOT_QUESTION and model['questions'][ROOT_QUESTION]['state'] == 'open'
            and root_free(rows, table, sid)):
        return ('Question q0 takes priority. It is open and unoccupied, and nobody else holds or is waiting '
                'for its lease. Keep any question already assigned or taken. Lease and take q0 only if '
                'you have no question yet and decide to take one. If you already hold the lease on q0, '
                'you can use commands.question_take directly even though commands.updates shows free: false.')
    return None


def root_free(rows, table, sid):
    """Whether no exploration holds question 0 and no other session holds or waits for its lease.

    This priority check ignores the caller's own place. The free flag in updates counts every place."""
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
    saved = normalize(table, state)
    write_json(Path(instance) / 'runner' / 'question-leases.json', saved)
    return saved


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
            reason = ("Another session holds this question's lease. Use commands.question_wait to join the queue "
                      'or choose another eligible question. See “Choosing a question” in context/roles/explore.md.')
        if reason:
            return {'leased': False, 'reason': reason, **question_view(question, table, rows)}
        leave(table, sid, keep=question)
        if not mine:
            table[question] = {'holders': [{'session': sid, 'since': time.time()}], 'queue': entry['queue']}
        table = save_question_leases(instance, table, state)
        view = question_view(question, table, rows)
        if sid not in view['holders']:
            return {'leased': False, 'reason': 'Your session is no longer active.', **view}
        return {'leased': True, **view}


def question_wait(session, question, timeout=None):
    """Wait for a lease until success, refusal or timeout. A timeout preserves the queue position."""
    inp, instance = question_context(session)
    sid = inp['session']
    deadline = None if timeout is None else time.monotonic() + timeout
    stamp = model = state = research = None
    fresh = looked = False
    while True:
        if research is None:
            # Only the first poll after a rebuild uses a fresh model.
            research, fresh = Research(instance), True
        with claims_lock(instance):
            # The event and index can become visible before the next runner save.
            # Check the research independently, but reread the large state only on change.
            current = file_stamp(instance / 'runner/state.json')
            if not research.stands():
                if not fresh:
                    research = model = None
                    continue
                research.build()
            model = research.model
            if current != stamp:
                stamp, state = current, read_json(instance / 'runner/state.json')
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
                    table = save_question_leases(instance, table, state)
                return {'leased': False, 'reason': reason, **question_view(question, table, rows)}
            entry = table.setdefault(question, {'holders': [], 'queue': []})
            joined = not any(x['session'] == sid for x in entry['holders'] + entry['queue'])
            if joined and looked:
                # A shell can leave this wait running while the session releases its place
                # or joins another queue. Rejoining here would undo that later choice.
                return {'leased': False,
                        'reason': 'Your session gave up its place on this question in a later command.',
                        **question_view(question, table, rows)}
            looked = True
            if joined:
                leave(table, sid, keep=question)
                entry['queue'].append({'session': sid, 'since': time.time()})
            # The read already promoted the first waiter if the lease was free.
            # Save new entries and promotions, but skip writes while still waiting.
            if joined or any(h['session'] == sid for h in entry['holders']):
                table = save_question_leases(instance, table, state)
            view = question_view(question, table, rows)
            if sid in view['holders']:
                return {'leased': True, **view}
            if sid not in view['queue']:
                return {'leased': False, 'reason': 'Your session is no longer active.', **view}
            position = view['queue'].index(sid) + 1
        if deadline is not None and time.monotonic() >= deadline:
            return {'leased': False, 'waiting': True, 'position': position, 'timeout': True,
                    'hint': 'The wait timed out. You kept your place. Run commands.question_wait again '
                            'or use commands.question_release to leave the queue.',
                    **view}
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
        table = save_question_leases(instance, table, state)
        return {'released': True, **question_view(question, table, board(instance, state, model))}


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
            return refuse('You have no lease on this question. Check your assignment and the live board in commands.updates. '
                          'If you are still choosing, use commands.question_lease or commands.question_wait.')
        reason = question_blocked(model, rows, table, question, inp.get('pipeline'), sid)
        if reason:
            return refuse('You still hold the lease on this question. Release it with commands.question_release. ' + reason)
        path = Path(session).resolve() / 'declaration.json'
        data = read_json(path) if path.exists() else {'at': time.time()}
        if data.get('question'):
            current = canonical_question(model, data['question']['id'])
            return refuse(f'Your exploration already occupies question {current}. Keep that question and use '
                          'commands.question_release to give up the unused lease.')
        data['question'] = {'id': question, 'at': time.time(), 'by': 'session'}
        write_json(path, data)
        table[question]['holders'] = [h for h in table[question]['holders'] if h['session'] != sid]
        table = save_question_leases(instance, table, state)
        rows = board(instance, state, model)
        return {'taken': True, 'at': data['question']['at'], **question_view(question, table, rows)}


def updates(session):
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    instance = Path(inp['instance'])
    research = Research(instance)
    with claims_lock(instance):
        model = research.held()
        state = read_json(instance / 'runner/state.json')
        rows = board(instance, state, model)
        leases = question_lease_table(instance, state, model)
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
    # Show messages in order of arrival. A filename can be a random message ID or a publication ID.
    # Sorting by name alone could put a correction before the message it corrects.
    arrived = sorted(((path, to) for folder, to in inboxes for path in folder.glob('*.json')),
                     key=lambda item: (item[0].stat().st_mtime_ns, item[0].name))
    received = [entry if to is None else {**entry, 'to': to}
                for entry, to in ((read_json(path), to) for path, to in arrived)
                if to is None or 'from' in entry]
    availability = question_availability(instance, state, model, rows, leases=leases)
    free = set(availability['free'])
    # Who holds each question, and whether it is free. What a question asks is not sent again with every call:
    # the frontier lists the open questions with their statements, and the canon commands print any question.
    questions = [{'id': qid, 'state': q['state'],
                  'occupied_by': availability['occupied'].get(qid, []), 'free': qid in free}
                 for qid, q in model['questions'].items() if q['canonical'] == qid]
    # Board rows identify the source even after the work passes to a peer or reviewer.
    # Use session status here. A review job can still say running in the publication queue.
    sessions = [{'session': sid, 'role': s['role'], 'pipeline': state['jobs'][s['job']]['pipeline'],
                 'status': s['status']}
                for sid, s in state['sessions'].items() if s['status'] in ACTIVE_STATUSES]
    return {'revision': model['sequence'], 'root_state': model['root_state'], 'board': rows, 'sessions': sessions,
            'questions': questions, 'question_leases': leases,
            'availability_snapshot': snapshot,
            'concerns': model['concerns'],
            # Keep pending jobs visible even before a reviewer has a session.
            'comprehensive_reviews': [{k: j.get(k) for k in ('id', 'status', 'session', 'task')}
                                      for j in state['jobs'].values() if j['role'] == 'review'
                                      and j['task']['kind'] == 'comprehensive' and j['status'] in ('pending', 'running')],
            'messages': received}


def message(session, target, message_file):
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    instance = Path(inp['instance'])
    require_current_instance(instance)
    state = read_json(instance / 'runner/state.json')
    # A submission has a folder but no session. Its peers can see the inbox through updates,
    # even on a later retry. The reviewer reads only its own inbox.
    submitted = any(pipeline['role'] == 'submission' and pipeline['producer'] == target
                    and pipeline['stage'] in ('peer', 'review') for pipeline in state['pipelines'].values())
    if target not in state['sessions'] and not submitted:
        raise ValueError('Cannot send to an unknown recipient session. Use commands.updates to find a running '
                         'recipient under sessions. You can also use the session field of a submission that '
                         'is still with a peer or in review. Only peers on that pipeline can read messages sent '
                         'to the submission folder.')
    source = Path(message_file).resolve()
    if not source.is_file():
        raise ValueError(f'{source} is not a file. Use --file to give the path to a UTF-8 message file. A '
                         'relative path starts in the current directory.')
    try:
        text = source.read_text(encoding='utf-8-sig')
    except UnicodeDecodeError:
        # The decoder's own sentence names no file.
        raise ValueError(f'{source} is not UTF-8. Save the message as UTF-8 text and send it again.') from None
    if not text.strip():
        raise ValueError(f'Cannot send an empty coordination message. Add the text to {source} and try again.')
    directory = instance / 'sessions' / target / 'inbox'
    directory.mkdir(exist_ok=True)
    name = uuid.uuid4().hex
    write_json(directory / (name + '.json'), {'id': name, 'from': inp['session'], 'at': time.time(), 'text': text})
    return {'delivered': str(directory / (name + '.json'))}


def submission_folder(folder):
    """Validate a submission or intake folder and return its path, raising ValueError on failure.

    The peer starts with report.md. Reject links because copying them could pull in files
    from outside the submission. Runner.ingest_inputs checks the copy again at collection.
    """

    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError(f'{folder} is not a folder. Give the path of the folder containing report.md.')
    for path in (folder, *folder.rglob('*')):
        if path.is_symlink() or path.is_junction():
            raise ValueError(f'{path} is a filesystem link. Include a copy of the relevant material '
                             'in the submission instead.')
        if not path.is_dir() and not path.is_file():
            raise ValueError(f'{path} is not a regular file or directory. '
                             'Submit only ordinary files and directories.')
    report = folder / 'report.md'
    # read_bytes retries if another process briefly holds the report open.
    if not report.is_file() or not read_bytes(report).decode('utf-8-sig', errors='replace').strip():
        raise ValueError(f'{folder} needs a nonempty report.md at the top level. Tell the peer what the '
                         'work establishes and where to find the evidence in this folder.')
    return folder


def repair_round(pipelines, pid):
    """Count review requests for repairs along the parent links in submission.task.

    A replacement peer continues the same round. A reconciliation can continue a repair
    (repair=True) or include a new repair request (role='review'). Only a new request
    counts as another round. After the first, check.repairs_check and Runner.repair_submission
    require the reviewer to justify it in repair_exception.
    """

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
    """Return the request ID, the path to the independent copy, and a list of file counts
    in the order of the destinations in places.

    Each key in places is a destination inside the copy. A submission uses the empty
    string for its root. An ordered intake uses numbered subfolders starting at 1.
    Finish writing the copy before exposing it under its final name. The runner can
    collect a request as soon as its JSON file appears.
    """

    rid = 'request' + uuid.uuid4().hex
    copy = Path(instance) / 'control/requests' / f'{rid}-{kind}'
    staging = copy.with_name(copy.name + '.part')
    destination = staging.resolve()
    for folder in places.values():
        if destination.is_relative_to(Path(folder).resolve()):
            raise ValueError(f'{folder} contains the destination for the submission copy. '
                             'Prepare a separate folder outside the instance.')
    counts = []

    def copy_file(source, target):
        copied = copy_to_disk(source, target)
        counts[-1] += 1
        return copied

    try:
        for place, folder in places.items():
            counts.append(0)
            shutil.copytree(folder, staging / place, copy_function=copy_file)
        rename_directory(staging, copy)
    except BaseException:
        # No request can name the staging folder.
        if staging.exists():
            remove_tree(staging)
        raise
    return rid, copy, counts


def unseen_requests(instance, state, ignored=()):
    """Propagate listing errors so callers cannot mistake an unreadable queue for an empty one."""
    folder = Path(instance) / 'control/requests'
    seen = set(state['seen_requests'])
    return [folder / name for name in os.listdir(folder)
            if name not in seen and name not in ignored and os.path.normcase(name).endswith('.json')]


def submission_in_process(instance, state, task):
    """Return the reason a direct submission blocks another one, or None.

    `task` is the pipeline of the producing task that submits, and the parts of one task go to a peer
    one at a time. An organizer has no pipeline and gives None: what it submits is no part of a task,
    and no earlier submission holds it, as none holds the operator's.

    Check the saved pipelines before looking for uncollected requests. Runner.take_submission
    marks the request as seen and adds its pipeline in the same save. If that happens between
    reads, the request file is still there and the earlier state still counts it as unseen.
    """

    if task is None:
        return None
    for pid, pipeline in state['pipelines'].items():
        if (pipeline.get('submission') or {}).get('task') == task and pipeline['stage'] != 'done':
            return (f'Your submission is at the {pipeline["stage"]} stage of pipeline {pid}. '
                    'You can submit another part once that pipeline finishes. You can continue or finish '
                    'your investigation without waiting. Check what entered the canon '
                    'before relying on the earlier result.')
    for path in sorted(unseen_requests(instance, state)):
        request = read_json(path)
        if request.get('kind') == 'submission' and request.get('task') == task:
            return (f'The runner has yet to collect your earlier submission request {path}. '
                    'You can continue your investigation without waiting. Check the earlier request '
                    'before submitting another part. See "Following a submission" in '
                    'context/reference/retained-work.md.')
    return None


def submit(session, folder):
    """Request peer work on a copy while the submitting session goes on with its own work.

    A producer submits a finished part of its investigation. An organizer submits work that its own
    change may not carry, such as a change of an argument or a new claim, which reaches the canon
    through a peer and a review. The request names the pipeline of the producer's task under `task`,
    and None for an organizer, whose assignment has no pipeline, as for a submission of the operator
    (runner.main, `submit`). Each submission that the runner collects starts one peer session, whose
    candidate one review judges (Runner.take_submission).

    Return the request path and file count. Only collection by Runner.ingest_inputs creates
    the submission pipeline. Leave the producer’s output timestamps untouched because
    runner.finished_before_reconsideration uses them to interpret an interrupted turn.
    """

    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    instance, sid, role = Path(inp['instance']), inp['session'], inp['role']
    require_current_instance(instance)
    if role not in (*PRODUCERS, 'organizer'):
        raise ValueError('Only attempts, explorers, formalizers and organizers can submit work to a peer. '
                         f'Follow the {role} guide to hand on your work.')
    state = read_json(instance / 'runner/state.json')
    if not session_live(state, sid):
        raise ValueError(f'The runner does not show session {sid} as active. Only a running session can submit.')
    supplied = Path(folder)
    folder = supplied.resolve()
    if session not in folder.parents:
        raise ValueError(f'{folder} is not a folder inside your session folder {session}. '
                         'Assemble the part in its own folder under work/ and submit that folder.')
    submission_folder(supplied)
    # Avoid copying a large folder if an earlier submission already blocks this one.
    held = submission_in_process(instance, state, inp['pipeline'])
    del state
    if held is not None:
        raise ValueError(held)
    rid, copy, (files,) = copy_submission(instance, {'': folder})
    # Copy outside the lock, then recheck under it so concurrent submissions from the
    # same task cannot both succeed.
    path = instance / 'control/requests' / (rid + '.json')
    written = None
    try:
        with claims_lock(instance):
            state = read_json(instance / 'runner/state.json')
            if not session_live(state, sid) or (session / 'retention.json').exists():
                raise ValueError(f'Session {sid} ended before the submission could be recorded. '
                                 'No request was written.')
            held = submission_in_process(instance, state, inp['pipeline'])
            if held is None:
                write_json(path, {'kind': 'submission', 'folder': str(copy), 'reason': None, 'by': sid,
                                  'role': role, 'task': inp['pipeline']})
                written = path
    finally:
        if written is None:
            # The runner can see the request before we assign written.
            try:
                path.stat()
            except FileNotFoundError:
                remove_tree(copy)
    if written is None:
        raise ValueError(held)
    return {'request': str(written), 'files': files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    help_text = {
        'updates': 'Read your messages and check the current revision, root_state, board and questions. '
                   'The session field on the board names the producer or submission folder when available. '
                   'To find the researcher handling the work, look under sessions for a running session '
                   'with the right role and pipeline. '
                   'Find an organizer by role. For a review of published work, match the session ID '
                   'in comprehensive_reviews. '
                   'A session marked publishing has finished.',
        'work': 'Post your objective and current investigation before starting research on an attempt '
                'or developing a contribution as a peer. Keep an inherited description if it still fits. '
                'Each post replaces the previous description without reserving any statement. '
                'Once you post during an attempt, you can no longer end it with no_research.',
        'message': 'Send a message to another session. Address reviewers and organizers directly by session ID. '
                   'The receipt confirms delivery to an inbox. It cannot tell you whether anyone read the message.',
        'question-lease': 'Request a turn to take a question. Check your pipeline in updates first. '
                          'Keep any question already assigned or taken. A successful lease request gives up '
                          'your place on any other question. A refusal leaves your place unchanged.',
        'question-wait': 'Join the queue for a lease, giving up your place on any other question. '
                         'A timeout preserves your place. If the wait is refused, '
                         'you lose your place on this question. Once you have the lease, '
                         'use question-take or question-release.',
        'question-release': 'Give up a lease or leave the queue. A question you have already taken stays '
                            'with your exploration.',
        'question-take': 'Use your lease to take a question for the whole exploration. '
                         'Success ends the lease and commits you to the question. A refusal leaves any lease '
                         'in place. Release an unused lease with question-release.',
        'submit': 'Submit a finished part of an attempt, exploration or formalization while you keep working. '
                  'As an organizer, submit work that your own change cannot carry. Each submission the runner '
                  'collects starts one peer session and one review. '
                  'The command copies the folder. Save the request path so you can check whether the runner '
                  'accepted the copy. Later edits to the original will not reach the peer. '
                  'See "Following a submission" in context/reference/retained-work.md.',
    }
    for name, description in help_text.items():
        p = sub.add_parser(name, help=description, description=description)
        p.add_argument('session', type=Path, help='your session folder')
        if name.startswith('question-'):
            p.add_argument('question', help='question ID from the frontier or updates. After a merge, the response gives '
                           'the surviving ID under question even if you supplied an old ID.')
        if name == 'question-wait':
            # Without --timeout the command waits until the lease is its session's, the wait is refused, or a
            # later command of the session gives the place up (question_wait).
            p.add_argument('--timeout', type=float, default=None, metavar='SECONDS',
                           help='return with exit code 124 and keep your place if the wait times out')
        if name == 'work':
            p.add_argument('--file', required=True, type=Path,
                           help='UTF-8 JSON file with exactly three fields. Describe your aim in objective and '
                                'your current work in investigation. Both need nonempty text. In elements, list '
                                'full Lean names from the current canon or use [] if none apply. '
                                'See context/reference/work.md.')
        if name == 'message':
            p.add_argument('target', help='recipient session ID. While a submission is with a peer or in review, '
                           'you can also use its folder ID to reach peers on that pipeline.')
            p.add_argument('--file', required=True, type=Path, help='nonempty UTF-8 message file')
        if name == 'submit':
            p.add_argument('--folder', required=True, type=Path,
                           help='folder inside your session with a nonempty report.md at the top level. '
                                'Include all supporting files and omit filesystem links.')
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
