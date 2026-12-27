"""Derive the research state from the canon and the published events. Prose is never interpreted.

The canon's structural index says which declarations exist and what each uses; the summary of the
records says what their authors declared about them; the events carry review's judgments in the
order they were published. From these the standing of every element, the frontier and the state of
the root are computed afresh on each replay, so no session writes them.
"""
from copy import deepcopy
import json
from pathlib import Path

from canon import Canon, beyond_allowed, name_path, read_approaches, read_record
import canon_index
from runtime_support import (append_lines, appended_objects, file_stamp, holds_json, read_bytes, read_json,
                             require_current_instance, write_json, write_text)
from settings import allowed_axioms

ROOT_QUESTION = 'q0'
ROOT_QUESTION_STATEMENT = 'The root problem itself, taken as a whole.'
ROOT_QUESTION_GROUNDS = ('An explorer can use this question to study the root, the objects it concerns and the work '
                         'on the problem as a whole.')
# The words of each standing, as the materials of a paper give them (paper.py). The views and the canon
# commands say where a statement stands in the words of mathematics instead (status_parts).
STANDINGS = {'no_proof': 'no proof', 'not_confirmed': 'proof not confirmed',
             'held': 'correct, held back', 'accepted': 'accepted'}
REMAINING = ('no_proof', 'not_confirmed', 'held')


def canonical_question(model, question):
    """Questions are merged by the organizer; aliases lead to the surviving identity."""
    seen = set()
    while question in model['question_aliases']:
        if question in seen:
            raise ValueError('question alias cycle')
        seen.add(question)
        question = model['question_aliases'][question]
    return question


def instance_metadata(instance):
    """Runner commands and readers that replay publications share one instance check."""
    return require_current_instance(instance)


def new_model(instance, index=None, axioms=None):
    canon = Canon(instance)
    meta = instance_metadata(instance)
    supplied = index is not None
    while True:
        if not supplied:
            stamp = file_stamp(canon.index) if canon.index.exists() else None
            index = canon.load_index()
        # Runner.publish creates this copy before installing the index with this
        # revision and removes it only after records.json holds the same summary.
        try:
            summary = read_json(canon.instance / 'runner' / f"records-{index['revision']}.json")
        except FileNotFoundError:
            summary = read_json(canon.root / 'records.json') if (canon.root / 'records.json').exists() else {}
        if supplied or stamp == (file_stamp(canon.index) if canon.index.exists() else None):
            break
    elements = {}
    for name, entry in index['entries'].items():
        record = summary.get(name, {})
        elements[name] = {
            'name': name, 'kind': entry['kind'], 'module': entry['module'], 'statement': entry['statement'],
            'statement_hash': entry['statement_hash'], 'lean_proof': entry['lean_proof'],
            # What Lean reported for the declaration: every axiom its proof depends on (canon.update_index).
            'axioms': entry['axioms'],
            'uses': entry['uses'], 'statement_uses': entry['statement_uses'], 'library': entry['library'],
            'weight': record.get('weight', 'step'), 'short': record.get('short') or '',
            'description': record.get('description') or '', 'written_proof': bool(record.get('proof')),
            'proves': record.get('proves'), 'refutes': record.get('refutes'), 'source': record.get('source'),
            'approaches': record.get('approaches', []), 'verdict': None, 'concerns': [], 'findings': []}
    return {'root': meta['root'], 'root_declaration': meta['root'],
            'library': meta['library'], 'revision': index['revision'],
            'allowed_axioms': allowed_axioms(instance) if axioms is None else axioms,
            'elements': elements, 'pairs': index['pairs'],
            # For the index of the canon (canon_index): every module, also one that declares no element; for each
            # module the publication that added its first element (modules_brought), from which the summary of the
            # descriptions first says when each module came (canon_index.gather); and the reports that a
            # description did not lead a session to an element, from the published changes and the published
            # comprehensive reviews (change_event, assessment_event).
            'modules': sorted(index['modules']), 'module_since': {}, 'index_reports': [],
            'verdicts': {}, 'changes': {}, 'proof_versions': {},
            # The changes that organizers have studied, each with the sequence of the publication of the organizer
            # that studied it last, and what each organizer wrote of its batch (organization_event).
            'organized': {}, 'passes': [],
            # For each statement, the other proofs of it that organizers retired into it (organization_event). Such
            # a name is no element any more, so what the history holds under it is read with the history of the
            # statement (canon_tool.view, search.history_units).
            'retired': {},
            'questions': {ROOT_QUESTION: {'id': ROOT_QUESTION, 'statement': ROOT_QUESTION_STATEMENT,
                                          'grounds': ROOT_QUESTION_GROUNDS, 'source': None, 'origin': 'root',
                                          'resolutions': []}},
            'question_aliases': {}, 'question_proposals': [],
            # What review and the organizers wrote for the sessions that read a question later, which the view of
            # the question prints (canon_tool.question_view): review's judgment of each resolution a change
            # proposed, with its reason (change_event), and each merge with the organizer's reason
            # (organization_event).
            'resolution_verdicts': [], 'question_merges': [],
            'concerns': {}, 'findings': [], 'sequence': 0}


# ----------------------------------------------------------------------------- events

def concern_status(item):
    states = set(item['by_target'].values())
    item['status'] = next(iter(states)) if len(states) == 1 else 'mixed'


def concern_targets(item):
    """Yield the original target, its current name and whether it concerns the statement.

    A transfer can put two targets of one concern under one name. Keep the answers
    keyed as in the original proof_versions and follow moves only for lookup.
    """
    for key, version in item['proof_versions'].items():
        yield key, item['current_names'][key], version == 'statement'


def add_concerns(model, values, source, installed=()):
    for item in values:
        cid = source + '/' + item['id']
        versions = {name: proof_version(model, name) if version == 'candidate' else version
                    for name, version in item['proof_versions'].items()
                    if version != 'candidate' or name in installed}
        # A declined proposal stays in the assessment alone. After retirement, direct an
        # outstanding question to the surviving declaration without judging its proof.
        if not versions:
            continue
        current, earlier, statements = {}, [], []
        for name, version in versions.items():
            target = name
            if proof_version(model, name) is None:
                target = next((n for n, old in model['retired'].items() if name in old), name)
            current[name] = target
            if version == 'statement':
                statements.append(name)
            elif version != proof_version(model, name):
                earlier.append(name)
        model['concerns'][cid] = {**deepcopy(item), 'proof_versions': versions, 'current_names': current,
                                  'targets': list(dict.fromkeys(current.values())),
                                  'id': cid, 'source': source, 'status': 'pending', 'earlier': earlier,
                                  'statements': statements, 'by_target': dict.fromkeys(versions, 'pending'),
                                  'answers': {}}


def installed_proofs(kind, applied):
    """Declarations receiving a new version in this publication, after selection and reconciliation.

    A peer replaces even an exclusively written argument through "replace". An organizer uses that
    key to redirect references without changing the proof. Only a retirement displaces a proof then.
    """
    if kind == 'change':
        return set(applied['added']) | set(applied['replaced'])
    return set(applied['added']) | {item['into'] for item in applied.get('retired', [])}


def record_versions(model, kind, applied, sequence):
    """Keep the installation sequences a reviewer could have read, even if the proof changed before check.

    Replay starts with the final index, so reconstruct versions from ordered events alone. A first
    replacement displaces version zero. Retirement ends the name's use until a possible new addition.
    """
    versions = model['proof_versions']
    installed = installed_proofs(kind, applied)
    added = set(applied['added'])
    for name in sorted(installed):
        versions.setdefault(name, [] if name in added else [0]).append(sequence)
    for item in applied.get('retired', []):
        versions.setdefault(item['alternative'], [0]).append(None)
    return installed


def proof_version(model, name):
    """The version under this name, independent of any later judgment of the same proof."""
    return model['proof_versions'].get(name, [0])[-1]


def proof_changed(model, name, moved_from=None):
    """Carry a moved proof's reviews with it. Keep unresolved doubts about a displaced proof
    visible for investigation without treating them as findings against its successor."""
    for item in model['concerns'].values():
        if name not in item['targets'] and moved_from not in item['targets']:
            continue
        for key, current, statement in concern_targets(item):
            if current == moved_from:
                item['current_names'][key] = name
            elif current == name and not statement:
                if key not in item['earlier']:
                    item['earlier'].append(key)
                if item['by_target'][key] != 'cleared':
                    item['by_target'][key] = 'pending'
        item['targets'] = list(dict.fromkeys(item['current_names'].values()))
        concern_status(item)

    for item in model['findings']:
        named = item['elements']
        if name in item['statements'] or moved_from in item['statements']:
            if moved_from in named:
                item['elements'] = list(dict.fromkeys(name if n == moved_from else n for n in named))
                item['statements'] = list(dict.fromkeys(name if n == moved_from else n for n in item['statements']))
            continue
        if name not in named and moved_from not in named:
            continue
        unapplied = item['unapplied']
        follows = moved_from in named and moved_from not in item['earlier'] and moved_from not in unapplied
        item['elements'] = list(dict.fromkeys(name if target == moved_from else target for target in named))
        # One finding can cover both the moving proof and a declined replacement at its destination.
        # Show the current proof's finding under the shared name. The assessment retains both targets.
        if follows and name in unapplied:
            unapplied.remove(name)
        elif moved_from in unapplied:
            unapplied[:] = sorted((set(unapplied) - {moved_from}) | {name})
        item['earlier'] = ([target for target in item['earlier'] if target not in (name, moved_from)]
                           + ([] if follows or name in unapplied else [name]))


def withdrawal_ids(finding):
    """A request to reopen covers only the answers the reviewer saw."""
    withdrawn = set(finding.get('withdraws', []))
    for ids in finding.get('reopens', {}).values():
        withdrawn.update(ids)
    return withdrawn


def apply_findings(model, findings, source, followup=True, installed=()):
    """A finding is the only thing that changes a judgment already published.

    It can withdraw the confirmation of an element's proof, and it can establish or restore it, with
    or without a judgment of whether the proof is accepted; and it can reopen a question whose
    resolution it found insufficient. A status alone changes nothing."""
    for number, finding in enumerate(findings):
        # Check at this event, after its own replacements. A submitted version can become stale while
        # the review waits. A proposal that never entered cannot change the incumbent's verdict.
        versions = finding.get('proof_versions', {})
        matched, unapplied = set(), set()
        for name, version in versions.items():
            if version == 'statement':
                matched.add(name)
            elif version == 'candidate':
                (matched if name in installed else unapplied).add(name)
            elif type(version) is not int:
                raise ValueError(f'{source}: no valid proof version for {name}')
            elif version == proof_version(model, name):
                matched.add(name)
        for cid in finding['concerns']:
            item = model['concerns'][cid]
            for key, name, statement in concern_targets(item):
                if name not in matched or statement != (versions[name] == 'statement'):
                    continue
                item['by_target'][key] = finding['status']
                # After another transfer the reviewed name can differ from
                # both the original target and its current location.
                version = proof_version(model, name) if versions[name] == 'candidate' else versions[name]
                item['answers'][key] = {'review': source, 'reason': finding['reason'], 'status': finding['status'],
                                        'element': name, 'version': version}
            concern_status(item)
        withdrawn = withdrawal_ids(finding)
        removed = {}
        if withdrawn:
            for qid, question in model['questions'].items():
                if canonical_question(model, qid) == qid and withdrawn.intersection(question['resolutions']):
                    removed[qid] = sorted(withdrawn.intersection(question['resolutions']))
                    question['resolutions'] = [r for r in question['resolutions'] if r not in withdrawn]
        model['findings'].append({'source': source, 'reason': finding['reason'], 'status': finding['status'],
                                  'elements': sorted(versions), 'earlier': sorted(set(versions) - matched - unapplied),
                                  'statements': [n for n, v in versions.items() if v == 'statement'],
                                  'unapplied': sorted(unapplied), 'questions': list(removed), 'withdraws': removed})

        def unjudged(name):
            # An element the instance began with has no verdict. A complete Lean proof among these stood
            # as accepted, and a finding that restores its confirmation restores that.
            began = model['elements'].get(name, {}).get('lean_proof') == 'complete'
            return {'element': name, 'accepted': began, 'change': None}

        withdrawals = [name for name in finding.get('invalidates', []) if name in matched]
        for name in withdrawals:
            verdict = model['verdicts'].setdefault(name, unjudged(name))
            if verdict.get('correct') == 'confirmed':
                # Kept for a restoration: the reason a confirmed proof stood with says why it is held back
                # and where work on it begins.
                verdict['confirmed_reason'] = verdict.get('reason')
            verdict.update(correct='not_confirmed', later_review=source, reason=finding['reason'])
        for name in finding.get('validates', []):
            if name not in matched:
                continue
            verdict = model['verdicts'].setdefault(name, unjudged(name))
            if verdict.get('correct') != 'confirmed':
                # A restored confirmation brings back the reason the proof was confirmed with. A proof that
                # was not confirmed before takes the reason of the finding that confirms it.
                verdict['reason'] = verdict.pop('confirmed_reason', None) or finding['reason']
            if 'accepted' in finding:
                # The review that establishes the confirmation has made the second judgment as well, as the
                # review of a candidate does. Its reason is then the reason of the verdict, which for a proof
                # it holds back says where work on the proof begins. Without the key the acceptance stays as
                # it was.
                verdict.update(accepted=finding['accepted'], reason=finding['reason'])
            verdict.update(correct='confirmed', later_review=source)

        if followup and withdrawals and not finding['concerns']:
            base = local = f'withdrawal-{number}'
            suffix = 0
            while f'{source}/{local}' in model['concerns']:
                suffix += 1
                local = f'{base}-{suffix}'
            add_concerns(model, [{'id': local, 'proof_versions': {n: proof_version(model, n) for n in withdrawals},
                                  'reason': finding['reason'],
                                  'evidence': 'The source review explicitly withdrew these confirmations.'}], source)


def modules_brought(model, applied, sequence):
    """Note for each module the sequence of the publication that added its first element.

    The publications are applied in their order, so the earliest stands. A module none of whose elements
    a publication added is one the instance began with, and replay gives it 0. The module of an element is
    the one it stands in now: a module that a rearrangement made out of elements the canon already had
    takes the sequence at which the first of them was added, which is earlier than the rearrangement."""
    for name in applied['added']:
        if name in model['elements']:
            model['module_since'].setdefault(model['elements'][name]['module'], sequence)


def change_event(model, event, files):
    """A reviewed change: its elements enter with the verdicts review wrote for them."""
    applied, assessment, change = files['applied.json'], files['assessment.json'], files['change.json']
    cid = event['id']
    modules_brought(model, applied, event['sequence'])
    installed = record_versions(model, 'change', applied, event['sequence'])
    # What the peer and the review reported of the index: a description that did not lead a session to an
    # element. The peer's reports are the file descriptions/reports.json of its candidate, which the runner
    # put into the folder of the change as index_reports.json (Runner.publish), and the review's stand in its
    # assessment. Each is kept with the sequence of the change: it is listed until the description it names
    # is written or confirmed against a revision of the canon that held this change, which is that sequence
    # or a later one (canon_index.open_reports). That a later publication carries the description does not
    # take the report off: the description can have been written before the report existed.
    for by, reports in (('peer', files['index_reports.json'] if 'index_reports.json' in files else []),
                        ('review', assessment.get('index_reports', []))):
        for report in reports:
            model['index_reports'].append({'change': cid, 'by': by, 'sequence': event['sequence'],
                                           'description': report['description'], 'element': report['element'],
                                           'purpose': report['purpose']})
    judged = {v['element']: v for v in assessment['elements']}
    # The concerns raised so far were raised about the proofs these declarations had until now.
    for name in applied['replaced']:
        proof_changed(model, name)
    for name in applied['added'] + applied['replaced']:
        verdict = judged.get(name)
        if verdict is not None:
            model['verdicts'][name] = {**deepcopy(verdict), 'change': cid, 'sequence': event['sequence']}
        else:
            # A proof that a reviewed change brought and that its review did not judge carries no earlier
            # proof's verdict, and it is not confirmed either. Only the elements an instance began with
            # stand without a verdict (standing_of); if this one did, a complete Lean proof would count
            # as accepted although no review compared its statement with what was meant.
            model['verdicts'][name] = {'element': name, 'correct': 'undetermined', 'accepted': False, 'change': cid,
                                       'sequence': event['sequence'],
                                       'reason': 'The reviewer gave no verdict on this proof when it entered the canon.'}
    # A change that was published in part names under `withheld` what it held back for reconciliation, with the
    # pipeline that reconciles it (Runner.separate_candidate); its title and description are those of the whole
    # candidate.
    model['changes'][cid] = {'id': cid, 'sequence': event['sequence'], 'title': change['title'],
                             'review_session': event['session'],
                             'description': change['description'], 'contribution': assessment['contribution'],
                             'role': event['producer_role'], 'added': applied['added'], 'replaced': applied['replaced'],
                             'records': applied['records'], 'question': event.get('question'),
                             'withheld': applied.get('withheld')}
    verdicts = {x['proposal']: x for x in assessment.get('questions', [])}
    for proposal in change.get('questions', []):
        verdict = verdicts.get(proposal['id'])
        if verdict is None:
            continue
        if verdict['verdict'] == 'admitted':
            model['questions'].setdefault(proposal['id'], {
                'id': proposal['id'], 'statement': proposal['statement'], 'grounds': proposal['grounds'],
                'source': cid, 'origin': 'change', 'resolutions': []})
        else:
            # A declined proposal stays visible with review's reason, so a later peer can tell a question
            # worth proposing again in sharper form from one the research does not want.
            model['question_proposals'].append({
                'change': cid, 'id': proposal['id'], 'statement': proposal['statement'],
                'grounds': proposal['grounds'], 'verdict': verdict['verdict'],
                'reason': verdict['reason'], 'duplicate_of': verdict.get('duplicate_of')})
    # Review's judgment of each resolution is kept with its reason, whether or not the resolution was accepted:
    # the reason of an accepted one names what remains to be done where the change does not carry it, and the
    # reason of the other says what the statement still asks (roles/review.md).
    judged = {x['proposal']: x for x in assessment.get('resolutions', [])}
    for resolution in change.get('resolutions', []):
        verdict = judged.get(resolution['id'])
        if verdict is None:
            continue
        model['resolution_verdicts'].append({'question': resolution['question'], 'change': cid,
                                             'id': cid + '/' + resolution['id'],
                                             'resolved': verdict['resolved'], 'reason': verdict['reason']})
        if verdict['resolved']:
            question = model['questions'].get(canonical_question(model, resolution['question']))
            if question:
                question['resolutions'].append(cid + '/' + resolution['id'])
    add_concerns(model, assessment.get('concerns', []), cid, installed)
    apply_findings(model, assessment.get('findings', []), cid, installed=installed)


def merge_question(model, merge):
    """Resolve both IDs after all preceding merges in this decision."""
    source = canonical_question(model, merge['from'])
    target = canonical_question(model, merge['into'])
    if source != target:
        model['question_aliases'][source] = target
    return source, target


def organization_event(model, event, files):
    """An organizer's change. A statement it adds was proved in Lean from the allowed axioms and enters accepted.
    A definition it adds has no proof, and its verdict says so."""
    data, applied = files['organization.json'], files['applied.json']
    oid = event['id']
    modules_brought(model, applied, event['sequence'])
    record_versions(model, 'organization', applied, event['sequence'])
    for merge in data.get('merge_questions', []):
        source, target = merge_question(model, merge)
        if source != target:
            model['questions'][target]['resolutions'] += model['questions'][source]['resolutions']
            model['question_merges'].append({'from': source, 'into': target, 'organization': oid,
                                             'reason': merge['reason']})
    for name in applied['added']:
        # Lean's check of a proof stands where review's judgment of it would. A definition has no proof, so it
        # takes the verdict that a definition has after a review (check.py), with the reason that no review
        # judged it. A name that is no element any more is a statement: only another proof is ever retired.
        proved = name not in model['elements'] or is_statement(model['elements'][name])
        model['verdicts'][name] = {
            'element': name, 'correct': 'confirmed' if proved else 'not_applicable', 'accepted': proved,
            'change': oid, 'sequence': event['sequence'],
            'reason': ('The organizer supplied a Lean proof using only the allowed axioms.' if proved else
                       'The organizer added this definition without an official review.')}
    for item in applied.get('retired', []):
        # The proof that stood under the alternative's name now stands under the statement's own.
        verdict = model['verdicts'].pop(item['alternative'], None)
        if verdict is not None:
            model['verdicts'][item['into']] = {**verdict, 'element': item['into']}
        else:
            model['verdicts'].pop(item['into'], None)
        # The concerns and the findings about that proof go with it; those about the proof the statement's own
        # declaration had are about an earlier proof.
        proof_changed(model, item['into'], item['alternative'])
        prior = model['retired'].pop(item['alternative'], [])
        model['retired'].setdefault(item['into'], []).extend([*prior, item['alternative']])
    # `batch` are the changes this organizer answers for, those that made it due, as the runner wrote them at the
    # publication (Runner.make_pack, Runner.publish). A publication of descriptions by the operator answers for
    # none and has no text.
    for cid in data['batch']:
        model['organized'][cid] = event['sequence']
    if data.get('description'):
        model['passes'].append({'id': oid, 'sequence': event['sequence'], 'title': data['title'],
                                'description': data['description'], 'batch': data['batch']})


def assessment_event(model, event, files):
    """A comprehensive review: its concerns and findings, and what it reported of the index."""
    assessment = files['assessment.json']
    add_concerns(model, assessment.get('concerns', []), event['id'])
    apply_findings(model, assessment['findings'], event['id'], followup=False)
    # What the review reported of the index, kept as the reports of a change are (change_event) and listed
    # until the description is written or confirmed against a revision that held this review
    # (canon_index.open_reports). The check of the review's output reads the form of the entries
    # (check.comprehensive_check).
    for report in assessment.get('index_reports', []):
        model['index_reports'].append({'review': event['id'], 'by': 'review', 'sequence': event['sequence'],
                                       'description': report['description'], 'element': report['element'],
                                       'purpose': report['purpose']})


def questions_event(model, event, files):
    """Questions placed on the frontier by the operator, outside the peer and review path."""
    data = files['questions.json']
    for item in data['questions']:
        model['questions'].setdefault(item['id'], {
            'id': item['id'], 'statement': item['statement'], 'grounds': item['grounds'],
            'source': event['id'], 'origin': data['source'], 'resolutions': []})


def in_canon(model, event, files):
    """Whether the index the model was made from holds the library as this published event left it.

    The runner writes the event of a publication before it puts the publication's index in place, and that
    index carries the event's sequence as its revision (Runner.publish, canon.update_index). A reader that
    comes between the two has the event of a change to the library and the index from before it."""
    if event['kind'] not in ('change', 'organization') or model['revision'] >= event['sequence']:
        return True
    applied = files['applied.json']
    return not (applied['added'] or applied['replaced'] or applied.get('retired'))


# What a replay reads in the folder of a published event, by the kind of the event (change_event,
# assessment_event, organization_event, questions_event, in_canon). Every folder of a kind holds the files
# of EVENT_FILES. The folder of a change holds index_reports.json as well where the peer's candidate carried
# reports of the index, and has no file of that name otherwise (Runner.publish).
EVENT_FILES = {'change': ('applied.json', 'assessment.json', 'change.json'), 'review': ('assessment.json',),
               'organization': ('organization.json', 'applied.json'), 'questions': ('questions.json',)}
OPTIONAL_EVENT_FILES = {'change': ('index_reports.json',)}
# The file in which the runner keeps, for each published event, a copy of what read_event gives (carried_events).
CARRIED_EVENTS = 'runner/events.jsonl'


def event_names(instance):
    """The names of the event files of an instance, which say what has been published."""
    return sorted(path.name for path in (Path(instance) / 'knowledge/events').glob('*.json'))


def read_event(instance, name):
    """A published event as a replay takes it, read from the event file `name` and from the event's folder.

    `event` is the content of the event file. `files` maps each file that a replay reads of such a folder to
    its content, where the folder holds the file, and `absent` names the optional files that the folder does
    not hold. A name that stands in neither was not looked for."""
    instance = Path(instance)
    event = read_json(instance / 'knowledge/events' / name)
    folder = instance / 'knowledge' / event['folder']
    files = {file: read_json(folder / file) for file in EVENT_FILES[event['kind']]}
    absent = []
    for file in OPTIONAL_EVENT_FILES.get(event['kind'], ()):
        if (folder / file).is_file():
            files[file] = read_json(folder / file)
        else:
            absent.append(file)
    return {'name': name, 'event': event, 'files': files, 'absent': absent}


def carried_entries(instance):
    """The lines of runner/events.jsonl that hold a published event whole, each as read_event gave it.

    A line is whole when it parses, names its event file and, for an event of its kind, carries every file
    that a replay reads of the folder and carries or names as absent every optional one. Every other line is
    passed over: what an append that was cut left behind, an empty line, and a line that lacks a file which
    a replay reads of such a folder. A file that is not there or cannot be read has no lines."""
    try:
        for entry in appended_objects(Path(instance) / CARRIED_EVENTS):
            try:
                kind, files = entry['event']['kind'], entry['files']
                whole = (isinstance(entry['name'], str) and all(file in files for file in EVENT_FILES[kind])
                         and all(file in files or file in entry['absent']
                                 for file in OPTIONAL_EVENT_FILES.get(kind, ())))
            except (KeyError, TypeError):
                continue
            if whole:
                yield entry
    except OSError:
        return


def carried_events(instance):
    """The published events that runner/events.jsonl holds whole, by the names of their event files.

    A replay reads the event file of every publication and several files of its folder. In a long research
    that is more than a thousand small files, and opening them takes longer than reading the megabytes they
    hold. The runner therefore keeps a copy of them in one file: one line for each published event, which
    holds what read_event gave, the content of those files as it stands in them and nothing made from it.
    The runner appends the line of a publication once it has written the event file, and at its start it
    adds the events the file lacks (carry_events, Runner.publish, Runner.run). No command of a session writes
    the file.

    The file is a copy, and the research is what stands under knowledge/. A replay takes the list of the
    events from the names of the event files alone. It takes an event from here only where its line is whole
    (carried_entries), and reads every other event from its file and its folder (replay). The folder of an
    event and its event file are written once, and nothing changes them afterwards (Runner.publish), so a
    whole line holds what a reading of the folder gives. A replay therefore returns the same model with this
    file as without it: where the file is missing or short, where it ends in a line that was cut, where it
    holds an event twice, and where it holds a line for an event that knowledge/events does not list. A
    copy of an instance without its runner/ folder is read from the folders."""
    return {entry['name']: entry for entry in carried_entries(instance)}


def carry_events(instance, names=None):
    """Append to runner/events.jsonl the events of the event files `names`; without `names`, every published
    event that the file does not hold whole.

    Only the runner calls this, and one runner at a time works on an instance (Runner.run). A line is
    written in ASCII, so the only line end in it is its own. It is written through append_lines, so a line
    that an earlier append left cut stands by itself and takes no later line with it."""
    instance = Path(instance)
    if names is None:
        held = {entry['name'] for entry in carried_entries(instance)}
        names = [name for name in event_names(instance) if name not in held]
    lines = [json.dumps(read_event(instance, name)) + '\n' for name in names]
    if lines:
        append_lines(instance / CARRIED_EVENTS, ''.join(lines).encode('ascii'))


def replay_stamp(instance):
    """A value that differs whenever something that a replay of the instance reads has changed.

    A replay reads instance.json, settings.json, the canon's index and the summary of the records (new_model),
    and the event file and the folder of every publication (replay). The temporary summary for an incoming
    revision first becomes visible through the new index. Removing it leaves the same summary in records.json.
    Each of the four files is replaced as a whole, so its stamp distinguishes its versions (file_stamp). None
    stands for a file that is not there. The folder of a publication is put in place whole before its event
    file is written, and nothing changes or removes either afterwards (Runner.publish). So the names of the
    event files stand for everything a replay reads under knowledge/, and no file of a folder is looked at.
    The value costs four file-system lookups and one listing of knowledge/events, which holds one file for
    each publication. runner/events.jsonl is no part of it, because a replay returns the same model with that
    file as without it (carried_events).

    A caller that takes this value before it begins a replay, and finds it equal afterwards, holds the model
    that a replay begun at that later moment would return: nothing the replay read changed while it ran
    (coordination.Research)."""
    instance = Path(instance)

    def stamp(path):
        try:
            return file_stamp(path)
        except FileNotFoundError:
            return None

    return ([stamp(instance / name) for name in ('instance.json', 'settings.json', 'canon/index.json',
                                                 'canon/records.json')], event_names(instance))


def replay(instance, index=None, axioms=None):
    """The research state of an instance. `index` is the canon's index when the caller has read it already
    (Canon.load_index): the file grows with the library, so a command that needs both reads it once. `axioms`
    are the allowed axioms of a caller that holds settings of its own, the runner; without them they are read
    from settings.json."""
    instance = Path(instance)
    model = new_model(instance, index, axioms)
    # The list of the events is the names of the event files. Each event is taken from the runner's copy
    # where that holds it whole, and from its own file and folder otherwise (carried_events).
    carried = carried_events(instance)
    events = sorted((carried.get(name) or read_event(instance, name) for name in event_names(instance)),
                    key=lambda item: item['event']['sequence'])
    # A reader may have loaded the index before several publications finished.
    # Apply only the prefix preceding the first library change absent from that index.
    for item in events:
        event = item['event']
        if not in_canon(model, event, item['files']):
            break
        {'change': change_event, 'review': assessment_event, 'organization': organization_event,
         'questions': questions_event}[event['kind']](model, event, item['files'])
        model['sequence'] = event['sequence']
    model['module_since'] = {module: model['module_since'].get(module, 0) for module in model['modules']}
    # Retired declarations have no row in records.json. Their earlier approaches are still on disk.
    canon = Canon(instance)
    model['retired_approaches'] = {name: len(read_approaches(canon, name))
                                   for names in model['retired'].values() for name in names
                                   if name not in model['elements']}
    settle(model)
    # The runner asks for these on every pass (Runner.populate), and they change only with the research.
    model['formalizable'] = formalizable(model)
    return model


# ----------------------------------------------------------------------------- standing

def is_statement(element):
    return element['kind'] == 'theorem'


def has_proof(element):
    """A statement has a proof when its Lean proof is complete or its record carries a written one."""
    return element['lean_proof'] == 'complete' or element['written_proof']


def standing_of(element):
    if not is_statement(element):
        return None
    if not has_proof(element):
        return 'no_proof'
    verdict = element['verdict']
    if verdict is None:
        # No review has judged this proof: the instance began with it. Lean has checked a proof that
        # is complete, and that check stands where review's judgment would; a written proof waits for one.
        return 'accepted' if element['lean_proof'] == 'complete' else 'not_confirmed'
    if verdict.get('correct') != 'confirmed':
        return 'not_confirmed'
    return 'accepted' if verdict.get('accepted') else 'held'


def statement_of(model, name):
    """The statement a declaration proves: itself, or the one its record names and Lean confirmed."""
    seen = set()
    while name in model['elements'] and name not in seen:
        seen.add(name)
        target = model['elements'][name]['proves']
        if not target or target not in model['elements'] or not model['pairs'].get(f'same|{name}|{target}'):
            break
        name = target
    return name


def proof_premises(entry, entries, cache=None):
    """The first theorem on each path through definition bodies. Keep direct uses intact for navigation."""
    found = set()
    for name in entry['uses']:
        if name not in entries:
            continue
        if is_statement(entries[name]):
            found.add(name)
            continue
        if cache is not None and name in cache:
            found.update(cache[name])
            continue
        reached, seen, pending = set(), {name}, list(entries[name]['uses'])
        while pending:
            used = pending.pop()
            if used in seen or used not in entries:
                continue
            seen.add(used)
            if is_statement(entries[used]):
                reached.add(used)
            else:
                pending.extend(entries[used]['uses'])
        if cache is not None:
            cache[name] = reached
        found.update(reached)
    return sorted(found)


def settle(model, *, settlement_only=False):
    """Attach verdicts, compute every element's standing and which statements are settled.

    An element is settled when its proof is accepted and every statement of the canon that proof
    names is settled. A statement with several proofs is settled as soon as one of them is.
    A statement and its negation that both carry settled proofs are contested, and nothing rests on
    either until a review locates the failure. Definitions and library declarations have no standing
    of their own. Follow proof references through definitions to their theorem premises.
    Beside settlement it computes what the views call proved, where
    review found a proof correct without accepting it as well (`sound`, `proved`, `disproved`).

    With settlement_only, stop after computing settlement and formal settlement.
    This path assigns element fields and fills only newly allocated lists. Extend
    check.trial_model if it ever writes to other data. Full replay also updates
    model and question fields and appends to each element's concerns and findings."""
    elements = model['elements']
    allowed = set(model['allowed_axioms'])
    proofs, definitions = {}, {}
    for name, element in elements.items():
        if is_statement(element):
            element['premises'] = proof_premises(element, elements, definitions)
        element['verdict'] = model['verdicts'].get(name)
        element['standing'] = standing_of(element)
        # Formal: a statement whose proof, by Lean's own account of its axioms, depends on allowed axioms only
        # (beyond_allowed, which says how `sorryAx` and the list of settings.json are taken).
        element['formal'] = is_statement(element) and not beyond_allowed(element, allowed)
        element['statement_of'] = statement_of(model, name) if is_statement(element) else None
        element['used_by'], element['mentioned_by'] = [], []
        element['settled'] = False
        if is_statement(element):
            proofs.setdefault(element['statement_of'], []).append(name)
    for name, element in elements.items():
        for used in element['uses']:
            if used in elements:
                elements[used]['used_by'].append(name)
        for used in element['statement_uses']:
            if used in elements:
                elements[used]['mentioned_by'].append(name)
    for name, element in elements.items():
        element['proofs'] = sorted(proofs.get(name, []), key=lambda p: (p != name, p)) if is_statement(element) else []
        target = element['refutes']
        element['refutes'] = target if target in elements and model['pairs'].get(f'negation|{name}|{target}') else None

    def named(element):
        return [elements[u]['statement_of'] for u in element.get('premises', ())]

    def settled_without(excluded, standings=('accepted',)):
        # A proof waits for each distinct statement it names, regardless of which proof supplies it.
        waiting, missing, ready = {}, {}, []
        for name, element in elements.items():
            if element['standing'] not in standings:
                continue
            premises = set(named(element))
            missing[name] = len(premises)
            if not premises:
                ready.append(name)
            for statement in premises:
                waiting.setdefault(statement, []).append(name)

        settled = set()
        while ready:
            proof = ready.pop()
            settled.add(proof)
            statement = elements[proof]['statement_of']
            if statement in excluded:
                continue
            # Keep every settled proof, but discharge a premise only on its first proof.
            for dependent in waiting.pop(statement, ()):
                missing[dependent] -= 1
                if not missing[dependent]:
                    ready.append(dependent)
        return settled

    # Correct proofs cannot reach opposite outcomes for one statement. While a statement and its
    # negation both carry settled proofs, no proof may rest on either of the two, so both are taken
    # out of what a proof can name and what is settled is computed again without them. Fewer proofs
    # are settled then, so no further pair appears and that second computation is the last.
    excluded, contested = set(), {}
    while True:
        settled = settled_without(excluded)
        refuted = {}
        for name, element in elements.items():
            # The declaration whose record says `refutes:` carries the negation as its statement. The
            # negation is settled when one of its proofs is, under this declaration or under another
            # declaration of the same statement.
            if element['refutes'] and any(p in settled for p in elements[element['statement_of']]['proofs']):
                refuted.setdefault(elements[element['refutes']]['statement_of'], []).append(name)
        found = {s for s in refuted if any(p in settled for p in elements[s]['proofs'])}
        sides = found | {elements[r]['statement_of'] for s in found for r in refuted[s]}
        # Keep the proofs that triggered review. Excluding a disputed premise can
        # remove one side of the conflict from the next settlement calculation.
        for s in found - contested.keys():
            positive = [p for p in elements[s]['proofs'] if p in settled]
            negative = sorted({p for r in refuted[s] for p in elements[elements[r]['statement_of']]['proofs']
                               if p in settled})
            contested[s] = (positive, negative)
        if sides <= excluded:
            break
        excluded |= sides
    for name, element in elements.items():
        element['settled'] = name in settled
        element['contested'] = name in excluded
        element['statement_settled'] = name not in excluded and any(p in settled for p in element['proofs'])
        element['statement_formal'] = name not in excluded and any(
            p in settled and elements[p]['formal'] for p in element['proofs'])
        # A settled negation blocks proofs that use this statement as a premise.
        element['refuted_by'] = sorted(r for r in refuted.get(name, [])
                                       if elements[r]['statement_of'] not in excluded) if name not in excluded else []
    if settlement_only:
        if model['root'] not in elements:
            raise ValueError('the root declaration is missing from the canon: ' + model['root'])
        return
    # What the views call proved (status_parts). A proof is sound when review found it correct, whether or not it
    # accepted it, and every statement it names has a sound proof. A statement is proved when one of its proofs is
    # sound, and disproved when a statement that Lean confirmed as its negation is proved. A proof held back for a
    # simpler or more explanatory argument proves its statement all the same; being settled asks for acceptance as
    # well, and settlement alone decides the work that remains, the formalizers and the end of the research.
    sound = settled_without(excluded, ('accepted', 'held'))
    negations = {}
    for name, element in elements.items():
        if element['refutes']:
            negations.setdefault(elements[element['refutes']]['statement_of'], set()).add(element['statement_of'])
    for name, element in elements.items():
        element['sound'] = name in sound
        element['proved'] = name not in excluded and any(p in sound for p in element['proofs'])
    for name, element in elements.items():
        element['disproved'] = name not in excluded and any(elements[n]['proved'] for n in negations.get(name, ()))
    for name, element in elements.items():
        element['names_refuted'] = sorted({s for s in named(element) if elements[s]['refuted_by']})
        # The statements its proof names that are not proved, and not refuted either: what the proof derives its
        # statement from where the statement is open (status_parts).
        element['open_premises'] = sorted({s for s in named(element)
                                           if not elements[s]['proved'] and not elements[s]['refuted_by']})
    model['contested'] = sorted(contested)
    model['conflict_proofs'] = contested
    for cid, concern in model['concerns'].items():
        for name in concern['targets']:
            if name in elements:
                elements[name]['concerns'].append(cid)
    for number, finding in enumerate(model['findings']):
        for name in finding['elements']:
            if name in elements:
                elements[name]['findings'].append(number)
    if model['root'] not in elements:
        raise ValueError('the root declaration is missing from the canon: ' + model['root'])
    # A later link or retirement changes where readers look for earlier attempts.
    inherited = {}
    for name, item in elements.items():
        if item['approaches'] and item['statement_of'] not in (None, name):
            inherited.setdefault(item['statement_of'], {})[name] = len(item['approaches'])
    for name, count in model.get('retired_approaches', {}).items():
        if count:
            inherited.setdefault(statement_now(model, name), {})[name] = count
    model['inherited_approaches'] = inherited
    settle_root(model)
    settle_questions(model)


def statement_now(model, name):
    """The own declaration of the statement that the declaration `name` carries or, where an organizer has retired
    that declaration into another (organization_event), that the other carries."""
    moved = {alternative: into for into, alternatives in model['retired'].items() for alternative in alternatives}
    while name not in model['elements'] and name in moved:
        name = moved[name]
    return model['elements'][name]['statement_of']


def settle_root(model):
    """Compute the root's state, the frontier and the remaining work."""
    elements = model['elements']
    model['root'] = name = statement_now(model, model['root'])
    root, refuters = elements[name], elements[name]['refuted_by']
    if root['contested']:
        state = 'contested'
    elif root['statement_formal']:
        state = 'formal_proved'
    elif any(elements[elements[r]['statement_of']]['statement_formal'] for r in refuters):
        state = 'formal_refuted'
    elif root['statement_settled']:
        state = 'informal_proved'
    elif refuters:
        state = 'informal_refuted'
    else:
        state = 'unresolved'
    model['root_state'] = state
    model['frontier'] = frontier(model)
    # Show unfinished counterarguments separately. Only the positive frontier governs the attempt gate.
    proposals = {e['statement_of'] for e in elements.values()
                 if e['refutes'] and elements[e['refutes']]['statement_of'] == name}
    model['refutation_frontier'] = frontier(model, sorted(
        n for n in proposals if not elements[n]['statement_settled'] and not elements[n]['contested']
        and any(has_proof(elements[p]) for p in elements[n]['proofs'])))
    # Group blocked proofs by conclusion. A proof can also have its own defect or hold.
    remaining, blocked = set(), {}
    for row in model['frontier']:
        if row['kind'] == 'repeat' or row['refuted_by'] or row['settled']:
            continue
        proof = row['name']
        if row['standing'] in REMAINING:
            remaining.add(proof)
        if row['names_refuted']:
            conclusion = elements[proof]['statement_of']
            blocked.setdefault(conclusion, []).append(proof)
            remaining.add(conclusion)
    model['blocked_proofs'] = blocked
    model['remaining'] = sorted(remaining)


def proposed_proof_count(model, statement):
    """The statement's own declaration is in proofs even when it has no proof."""
    elements = model['elements']
    return sum(elements[p]['standing'] != 'no_proof' for p in elements[statement]['proofs'])


def refuting_proofs(model, statement, formal=False):
    """The settled proofs through which a statement is refuted, by name.

    They are the settled proofs of the negation that a declaration with `refutes:` carries, whichever
    declaration of that negation holds each proof. With formal, only the formal ones."""
    elements = model['elements']
    found = set()
    for refuter in elements[statement]['refuted_by']:
        for proof in elements[elements[refuter]['statement_of']]['proofs']:
            if elements[proof]['settled'] and (elements[proof]['formal'] or not formal):
                found.add(proof)
    return sorted(found)


def root_settlement(model):
    """The root's formal settlement as the root question's answer, or None while the root lacks one."""
    if model['root_state'] not in ('formal_proved', 'formal_refuted'):
        return None
    elements = model['elements']
    if model['root_state'] == 'formal_proved':
        proofs = [p for p in elements[model['root']]['proofs'] if elements[p]['settled'] and elements[p]['formal']]
    else:
        proofs = refuting_proofs(model, elements[model['root']]['statement_of'], formal=True)
    return {'state': model['root_state'], 'proofs': sorted(proofs)}


def settle_questions(model):
    """A question is resolved while review's acceptance of a resolving account stands.

    The root question is never resolved by an explanation. It asks the root problem itself, so it is
    resolved while the root is formally proved or refuted, and that is derived on every replay."""
    settlement = root_settlement(model)
    elements = model['elements']
    reached = set(rests_on(model, model['root']))
    for name, element in elements.items():
        if element['refutes'] and elements[element['refutes']]['statement_of'] == elements[model['root']]['statement_of']:
            reached |= rests_on(model, name)
    # The proofs the root's settlement could rest on whose confirmation a review has withdrawn.
    withdrawn = {proof for statement in reached for proof in elements[statement]['proofs']
                 if (elements[proof]['verdict'] or {}).get('later_review')
                 and elements[proof]['verdict'].get('correct') != 'confirmed'}
    # Index each finding once, even when it reopens a question under several aliases.
    annotations = {}
    for number, finding in enumerate(model['findings']):
        targets = {canonical_question(model, q) for q in finding['questions']
                   if q in model['questions'] or q in model['question_aliases']}
        # Only withdrawals affecting a current proof on a route to the root annotate q0.
        if (withdrawn and finding['status'] != 'cleared'
                and withdrawn & (set(finding['elements']) - set(finding['earlier']) - set(finding['unapplied']))):
            targets.add(ROOT_QUESTION)
        for target in targets:
            annotations.setdefault(target, []).append(number)
    for qid, question in model['questions'].items():
        representative = canonical_question(model, qid)
        question['canonical'] = representative
        root = representative == ROOT_QUESTION
        question['root_settlement'] = deepcopy(settlement) if root else None
        question['state'] = 'resolved' if (settlement if root else question['resolutions']) else 'open'
        question['annotations'] = list(annotations.get(representative, ()))


def root_solved(model):
    return root_settlement(model) is not None


def rests_on(model, name):
    """Every statement of the canon reached from a statement through what its proofs name."""
    elements = model['elements']
    reached, pending = set(), [elements[name]['statement_of']]
    while pending:
        statement = pending.pop()
        if statement in reached:
            continue
        reached.add(statement)
        for proof in elements[statement]['proofs']:
            pending.extend(elements[u]['statement_of'] for u in elements[proof]['premises'])
    return reached


def library_counts(model):
    """Count a statement once, even when it has several declarations or still has no proof."""
    elements = model['elements']
    statements = [e for n, e in elements.items() if e['statement_of'] == n]
    definitions = sum(not is_statement(e) for e in elements.values())
    return {'elements': len(elements), 'definitions': definitions, 'statements': len(statements),
            'alternatives': len(elements) - definitions - len(statements),
            'settled': sum(e['statement_settled'] for e in statements),
            'formally_settled': sum(e['statement_formal'] for e in statements)}


def formalizable(model):
    """For each settled statement the root, or a refutation of it, rests on that has no formal proof yet, one proof to formalize.

    The proof is one through which the statement is settled, the statement's own declaration before
    any other, and it is ready once the statements it names have formal proofs. A proof whose own Lean
    text is complete is among these when it is still not formal: it names a declaration whose Lean
    proof is open although the statement has a formal proof under another declaration, or it uses an
    axiom the instance does not allow. The runner reads what the formal proof will need from what the
    proof names in Lean."""
    elements = model['elements']
    ready = []
    # The root is settled formally by a proof or by a refutation, so what a settled refutation of
    # the root rests on is formalized as well.
    reached = set(rests_on(model, model['root']))
    for refuter in elements[elements[model['root']]['statement_of']]['refuted_by']:
        reached |= rests_on(model, refuter)
    for statement in sorted(reached):
        if elements[statement]['statement_formal'] or elements[statement]['contested']:
            continue
        for proof in elements[statement]['proofs']:
            element = elements[proof]
            if (element['settled'] and not element['formal']
                    and all(elements[elements[u]['statement_of']]['statement_formal']
                            for u in element['premises'])):
                ready.append(proof)
                break
    return ready


def frontier(model, starts=None):
    """The view from the root downward: each statement that is not settled, with all of its proofs.

    A row is a statement, a proof of it, or a repeat of a statement already shown. A step whose one
    proof is accepted is passed through, so that the view stays at the level of the units of the
    proof; a step that is itself work that remains is shown, and so is one that has several proofs,
    is refuted, or has a proof that names a refuted statement. `depth` is the indentation.

    The row of a statement and the row of another proof hold under `premises` the statements shown beneath that
    proof that are neither proved nor refuted: through the steps passed through, the proof derives its statement
    from them (describe)."""
    elements = model['elements']
    rows, shown = [], set()

    def line(name, depth, kind):
        element = elements[name]
        verdict = element['verdict'] or {}
        return {'name': name, 'depth': depth, 'kind': kind, 'weight': element['weight'],
                'standing': element['standing'], 'short': element['short'] or element['description'],
                'reason': verdict.get('reason') if element['standing'] in ('not_confirmed', 'held') else None,
                'approaches': len(element['approaches']) + sum(model.get('inherited_approaches', {}).get(name, {}).values()),
                'settled': element['statement_settled'],
                'formal': element['statement_formal'],
                'contested': element['contested'], 'refuted_by': element['refuted_by'],
                'names_refuted': element['names_refuted'] if has_proof(element) else [],
                'status': status(element, own=kind != 'proof'), 'premises': []}

    def open_statement(statement, depth):
        if statement in shown:
            rows.append(line(statement, depth, 'repeat'))
            return
        shown.add(statement)
        proofs = elements[statement]['proofs']
        own = line(statement, depth, 'statement')
        rows.append(own)
        if elements[statement]['refuted_by'] or elements[statement]['statement_settled']:
            # Nothing beneath a settled statement remains to be done, and what lies beneath a refuted
            # one is no longer work toward the root. Only the root reaches this line when settled.
            return
        # Keep the statement's own proof on its line. Group blocked alternatives
        # after the other arguments for this same statement.
        for proof in sorted(proofs, key=lambda p: p != statement and bool(elements[p]['names_refuted'])):
            row = own
            if proof != statement:
                row = line(proof, depth + 1, 'proof')
                rows.append(row)
            if row['names_refuted']:
                # Show every refutation but do not visit the other premises here.
                # A later proof can still open them, even through a folded step.
                for failed in row['names_refuted']:
                    open_statement(failed, row['depth'] + 1)
            elif has_proof(elements[proof]):
                descend(proof, depth + (1 if proof == statement else 2), set(), row)

    def descend(proof, depth, met, row):
        # `met` holds the statements already reached beneath the proof at which this descent began, directly or
        # through steps that were passed through. They all stand at one depth, so a statement that several of
        # those steps name is passed through or shown once: a second line would say what the first says, and
        # following every chain of steps to it would take a time that grows with the number of chains. `row` is
        # the row of the proof at which this descent began.
        for used in elements[proof]['premises']:
            statement = elements[used]['statement_of']
            target = elements[statement]
            if target['statement_settled'] or statement in met:
                continue
            met.add(statement)
            # A step is passed through only while nothing is to be done on it. One whose proof names a refuted
            # statement needs another proof, and one that is refuted itself ends the descent like any refuted
            # statement, so both are opened and shown on a line of their own.
            passable = (target['weight'] == 'step' and target['standing'] == 'accepted'
                        and len(target['proofs']) == 1
                        and not target['refuted_by'] and not target['names_refuted'])
            if passable:
                descend(statement, depth, met, row)
            else:
                if not target['proved'] and not target['refuted_by']:
                    row['premises'].append(statement)
                open_statement(statement, depth)

    for start in [elements[model['root']]['statement_of']] if starts is None else starts:
        open_statement(start, 0)
    return rows


# ----------------------------------------------------------------------------- views

# The words in which the views say where a statement stands and what a proof does: the frontier, index.md, the
# canon commands, the lines of a search's answer and the cards of the dependency map. They are the words of
# mathematics, made from the standings and the settlement (standing_of, settle), which keep governing the work.
# A statement is proved when review found correct a proof of it and of everything that proof rests on, and its
# proof is formally verified when it is formal; a correct proof that review did not accept is a proof all the
# same, and what review asks of it stays beside it. depmap.py puts these words on the cards of the map, and
# depmap/draw.py explains each of them on the map's page (GLOSSARY), so a word changed here is explained there.
OPEN, PROVED, DISPROVED, NO_PROOF = 'open', 'proved', 'disproved', 'no proof'
PROVED_BY_OTHER = 'proved by another proof'
FORMAL, NOT_FORMAL = 'formally verified in Lean', 'not yet formally verified in Lean'
SOUGHT = 'a simpler or more explanatory proof is sought'
SOUGHT_PART = 'a simpler or more explanatory proof is sought for part of the argument'
SOUGHT_NEGATION = 'a simpler or more explanatory proof of its negation is sought'
FOLLOWS = 'follows from open statements'
USES_DISPROVED = 'the proof uses a disproved statement'
GAP = 'the proof has a gap or an error'
UNCONFIRMED = 'the proof is not yet confirmed'
CONTESTED = 'contested: both it and its negation have been proved'
WORDS = (PROVED, FORMAL, NOT_FORMAL, SOUGHT, SOUGHT_PART, PROVED_BY_OTHER, OPEN, NO_PROOF, FOLLOWS, USES_DISPROVED,
         GAP, UNCONFIRMED, DISPROVED, SOUGHT_NEGATION, CONTESTED)
# What status returns, in the order in which the dependency map lists the marks of its cards.
STATUSES = ('proved', 'improvable', 'follows', 'open', 'uses_disproved', 'gap', 'unconfirmed', 'disproved', 'contested')
# The frontier command explains its count with REMAINS. FRONTIER_HEAD introduces the same list in the pack.
REMAINS = ('The list covers work on the frontier for proofs of the root. It groups blocked proofs by '
           'conclusion and lists missing proofs, gaps, incomplete checks and holds by declaration.')
FRONTIER_HEAD = ('The first line for a statement gives its status across all proofs. '
                 'It can also describe the proof under the statement’s own name. '
                 'A line marked “other proof” or “blocked proof” starts a separate argument for the statement '
                 'one level above it. Read the premises under each proof together. '
                 'The frontier stops at settled statements and settled refutations. '
                 'Under a blocked proof you’ll see only the refuted premises. '
                 'Use `view <element> --full` for the whole argument and `list --remaining` for work on the frontier.')


def status(element, own=None):
    """Where a declaration stands, as one of STATUSES, or None for a definition.

    `own` asks for the statement and its own proof together, as the line of the statement's own declaration
    gives them, and it is the default for that declaration. Without it, as for another proof of a statement,
    the status is that of the declaration's proof alone. 'proved' is settled, and 'improvable' proved by
    proofs that review found correct without accepting each of them (settle)."""
    if not is_statement(element):
        return None
    if own is None:
        own = element['statement_of'] == element['name']
    if own:
        if element['contested'] or (element['proved'] and element['disproved']):
            return 'contested'
        if element['refuted_by'] or element['disproved']:
            return 'disproved'
        if element['statement_settled'] or element['proved']:
            return 'proved' if element['statement_settled'] else 'improvable'
    elif element['settled']:
        return 'proved'
    if element['standing'] == 'no_proof':
        return 'open'
    if element['names_refuted']:
        return 'uses_disproved'
    if element['standing'] == 'not_confirmed':
        return 'gap' if (element['verdict'] or {}).get('correct') == 'not_confirmed' else 'unconfirmed'
    return 'improvable' if element['sound'] else 'follows'


def listed(names):
    """Names in a sentence: `a`, `a and b`, `a, b and c`."""
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]


def status_parts(element, own=None, mark=None, premises=()):
    """Where a declaration stands, in the words of mathematics: a list of phrases, which a line joins with "; ".

    `own` is as for status. With `mark`, the string put on either side of a name ('' or '`'), the phrases name
    the statements concerned: those from which the proof derives its statement where that is open (`premises`,
    or the open premises of the element), the disproved ones it uses, and those that disprove it. Without it
    they name none, as on a line that lists the element among many others, and each phrase is one of WORDS."""
    key = status(element, own)
    if key is None:
        return []
    own = element['statement_of'] == element['name'] if own is None else own
    names = lambda items: listed([mark + name + mark for name in items])
    lean = FORMAL if (element['statement_formal'] if own else element['formal']) else NOT_FORMAL
    if key == 'contested':
        # The short label covers opposing confirmed arguments. Only opposing settlements block both sides.
        # In detailed views say which side, if any, still counts for settlement.
        if mark is None:
            return [CONTESTED]
        if element['contested']:
            return [CONTESTED, 'both sides excluded from settlement']
        if element['statement_settled']:
            return [CONTESTED, 'only the statement is settled', lean]
        if element['refuted_by']:
            return [CONTESTED, 'only the negation is settled']
        return [CONTESTED, 'neither side is settled']
    if key == 'disproved':
        if not element['refuted_by']:
            return [DISPROVED, SOUGHT_NEGATION]
        return [DISPROVED if mark is None else DISPROVED + ' by ' + names(element['refuted_by'])]
    if key == 'proved':
        return [PROVED, lean]
    if key == 'improvable':
        if own and not element['sound']:
            # Proved through another proof of the statement. That proof has a line of its own; the proof of this
            # declaration is said beside the statement where the line names names, which the frontier and the
            # view of an element do.
            if mark is None or element['standing'] == 'no_proof':
                return [PROVED_BY_OTHER, SOUGHT_PART]
            return [PROVED_BY_OTHER, SOUGHT_PART,
                    'its own proof: ' + ', '.join(status_parts(element, False, mark, premises))]
        return [PROVED, SOUGHT if element['standing'] == 'held' else SOUGHT_PART]
    if key == 'open':
        return [OPEN if own else NO_PROOF]
    parts = [OPEN] if own else []
    if key == 'uses_disproved':
        refuted = element['names_refuted']
        parts.append(USES_DISPROVED if mark is None else
                     f"the proof uses {names(refuted)}, which {'has' if len(refuted) == 1 else 'have'} been disproved")
    elif key in ('gap', 'unconfirmed'):
        parts.append(GAP if key == 'gap' else UNCONFIRMED)
    else:
        premises = list(premises) or element['open_premises']
        parts.append(FOLLOWS if mark is None or not premises else 'follows from ' + names(premises))
        if element['standing'] == 'held':
            parts.append(SOUGHT)
    return parts


def line_standing(element, *, declaration=None):
    """Format the standing for a listing, search hit or reference to a declaration.

    On the "rests on" line, the status describes the statement across all its proofs.
    The name beside it can be that of an alternative proof, supplied as `declaration`.
    """
    parts = status_parts(element)
    if declaration is None:
        declaration = element
    words = '; '.join(parts) or element['kind']
    if FORMAL in parts and not declaration['formal']:
        return words + ' under another name'
    return words


def root_words(model, mark='`'):
    """Where the root stands, in the words of its line of the frontier, with whether what disproves it is formally
    verified."""
    shown = model['frontier'][0]['premises'] if model.get('frontier') else ()
    parts = status_parts(model['elements'][model['root']], True, mark, shown)
    if model['root_state'] in ('formal_refuted', 'informal_refuted'):
        parts.append(FORMAL if model['root_state'] == 'formal_refuted' else NOT_FORMAL)
    return '; '.join(parts)


def blocked_proof_issue(element):
    """A blocked deduction can also need work of its own. Closed branches show only the outcome."""
    if not element['names_refuted'] or element['statement_settled'] or element['refuted_by']:
        return ''
    if element['standing'] == 'held':
        return SOUGHT
    if element['standing'] == 'not_confirmed':
        return GAP if (element['verdict'] or {}).get('correct') == 'not_confirmed' else UNCONFIRMED
    return ''


def describe(element, row):
    """The words of a line of the frontier after the short name: where it stands, review's reason where the proof
    of the line has one, and the approaches tried."""
    if row['kind'] == 'repeat':
        return 'shown above'
    text = '; '.join(status_parts(element, row['kind'] != 'proof', '`', row['premises']))
    if row['kind'] == 'statement' and element['statement_settled'] and not element['settled']:
        text += f" · settled by a different proof (view {element['name']})"
    issue = blocked_proof_issue(element)
    if issue:
        if row['status'] in ('disproved', 'contested'):
            text += ' · its own proof: ' + '; '.join(status_parts(element, False, '`'))
        text += ' · ' + issue
    if row['reason'] and (issue or row['status'] not in ('proved', 'disproved', 'contested', 'open')):
        # The whole reason, on one line. An attempt chooses its work from this view, and what a reason says of the
        # proof and of where work on it begins can stand anywhere in it.
        text += ': ' + ' '.join(row['reason'].split())
    if row['approaches']:
        text += f" · {row['approaches']} approach{'es' if row['approaches'] != 1 else ''} tried"
    return text


def frontier_lines(model, board=()):
    """The frontier as text. `board` is the rows of the board, one for each pipeline that is not done
    (coordination.board). A line gives the number of rows that name its element, which is the number of
    pipelines whose current work names it in its description or was given it."""
    holders = {}
    for row in board:
        for element in row['elements']:
            holders[element] = holders.get(element, 0) + 1
    lines = []
    proposals = model.get('refutation_frontier', [])
    for index, row in enumerate(model['frontier'] + proposals):
        if index == len(model['frontier']):
            lines += ['', '## Proposed refutations', '',
                      'These arguments haven’t settled the negation of the root. '
                      'This section adds no entries to list --remaining.', '']
        label = {'statement': '', 'proof': 'other proof: ', 'repeat': ''}[row['kind']]
        if row['kind'] == 'proof' and row['names_refuted']:
            label = 'blocked proof: '
        held = holders.get(row['name'])
        tail = f" · listed on the board in {held} pipeline{'s' if held != 1 else ''}" if held else ''
        step = ' (step)' if row['weight'] == 'step' and row['kind'] != 'repeat' else ''
        lines.append(f"{'  ' * row['depth']}- {label}`{row['name']}`{step} — {row['short']} — "
                     f"{describe(model['elements'][row['name']], row)}{tail}")
    return lines


def frontier_notes(model, investigation=None):
    """Contested statements and unresolved concerns, including those awaiting a fresh reading."""
    lines = []
    if model['contested']:
        lines += ['', 'Contested: accepted arguments support both sides. Until review resolves the conflict, '
                  'neither side can serve as a premise for settlement. Affected statements: '
                  + ', '.join('`' + s + '`' for s in model['contested']) + '.']
    pending = []
    for concern in model['concerns'].values():
        groups = {}
        for key, name, statement in concern_targets(concern):
            status = concern['by_target'][key]
            if status != 'cleared':
                if statement:
                    status += ', about the statement'
                elif status == 'pending' and key in concern['earlier']:
                    status = 'raised about an earlier proof, check the current proof'
                if name not in groups.setdefault(status, []):
                    groups[status].append(name)
        pending.extend((concern, names, status) for status, names in groups.items())
    if pending:
        lines += ['', '## Concerns', '']
        if any('confirmed' in item['by_target'].values() for item in model['concerns'].values()):
            lines += ['A confirmed concern means review found a defect. Check the current verdict on each proof.', '']
        for concern, targets, status in pending:
            tail = f"; comprehensive review {investigation(concern['id'])}" if investigation else ''
            lines.append(f"- {concern['id']} on {', '.join('`' + t + '`' for t in targets)}: "
                         f"{concern['reason']} ({status}){tail}")
    return lines


def question_aliases(model, qid):
    return [q for q in model['question_aliases'] if canonical_question(model, q) == qid]


def questions_in_state(model, state):
    """The questions in a state, each under the identity it has now."""
    return [qid for qid, question in model['questions'].items()
            if question['canonical'] == qid and question['state'] == state]


def resolved_by(question):
    """What resolved a question, as the views say it after "resolved by"."""
    settlement = question['root_settlement']
    if settlement:
        return ["formal settlement of the root or its negation: "
                + ', '.join('`' + p + '`' for p in settlement['proofs'])]
    return question['resolutions']


def question_outcome(model, question):
    """What resolved a question and what later reviews found about it, a line for each."""
    lines = ['- Resolved by ' + ground for ground in resolved_by(question)]
    for number in question['annotations']:
        finding = model['findings'][number]
        lines.append(f"- Later review ({finding['status']}): {finding['reason']} — {finding['source']}")
        for qid, ids in finding['withdraws'].items():
            if canonical_question(model, qid) == question['canonical']:
                lines.append('- Resolutions withdrawn by this review: ' + ', '.join(ids))
    return lines


def question_entry(model, qid):
    """One question with its statement: its state, where it came from, what resolved it and what was found later."""
    question = model['questions'][qid]
    lines = [f'## {qid}', '', question['statement'], '', f"State: {question['state']}"]
    if question['origin'] == 'change':
        lines.append(f"Source: change {question['source']}")
    elif question['origin'] == 'root':
        lines.append('Source: the root statement')
    else:
        lines.append(f"Source: {question['origin']} publication {question['source']}")
    lines += question_outcome(model, question)
    aliases = question_aliases(model, qid)
    if aliases:
        lines.append('Aliases: ' + ', '.join(aliases))
    lines.append('')
    return lines


def question_lines(model):
    """The questions as every session is given them, after the frontier.

    Every session reads this list at launch, so it holds what a session needs in order to know what the
    research asks: the statement of each open question. A resolved question takes one line. The grounds
    of a question, the statements of the resolved ones and the proposals review did not admit stay in the
    model, and the canon commands `question` and `questions` print them when a session's work calls for
    them. The list says so itself, so that a reader who has only the list knows where the rest is."""
    lines = ['', '# Questions', '',
             'An open question is listed with its statement. Use `question <id>` to see why researchers asked it '
             'and what they’ve learned so far. Resolved questions get one line each. '
             'Use `questions --resolved` to read their statements.', '']
    for qid in questions_in_state(model, 'open'):
        lines += question_entry(model, qid)
    resolved = questions_in_state(model, 'resolved')
    if resolved:
        lines += ['## Resolved questions', '']
        for qid in resolved:
            by = ', '.join(resolved_by(model['questions'][qid]))
            aliases = question_aliases(model, qid)
            lines.append(f'- {qid} — resolved by {by}' + (' · aliases: ' + ', '.join(aliases) if aliases else ''))
        lines.append('')
    proposals = model['question_proposals']
    if proposals:
        count = lambda verdict: sum(1 for item in proposals if item['verdict'] == verdict)
        lines += ['## Question proposals returned for revision or declined', '',
                  f"Reviewers returned {count('revise')} for revision and declined {count('declined')}. "
                  '`questions --proposals` shows each proposal and the reviewer’s reason.', '']
    return lines


def resolved_question_lines(model):
    """The resolved questions with their statements, for a session that compares a question with them."""
    resolved = questions_in_state(model, 'resolved')
    lines = ['# Resolved questions', '']
    for qid in resolved:
        lines += question_entry(model, qid)
    if not resolved:
        lines += ['No question is resolved.', '']
    return lines


def question_proposal_lines(model):
    """The proposals review did not admit, each with the reason review gave."""
    lines = ['# Question proposals returned for revision or declined', '']
    if not model['question_proposals']:
        return lines + ['No proposals have been returned for revision or declined.', '']
    lines += ['For a proposal marked revise, check what the reviewer asked the peer to clarify. '
              'For a declined proposal, check the reason and any existing question it duplicates.', '']
    for item in model['question_proposals']:
        duplicate = f" (duplicate of {item['duplicate_of']})" if item['duplicate_of'] else ''
        lines.append(f"- {item['verdict']}{duplicate}: {item['statement']} — review: {item['reason']} — change {item['change']}")
    lines.append('')
    return lines


def escape(text):
    return str(text).replace('<', '&lt;').replace('>', '&gt;')


def frontier_text(model, board, state):
    """The frontier with what follows it, as frontier.md holds it and as a session is given it at launch."""
    investigations = [j for j in state['jobs'].values() if j['role'] == 'review' and j['task']['kind'] == 'comprehensive']

    def investigation(cid):
        matches = [j for j in investigations if cid in j['task']['concerns']]
        return ', '.join(j['id'] + ' (' + j['status'] + ')' for j in matches) or 'pending assignment'

    lines = ['# Frontier', '', f"Revision: {model['sequence']} · Root: `{model['root']}` · State: {root_words(model)}", '',
             FRONTIER_HEAD, '']
    lines += frontier_lines(model, board)
    lines += frontier_notes(model, investigation)
    lines += question_lines(model)
    return '\n'.join(lines) + '\n'


def render(instance, model, board, research=True, state=None):
    """Write the derived views of an instance.

    frontier.md and board.md show the work under way, so they follow the board. index.md, folders.md and
    state.json hold the research alone: folders.md is the folder level of the index of the canon, made from
    the model and the summary of the descriptions (canon_index.folder_level). A caller whose model is the one
    these three were last written from passes `research=False`, and they are then left as they are, neither
    built nor read. `state` is the runner's state, from which the frontier takes the comprehensive reviews
    of each concern; a caller that holds it passes it, and it is read from runner/state.json otherwise."""
    instance = Path(instance)
    base = instance / 'knowledge'

    def write_view(path, content):
        # Board changes trigger rendering too. Leave unchanged research files alone. A session can hold a view
        # for a moment while it reads it, so the comparison waits for the file as the replacement does.
        try:
            if read_bytes(path) == content.encode('utf-8'):
                return
        except FileNotFoundError:
            pass
        write_text(path, content)

    state = state or read_json(instance / 'runner/state.json')
    elements = model['elements']
    write_view(base / 'frontier.md', frontier_text(model, board, state))
    if research:
        # The descriptions of the two levels above the element: the lines of the modules stand in this view
        # under their headings, and the folder level is a view of its own, the text the command `index` prints.
        described = canon_index.read_summary(instance)
        write_view(base / 'folders.md', canon_index.folder_level(model, described) + '\n')
        index = ['# Index of the canon', '', f"Revision: {model['sequence']}", '',
                 'Each module lists its declarations with their descriptions and current standing. '
                 'To browse by subject, start at `knowledge/folders.md`. '
                 'For a theorem, the original name gives the standing across all proofs. '
                 'An alternative proof has its own standing. Use `view <element>` to see which proof '
                 'supports the statement.', '']
        by_module = {}
        for name, element in elements.items():
            by_module.setdefault(element['module'], []).append(element)
        for module in sorted(by_module):
            index += [f'## {module}', '']
            if module in described['modules']:
                index += [escape(canon_index.one_line(described['modules'][module]['text'])), '']
            for element in sorted(by_module[module], key=lambda e: e['name']):
                standing = line_standing(element)
                if element['statement_of'] not in (None, element['name']):
                    standing += f" · another proof of `{element['statement_of']}`"
                index.append(f"- `{element['name']}` · {element['weight']} · {standing} — {escape(element['description'])}")
            index.append('')
        write_view(base / 'index.md', '\n'.join(index) + '\n')
    board_lines = ['# Research work under way', '', f"Research revision: {model['sequence']}", '',
                   'Each entry shows an unfinished pipeline as last recorded. Its session may no longer be running. '
                   'Use the descriptions to check for overlap. They don’t reserve any statements. An exploration '
                   'keeps its question until the runner publishes its contribution to that question or review '
                   'excludes the candidate carrying it. If a conflict delays that publication, look for the '
                   'question on the submission sent for reconciliation.', '']

    def text(label, value):
        # The lines of a description after the first stay inside the entry: indented, as a list item continues.
        first, *rest = value.split('\n')
        return ['  ' + label + first] + [('  ' + line) if line.strip() else '' for line in rest]

    for row in board:
        producer = row['session'] or '(not launched)'
        if row['role'] == 'explore' or row['question']:
            held = row['question'] or ('(choosing)' if row['stage'] in ('producing', 'queued') else '(none)')
            board_lines += [f"- {row['pipeline']} · producer: {producer} · {row['role']} · {row['stage']} · question: {held}"]
        else:
            holds = ', '.join(row['elements']) or ('(not described yet)' if row['role'] == 'attempt'
                                                    and row['stage'] in ('producing', 'queued') else '(none)')
            board_lines += [f"- {row['pipeline']} · producer: {producer} · {row['role']} · {row['stage']} · elements: {holds}"]
        if row['work']:
            board_lines.append(f"  Description source: session folder {row['work']['session']}")
            board_lines += text('Objective: ', row['work']['objective'])
            board_lines += text('Investigation: ', row['work']['investigation'])
    write_view(base / 'board.md', '\n'.join(board_lines) + '\n')
    if not research:
        return
    # state.json is the model itself, and in a long research it is tens of megabytes. It is written again only
    # where the file does not hold this model, and that is asked of the bytes of the file (holds_json): read
    # back as a model, the file would be built whole a second time at every publication, where it always differs.
    if not holds_json(base / 'state.json', model):
        write_json(base / 'state.json', model)


def record_summary(instance, index, earlier=None, written=()):
    """What the records declare about their elements, gathered by machine at each publication that applies a candidate.

    Replay reads this one file instead of every record. It holds nothing a record does not.

    A publication gives the summary in place as `earlier` and, as `written`, the elements whose records it
    put in place (Runner.publish). It writes those records and no others (canon.apply_written), so the entry
    of every other record in `earlier` is taken, and the records, one for every element of the canon, are
    not all read again at each publication. Without `earlier` every record is
    read: when an instance is created, for the view that a package is made from, and in an instance that has
    no summary yet (runner.initialize, package.make_view, Runner.publish). The approaches of each element are
    listed from the folders at every call, because a publication also writes approach entries on statements
    whose records it leaves as they are (canon.apply_written, Runner.record_declined)."""
    canon = Canon(instance)
    written = set(written)
    # The folders under canon/approaches that hold an entry, found in one walk of that tree. Most elements of a
    # canon carry no approach entry, so asked of each element in turn, the file system would answer once for
    # every element of the canon at every publication, nearly always that the element has no such folder
    # (read_approaches).
    held = {path.parent for path in canon.approaches.rglob('*.md')}
    summary = {}
    for name in index['entries']:
        entry = None if earlier is None or name in written else earlier.get(name)
        if entry is None:
            record = read_record(canon, name)
            if record is None:
                continue
            meta, sections = record['meta'], record['sections']
            entry = {'weight': meta['weight'], 'short': meta.get('short'), 'proves': meta.get('proves'),
                     'refutes': meta.get('refutes'), 'source': meta.get('source'),
                     'description': ' '.join(sections['Description'].split()),
                     'proof': bool(sections.get('Proof'))}
        summary[name] = {**entry, 'approaches': (sorted(read_approaches(canon, name))
                                                 if canon.approaches / name_path(name) in held else [])}
    return summary
