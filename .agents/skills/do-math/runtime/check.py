"""Check transport structure and evidence identities; sessions judge mathematics."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from availability import no_research_outcome, reported_availability
from canon import (BESIDE_CANDIDATE, PREPARED, CanonError, candidate_records, load_change, name_path, relative_file,
                   remove_derived, tree_hash)
from canon_index import check_reports, folders_of
from coordination import repair_round, submission_folder
from examine import mandate_fault
from knowledge import ROOT_QUESTION, canonical_question, has_proof, is_statement, replay, settle
# Loaded with this module and not inside audit_formal: a session host checks a review's output when the session
# ends, possibly hours after it started, and a module it first loaded then would come from the installation as it
# then stands, beside the modules the host loaded at its start.
from lean_broker import BUILD_ID, Paths, job_record
from runtime_support import read_json
from settings import PRODUCERS

VERDICTS = ('confirmed', 'not_confirmed', 'undetermined', 'not_applicable')
# The one finding of check_session for which the host of a review resumes no turn (ending.supervise), since a
# candidate that changed is the runner's to restore: the files of the candidate under review changed after the
# review was assigned. Before it ends, the review can remove the files that were added to the folder, which
# `commands.check` names for it (check_report); after that the runner restores the candidate or has a new one
# made (Runner.recover_candidate).
CANDIDATE_CHANGED = 'candidate changed after review assignment'
# The paths of one kind that `commands.check` lists for a candidate that changed (candidate_differences). A run
# in the candidate folder can leave thousands of files there, and the list is read by a session.
LISTED_PATHS = 20


class Invalid(ValueError):
    pass


def need(condition, message):
    if not condition:
        raise Invalid(message)


def text(value, name):
    need(isinstance(value, str) and bool(value.strip()), name + ': nonempty text required')
    return value


# The ID rule of questions, concerns, proposals and approach entries. The questions command applies it to operator
# questions as well.
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]*')


def identifier(value):
    need(isinstance(value, str) and IDENTIFIER.fullmatch(value),
         f'invalid identifier: {value!r}; an identifier consists of letters, digits, "_" and "-" and begins with '
         'a letter or a digit')
    return value


def taken_question_ids(model):
    """IDs a new question cannot take, whether a peer proposes it or the operator publishes it."""
    return set(model['questions']) | set(model['question_aliases'])


def array(value, name):
    need(isinstance(value, list), name + ': array required')
    return value


def file(root, name, key):
    try:
        return relative_file(root, name, key)
    except CanonError as exc:
        raise Invalid(str(exc)) from None


def regular_tree(root):
    for p in [Path(root), *Path(root).rglob('*')]:
        need(not p.is_symlink() and not p.is_junction(), 'filesystem links cannot be published: ' + str(p))


def tree_hashes(root):
    """The file identities under which the runner freezes a candidate and review checks it."""
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in Path(root).rglob('*') if p.is_file()}


def candidate_differences(candidate, assigned):
    """The files in which a candidate differs from the identities it was assigned to its review with.

    Paths from the candidate folder, in order: under `added` the files that the assignment does not have, under
    `changed` those whose content is another, and under `missing` those that are no longer there. A kind with
    more than LISTED_PATHS paths gives the first of them and, as its last entry, the number of the others."""
    found = tree_hashes(candidate)

    def listed(paths):
        paths = sorted(paths)
        return paths[:LISTED_PATHS] + ([f'and {len(paths) - LISTED_PATHS} more'] if len(paths) > LISTED_PATHS else [])

    return {'added': listed(set(found) - set(assigned)),
            'changed': listed(p for p in set(found) & set(assigned) if found[p] != assigned[p]),
            'missing': listed(set(assigned) - set(found))}


def unique(rows):
    ids = [identifier(row.get('id')) for row in rows]
    repeated = sorted({value for value in ids if ids.count(value) > 1})
    need(not repeated, 'duplicate id: ' + ', '.join(repeated))
    return set(ids)


def prepared_candidate(root):
    """The receipt that `prepare` left for exactly these candidate files, or the reason there is none.

    prepare applies the candidate to a copy of the canon, builds it and extracts what it adds and
    replaces. The receipt names the files it saw, so a candidate edited afterwards has to be
    prepared again before review can rely on the lists of elements in it.

    What Python left in the folder after the receipt was written is no edit (canon.DERIVED). It is removed
    before the files are compared."""
    path = Path(root) / PREPARED
    need(path.is_file(), 'the candidate has not been prepared; run commands.prepare and correct what it reports')
    receipt = read_json(path)
    remove_derived(root)
    need(receipt.get('tree') == tree_hash(root, skip=BESIDE_CANDIDATE),
         'the candidate changed after it was prepared; run commands.prepare again')
    # This message stays in the runner's state as the reason of a retry and is given to the next session of the
    # job in its assignment, so it carries the beginning of the errors. Where that is not all of them, it says
    # so and names the receipt, which holds each of them whole.
    reported = '; '.join(receipt.get('errors', []))
    rest = (f' [the first 2,000 of {len(reported):,} characters; "errors" in {path} holds all of them]'
            if len(reported) > 2000 else '')
    need(receipt.get('ok') is True, 'prepare reported errors: ' + reported[:2000] + rest)
    return receipt


def carried_by(model, declaration, replaced=()):
    """What a settled statement has through the proof of this declaration alone: 'settled', 'formal', both or neither.

    A statement is settled through its settled proofs and formal through those of them that are
    formal. When one declaration holds the only such proof, replacing that proof decides whether the
    statement stays settled, or stays formal.

    `replaced` names the declarations whose proofs one candidate replaces together. The other proofs among
    them are not counted: they go out with this one, so none of them keeps the statement settled, or formal,
    for it. A candidate that replaces every proof through which a statement is settled is thus held to the
    conditions for each of them (stays_settled, unaccepted)."""
    elements = model['elements']
    element = elements.get(declaration)
    if element is None or not element.get('statement_of'):
        return set()
    statement = elements[element['statement_of']]
    if not statement['statement_settled']:
        return set()
    settled = [p for p in statement['proofs'] if elements[p]['settled'] and (p == declaration or p not in replaced)]
    formal = [p for p in settled if elements[p]['formal']]
    return ({'settled'} if settled == [declaration] else set()) | ({'formal'} if formal == [declaration] else set())


def trial_model(model, verdicts):
    """A copy of the model on which the standings can be computed again under other verdicts, by the computation
    that made them (knowledge.settle).

    `verdicts` stand over those of the model, by element. The copy holds anew the table of the verdicts and
    what the computation writes: the keys of the model, each element with its lists of concerns and findings,
    and each question. What the computation only reads, the copy shares with the model: the runner asks for
    such a computation inside a pass (Runner.finish, Runner.advance_build), and the model grows with the
    research."""
    return {**model, 'verdicts': {**model['verdicts'], **verdicts},
            'elements': {name: {**element, 'concerns': list(element['concerns']),
                                'findings': list(element['findings'])}
                         for name, element in model['elements'].items()},
            'questions': {qid: dict(question) for qid, question in model['questions'].items()}}


def settled_apart(model, declaration):
    """The elements as they stand when the proof of one declaration settles nothing.

    A statement that is settled here is settled through proofs that do not rest on that declaration.
    The standings are computed again on a copy of the model in which the declaration is given a proof that
    is not confirmed (trial_model). The runner asks this once for each replaced proof that alone settles its
    statement."""
    trial = trial_model(model, {declaration: {'element': declaration, 'correct': 'not_confirmed', 'accepted': False}})
    settle(trial)
    return trial['elements']


def named_additions(receipt, declaration):
    """The theorems a candidate adds on which the new proof of one declaration rests, in the order they are reached.

    The new proof names them itself, or the proof of an added theorem it rests on names them. What the canon
    already holds is not followed further: its standing says what rests on what (knowledge.settle)."""
    entries, added = receipt['entries'], set(receipt['added'])
    found, pending = [], list(entries[declaration]['uses'])
    while pending:
        name = pending.pop(0)
        if name in added and name not in found and entries[name]['kind'] == 'theorem':
            found.append(name)
            pending += entries[name]['uses']
    return found


def unaccepted(model, receipt, rows, declaration, replaced=()):
    """Of the new proof of one declaration and the theorems of the candidate on which it rests (named_additions),
    those that an assessment does not both confirm and accept; none where no statement is settled, or formal,
    through the proof of that declaration alone (carried_by).

    This is the condition of stays_settled that review's verdicts decide and no machine can. `rows` are the
    elements of the assessment, and `replaced` names the declarations whose proofs review lets the candidate
    replace (carried_by). The check of the assessment asks it of the research as it is when the review
    ends (assessment_check). A statement can come to be settled through that proof alone afterwards, while the
    candidate waits for its publication, and the review was then not asked for these verdicts, so the runner
    asks it again when it applies the candidate (Runner.advance_build)."""
    if not carried_by(model, declaration, replaced):
        return []
    given = {row['element']: row for row in rows}
    return [name for name in [declaration, *named_additions(receipt, declaration)]
            if given[name].get('correct') != 'confirmed' or given[name].get('accepted') is not True]


def stays_settled(model, receipt, declaration, replaced=()):
    """A settled statement's proof is replaced only by a proof under which the statement stays settled.

    A settled statement rests on settled statements only, in every revision of the canon. What a machine can
    decide of the new proof is checked here: it is a proof, complete in Lean or written in its record, and every
    statement of the canon it names is settled without counting the proof it replaces. A written proof names in
    its Lean proof what its argument uses, and that is what it rests on, so a written proof can take the place
    of another, as where review asks that the Lean proof name what the written argument uses. The new proof may
    rest on theorems that the same candidate adds (named_additions), as the proof of a formalizer rests on its
    lemmas and the derivation of a statement on the one that supersedes it. Such a theorem has no verdict yet,
    so it is held to what can be decided now: it has a proof, complete in Lean or written in its record, and the
    statements of the canon which that proof names are settled in the same way. Review's acceptance of the new
    proof and of each of those theorems is the remaining condition, which the check of the assessment makes
    (assessment_check). Where review withholds it, the old proof stays and the rest of the candidate is
    published (Runner.effective_change).

    Whether every proof that Lean proves from the allowed axioms stays so proved, the replaced proof and every
    proof that reaches it in Lean, is decided from what Lean reports for the whole library as the candidate
    leaves it (canon.formality_lost). Where the old proof made the statement formal, Lean proved it so, and the
    new proof has to be so proved as well; a written proof then enters as a declaration of its own.

    The research can change while a candidate waits for its review and for its publication, so the runner asks
    this again of the research as it is when it applies the candidate, and with it whether the assessment
    confirms and accepts what the statement then needs (unaccepted). Replacements that no longer pass are held
    back, the rest of the candidate is published, and a peer reconciles them with the reason
    (Runner.separate_candidate)."""
    # `replaced` names the declarations whose proofs the candidate replaces together (carried_by).
    carried = carried_by(model, declaration, replaced)
    if not carried:
        return
    elements, entries = model['elements'], receipt['entries']
    statement = elements[declaration]['statement_of']
    # Said where other proofs settle the statement as well and the candidate replaces each of them.
    together = '' if carried <= carried_by(model, declaration) else (
        ' only through proofs that this candidate replaces together')
    need(has_proof(entries[declaration]),
         f'{statement} is settled{together}, and the new proof of {declaration} ends in sorry in Lean and has no '
         'written proof in its record; the statement would no longer be settled. A proof of a settled statement is '
         'replaced only by a proof, complete in Lean or written under "## Proof" in its record with its Lean proof '
         'naming what the written argument uses, that names settled statements or theorems that this candidate '
         'adds with their proofs')
    apart = settled_apart(model, declaration)
    for name in [declaration, *named_additions(receipt, declaration)]:
        proof = entries[name]
        names = f'the new proof of {declaration} names'
        if name != declaration:
            names = f'the new proof of {declaration} rests on {name}, which this candidate adds and whose proof names'
            need(has_proof(proof),
                 f'{statement} is settled{together}, and the new proof of {declaration} rests on {name}, which this '
                 f'candidate adds without a proof; the statement would no longer be settled. Give {name} its proof, '
                 f'complete in Lean or written in its record, or leave the proof of {declaration} as it is until '
                 f'{name} is settled')
        for used in proof['uses']:
            if used not in elements or elements[used]['kind'] != 'theorem':
                continue
            target = elements[elements[used]['statement_of']]
            need(target['statement_settled'],
                 f'{statement} is settled{together}, and {names} {used}, which is not settled; the statement would '
                 'no longer be settled')
            # A named statement that is settled through the replaced proof alone would wait for the new proof,
            # and the new proof for it: neither would be settled, and the statement would not be either.
            need(apart[target['name']]['statement_settled'],
                 f'{statement} is settled{together}, and {names} {used}, which is settled only through the proof '
                 f'of {declaration} that this candidate replaces; the statement would rest on itself and would no '
                 'longer be settled')


def unsettled_after(model, receipt, records, replaced, rows=None):
    """Of the settled statements with a proof among `replaced`, those that the new proofs of a candidate, taken
    together, would leave unsettled.

    stays_settled asks of one replaced proof at a time, with every other proof as the canon has it. Three
    things pass it and leave a statement unsettled once the candidate is published. Two new proofs each name
    the other's statement, which the other's old proof still settles while one of them is asked. Both proofs
    of one statement come to name a statement that is settled only through it, which the other old proof
    still settles while one of them is asked. And a statement has a second proof that rests on the first:
    carried_by counts the second as keeping the statement settled, so nothing is asked of a replacement of
    the first.

    So the standings are computed on the research as the candidate leaves it (trial_model, knowledge.settle).
    Each declaration of `replaced` whose statement is settled has the proof that the receipt gives it. Each
    element the candidate adds is there, and a theorem whose record says `proves` is a further proof of the
    statement named: such a proof can be what keeps a statement settled whose new proofs rest on one another.
    `records` are the candidate's, by name path (canon.candidate_records); the receipt of `prepare` does not
    hold `proves`. `rows` are the elements of an assessment, and the new and the added proofs have its
    verdicts. Without `rows` each of them counts as confirmed and accepted, which is all that can be asked
    of a peer's candidate before its review.

    A statement is named only where the replacements make the difference: it is settled with the additions
    alone in place and not with the new proofs as well. An added proof of a refuted statement that review
    accepts makes that statement contested, and what rests on either side is then no longer settled
    (knowledge.settle); that is what such a proof is published for, and no effect of a replacement. For the
    same reason an added theorem is not counted as a refutation here. A replaced proof of a statement that
    is not settled stays as the canon has it: nothing settled rests on it."""
    elements = model['elements']
    held = {name: elements[name]['statement_of'] for name in replaced
            if elements.get(name, {}).get('statement_of')
            and elements[elements[name]['statement_of']]['statement_settled']}
    if not held:
        return []
    given = {row['element']: row for row in rows or []}

    def after(put):
        trial = trial_model(model, {name: given[name] if rows is not None else
                                    {'element': name, 'correct': 'confirmed', 'accepted': True}
                                    for name in [*put, *receipt['added']]})
        for name in put:
            entry = receipt['entries'][name]
            trial['elements'][name].update(lean_proof=entry['lean_proof'], written_proof=entry['written_proof'],
                                           uses=entry['uses'], axioms=entry['axioms'])
        for name in receipt['added']:
            proves = records[name_path(name)]['meta'].get('proves')
            # The keys of an element of the model that the receipt does not give (knowledge.new_model) are set as
            # for an element whose record says nothing; the computation reads none of them for what is settled.
            trial['elements'][name] = {'name': name, 'module': '', 'library': [], 'weight': 'step', 'short': '',
                                       'description': '', 'proves': proves, 'refutes': None, 'source': None,
                                       'approaches': [], 'concerns': [], 'findings': [], **receipt['entries'][name]}
            if proves:
                # Lean confirmed the claim when the candidate was prepared (canon.check_applied).
                trial['pairs'] = {**trial['pairs'], f'same|{name}|{proves}': True}
        settle(trial)
        return trial['elements']

    without, under = after([]), after(list(held))
    return sorted({statement for statement in held.values()
                   if without[statement]['statement_settled'] and not under[statement]['statement_settled']})


def change_check(root, model, owner):
    """A peer's candidate change: its manifest, its files, and what a machine can decide about them.

    Any peer can propose to replace the proof of a declaration, whatever its task's description of its work
    names: review decides whether the new proof takes the place of the one the canon has. What a machine
    decides is checked here and where the candidate is prepared and published (canon.check_applied,
    canon.apply_lean): a statement that stays as it is, a settlement that the replacement keeps, and a proof
    that no other publication replaced in between."""
    try:
        change = load_change(root)
    except CanonError as exc:
        raise Invalid(str(exc)) from None
    for key in ('title', 'description'):
        text(change.get(key), f'"{key}" in change.json')  # which load_change leaves to an organizer's other file
    receipt = prepared_candidate(root)
    known = set(model['elements']) | set(receipt['added'])
    for item in change['replace']:
        statement = model['elements'].get(item['declaration'], {}).get('statement_of')
        if statement and model['elements'][statement]['statement_settled']:
            stays_settled(model, receipt, item['declaration'], [other['declaration'] for other in change['replace']])
    # The new proofs taken together, each proof the candidate brings counted as accepted (unsettled_after).
    records = candidate_records(root, change)
    lost = unsettled_after(model, receipt, records, [item['declaration'] for item in change['replace']])
    need(not lost,
         f"{', '.join(lost)} would no longer be settled with the new proofs of this candidate in place, also where "
         'review accepts every proof the candidate brings: the new proofs rest on the statements of one another, '
         'or on a statement that is settled only through a proof this candidate replaces, so that no proof of the '
         'statement would rest on settled statements alone. Leave one of those proofs as the canon has it, or '
         'enter the new proof as a declaration of its own with "proves"')
    paths = {name_path(name): name for name in known}
    for relative in change['approaches']:
        folder, _, entry = relative.rpartition('/')
        need(folder in paths, f'approaches/{relative}: its folder follows the name of no element')
        # An entry stands under the statement its approach was aimed at. Under a declaration that is another proof
        # of that statement, the view of the statement does not print it. A declaration that this candidate adds
        # is not in the research yet: its record says which statement it is another proof of, which Lean
        # confirmed when the candidate was prepared (canon.check_applied).
        declared = paths[folder]
        proves = None if declared in model['elements'] else records[folder]['meta'].get('proves')
        statement = model['elements'].get(proves or declared, {}).get('statement_of') or proves
        if statement not in (None, declared):
            raise Invalid(f'approaches/{relative}: {declared} is another proof of {statement}; an approach '
                          'entry stands under the statement it was aimed at, here '
                          f'approaches/{name_path(statement)}/{entry}')
        identifier(entry[:-3])
    for relative in change['understanding']:
        need('/' not in relative, f'questions/{relative}: one file per question, named by its ID')
        qid = relative[:-3]
        need(qid in model['questions'] or qid in model['question_aliases'],
             f'questions/{relative} names no question of the frontier')
        need(canonical_question(model, qid) != ROOT_QUESTION,
             f'questions/{relative}: the account of the problem as a whole is written by the organizer; say in the '
             'description of the change what it should now say')
    questions = array(change['questions'], 'questions')
    proposed = unique(questions)
    prefix = identifier(owner) + '-'
    need(all(q.startswith(prefix) and len(q) > len(prefix) for q in proposed),
         'new question proposals must use their peer session prefix: ' + prefix)
    taken = sorted(proposed & taken_question_ids(model))
    need(not taken, 'question proposal ID already names a question or a question alias: ' + ', '.join(taken))
    for question in questions:
        need(set(question) == {'id', 'statement', 'grounds'}, 'a question proposal has "id", "statement" and "grounds"')
        text(question.get('statement'), 'question.statement')
        text(question.get('grounds'), 'question.grounds')
    resolutions = array(change['resolutions'], 'resolutions')
    unique(resolutions)
    for resolution in resolutions:
        target = resolution.get('question')
        need(target in model['questions'] or target in model['question_aliases'],
             f"resolution {resolution['id']}: \"question\" must name an existing question, and {target!r} names none")
        need(canonical_question(model, target) != ROOT_QUESTION, 'question q0 is not resolved by an explanation')
        need(any(canonical_question(model, relative[:-3]) == canonical_question(model, target)
                 for relative in change['understanding']),
             f'a resolution of {target} comes with the text that settles it, as questions/{target}.md')
    need(not change['retire'], 'only the organizer retires an alternative proof')
    return change, receipt


def concerns_check(values, known):
    unique(array(values, 'concerns'))
    for concern in values:
        text(concern.get('reason'), 'concern.reason')
        text(concern.get('evidence'), 'concern.evidence')
        targets = array(concern.get('targets'), 'concern.targets')
        need(bool(targets), 'a concern names the elements whose proof it questions')
        for name in targets:
            need(name in known, 'concern targets an unknown element: ' + str(name))


def findings_check(values, model, known):
    for finding in array(values, 'findings'):
        need(finding.get('status') in ('cleared', 'confirmed', 'undetermined'),
             'finding.status is one of cleared, confirmed, undetermined')
        text(finding.get('reason'), 'finding.reason')
        for cid in array(finding.get('concerns'), 'finding.concerns'):
            need(cid in model['concerns'],
                 f'finding.concerns names {cid!r}, which is no published concern. A published concern has the ID '
                 '"<publication ID>/<id>" that the frontier and the view of its element show; a concern that this '
                 'assessment raises has no such ID yet and cannot be named in its findings')
        for key in ('invalidates', 'validates'):
            for name in array(finding.get(key, []), key):
                need(name in known, 'finding targets an unknown element: ' + str(name))
        # Review's second judgment of the proofs whose confirmation the finding establishes (knowledge.apply_findings).
        need('accepted' not in finding or (type(finding['accepted']) is bool and bool(finding.get('validates'))),
             'finding.accepted is Boolean and says whether the proofs the finding names in "validates" are accepted')
        for qid in array(finding.get('reopens', []), 'reopens'):
            need(qid in model['questions'] or qid in model['question_aliases'],
                 'finding reopens an unknown question: ' + str(qid))


def audit_formal(instance, session, check):
    """Review's own compile of the candidate: a finished build of this session whose targets were compiled afresh.

    The build is the one `commands.verify` made, which the last check below confirms, and the targets of that
    build are the modules the candidate changes on the canon as it stands, with the extraction. The modules
    named in the peer's receipt are not looked for: a rearrangement published after the candidate was prepared
    can have moved a declaration it replaces into another module, and the candidate still applies there."""
    need(isinstance(check, dict), 'confirming a proof that is complete in Lean needs formal_check')
    build = text(check.get('build'), 'formal_check.build')
    need(BUILD_ID.fullmatch(build), 'formal_check.build is the ID of the build that commands.verify reported')
    record = job_record(Paths(instance), build)
    if record and record['status'] == 'duplicate':
        record = job_record(Paths(instance), record['duplicate_of'])
    need(record and record['status'] == 'finished' and record['session'] == session,
         'formal check must be a finished build of this reviewing session')
    modules = record['modules']
    need(all(m['status'] == 'cached' or (m['status'] == 'finished' and m.get('exit_code') == 0) for m in modules.values()),
         'the review build did not compile')
    for module in record['targets']:
        need(modules.get(module, {}).get('job') and modules[module]['status'] == 'finished',
             'review must compile the changed modules itself (commands.verify does); the build named in '
             f'formal_check took {module} from the cache')
    outcome = Path(instance) / 'sessions' / session / 'work/verify/outcome.json'
    need(outcome.is_file() and read_json(outcome).get('build') == record['id'] and read_json(outcome).get('ok') is True,
         'formal_check.build is not the build of the last successful commands.verify')


def assessment_check(data, root, candidate, model, instance, sid):
    need(type(data.get('publish')) is bool, 'publish must be Boolean')
    text(data.get('reason'), 'assessment.reason')
    text(data.get('contribution'), 'assessment.contribution')
    file(root, data.get('feedback'), 'assessment.feedback')
    try:
        change = load_change(candidate)
    except CanonError as exc:
        raise Invalid(str(exc)) from None
    receipt = read_json(Path(candidate) / PREPARED)
    judged = receipt['added'] + receipt['replaced']
    rows = array(data.get('elements'), 'assessment.elements')
    need(len(rows) == len(judged) and {x.get('element') for x in rows} == set(judged),
         'judge each element the candidate adds or whose proof it replaces exactly once: ' + ', '.join(judged))
    formal = False
    for row in rows:
        entry = receipt['entries'][row['element']]
        need(row.get('correct') in VERDICTS, f"{row['element']}: correct is one of " + ', '.join(VERDICTS))
        need(type(row.get('accepted')) is bool, f"{row['element']}: accepted must be Boolean")
        text(row.get('reason'), f"{row['element']}: reason")
        proved = is_statement(entry) and has_proof(entry)
        if proved:
            need(row['correct'] != 'not_applicable', f"{row['element']} has a proof; judge whether it is correct")
        else:
            need(row['correct'] == 'not_applicable' and not row['accepted'],
                 f"{row['element']} has no proof to judge; use \"correct\": \"not_applicable\" and \"accepted\": false")
        need(not row['accepted'] or row['correct'] == 'confirmed',
             f"{row['element']}: only a proof confirmed as correct can be accepted")
        if row['element'] in receipt['replaced']:
            if model['elements'].get(row['element'], {}).get('standing') == 'no_proof':
                # A first proof has no other proof to take the place of; it enters with the verdict given here.
                need(row.get('replaces') in (None, True),
                     f"{row['element']} has no proof in the canon yet, so its first proof enters with your verdict; "
                     '"replaces" is asked only where the canon already has a proof')
            else:
                # Review says whether the new proof takes the place of the one the canon has; the runner
                # replaces only those, and the others are recorded among the approaches tried.
                need(type(row.get('replaces')) is bool,
                     f"{row['element']} already has a proof in the canon; say with \"replaces\" whether the new one takes its place")
                # A statement that is settled through this proof alone stays settled only under an accepted proof
                # that rests on settled statements (unaccepted). The theorems of this candidate on which the new
                # proof rests (named_additions) have their verdicts from this assessment and from no other, and the
                # check of the peer's candidate found what their proofs name of the canon settled (stays_settled).
                # The proofs that this assessment puts in place go out together (carried_by).
                withheld = unaccepted(model, receipt, rows, row['element'],
                                      [r['element'] for r in rows if r.get('replaces') is True]) if row['replaces'] else []
                need(row['element'] not in withheld,
                     f"{row['element']} holds the proof through which a settled statement is settled; a new proof takes "
                     'its place only when you confirm and accept it, so answer "replaces": false otherwise')
                if withheld:
                    raise Invalid(
                        f"{row['element']} holds the proof through which a settled statement is settled, and its "
                        f'new proof rests on {withheld[0]}, which this candidate adds; the new proof takes the place '
                        f'of the old one only when you confirm and accept {withheld[0]} as well, so answer '
                        '"replaces": false otherwise')
        else:
            need(row.get('replaces') is None,
                 f"{row['element']} is added by the candidate; \"replaces\" is asked only of a proof that would take "
                 'the place of one the canon has, and an added element enters with your verdict')
        formal = formal or (proved and entry['lean_proof'] == 'complete' and row['correct'] == 'confirmed')
    # The proofs this assessment puts in place, taken together under its verdicts (unsettled_after). A statement
    # that would be unsettled under any verdicts is left to the runner, as the conditions of stays_settled are:
    # the research changed after the peer's check, and the runner asks again when it applies the candidate
    # (Runner.advance_build).
    put = [row['element'] for row in rows if row['element'] in receipt['replaced'] and row.get('replaces') is not False]
    records = candidate_records(candidate, change)
    lost = unsettled_after(model, receipt, records, put, rows)
    lost = sorted(set(lost) - set(unsettled_after(model, receipt, records, put))) if lost else []
    need(not lost,
         f"{', '.join(lost)} would no longer be settled under the verdicts of this assessment: with the proofs it "
         'puts in place, no proof of the statement would be accepted and rest on settled statements alone. A new '
         'proof takes the place of a proof of a settled statement only when the statement stays settled, so answer '
         '"replaces": false for a proof of that statement otherwise')
    if formal:
        audit_formal(instance, sid, data.get('formal_check'))
    if data['publish']:
        entry_reviews_check(data.get('entry_reviews'), change)
    questions = {q['id'] for q in change['questions']}
    verdicts = {}
    for row in array(data.get('questions', []), 'assessment.questions'):
        need(row.get('proposal') in questions,
             f"\"questions\" judges {row.get('proposal')!r}, which is no question this candidate proposes; its "
             'proposals are ' + (', '.join(sorted(questions)) or 'none'))
        need(row['proposal'] not in verdicts, f"\"questions\" judges the proposal {row['proposal']} twice")
        need(row.get('verdict') in ('admitted', 'declined', 'revise'),
             f"question {row['proposal']}: verdict must be admitted, declined or revise")
        text(row.get('reason'), f"question {row['proposal']}: reason")
        duplicate = row.get('duplicate_of')
        need(duplicate is None or duplicate in model['questions'] or duplicate in model['question_aliases'],
             f"question {row['proposal']}: duplicate_of must name an existing question, and {duplicate!r} names none")
        need(duplicate is None or row['verdict'] == 'declined',
             f"question {row['proposal']}: \"duplicate_of\" is allowed only with the verdict \"declined\"")
        verdicts[row['proposal']] = row['verdict']
    need(set(verdicts) == questions,
         '"questions" needs one entry for each question the candidate proposes; none judges '
         + ', '.join(sorted(questions - set(verdicts))))
    resolutions = {r['id'] for r in change['resolutions']}
    resolved = {}
    for row in array(data.get('resolutions', []), 'assessment.resolutions'):
        need(row.get('proposal') in resolutions,
             f"\"resolutions\" judges {row.get('proposal')!r}, which is no resolution this candidate proposes; its "
             'proposals are ' + (', '.join(sorted(resolutions)) or 'none'))
        need(row['proposal'] not in resolved, f"\"resolutions\" judges the proposal {row['proposal']} twice")
        need(type(row.get('resolved')) is bool, f"resolution {row['proposal']}: resolved must be Boolean")
        text(row.get('reason'), f"resolution {row['proposal']}: reason")
        resolved[row['proposal']] = row['resolved']
    need(set(resolved) == resolutions,
         '"resolutions" needs one entry for each resolution the candidate proposes; none judges '
         + ', '.join(sorted(resolutions - set(resolved))))
    known = set(model['elements']) | set(receipt['added'])
    concerns_check(data.get('concerns', []), known)
    findings_check(data.get('findings', []), model, known)
    # A report names a description of the canon or one that the candidate brings: the line of a module the
    # candidate adds is the one this review was asked to judge, and the folders such a module opens come
    # with it, as the elements a report may name hold those the candidate adds.
    index_reports_check(data, set(model['modules']) | {relative[:-len('.lean')].replace('/', '.')
                                                        for relative in change['modules']},
                        known, 'of the canon or of this candidate')
    if not data['publish']:
        need(not any(v == 'admitted' for v in verdicts.values()) and not any(resolved.values())
             and not data.get('concerns') and not data.get('findings'),
             'an excluded candidate changes nothing that is shared: with "publish": false, give each proposed question '
             'the verdict "declined" or "revise" and each proposed resolution "resolved": false, and leave "concerns" '
             'and "findings" empty')
    for path in Path(root).iterdir():
        need(path.name.casefold() not in ('change.json', 'applied.json', 'provenance.json', 'verify.json'),
             'review output top-level names change.json, applied.json, provenance.json and verify.json are '
             'reserved for publication attachments')


def entry_reviews_check(reviews, change):
    """`entry_reviews` of the assessment of a candidate that is published: for each approach entry and each
    understanding text the candidate carries, by its path in the candidate, the commentary that the text as a
    whole carries in the canon from now on, or null where review judged that commentary would not help the
    sessions that read the text. The runner writes it beneath that text alone (canon.apply_written); review's
    assessment of the whole change stays in `contribution`. A text that the assessment does not name would have
    no judgment of review on whether earlier commentary stays, so every text is named, and null is how review
    says that none is needed. A path that is no such text of the candidate would be commentary that no text
    carries."""
    texts = (['approaches/' + relative for relative in change['approaches']]
             + ['questions/' + relative for relative in change['understanding']])
    if reviews is None and not texts:
        return
    need(isinstance(reviews, dict),
         'entry_reviews: an object required, with one member for each approach entry and understanding text of the '
         'candidate, named by its path in the candidate, whose value is your commentary on that text or null: '
         + (', '.join(texts) or 'this candidate carries none, so give {}'))
    unknown = sorted(set(reviews) - set(texts))
    need(not unknown, f"entry_reviews names {', '.join(unknown)}, which is no approach entry or understanding text "
                      'of this candidate; its texts are ' + (', '.join(texts) or 'none'))
    missing = [key for key in texts if key not in reviews]
    need(not missing, f"entry_reviews has no member for {', '.join(missing)}; give each approach entry and "
                      'understanding text of the candidate your commentary on it, or null where none would help '
                      'its readers')
    for key, value in reviews.items():
        need(value is None or (isinstance(value, str) and bool(value.strip())),
             f'entry_reviews: {key} is nonempty text or null')


def index_reports_check(data, modules, known, where):
    """What a review itself found of the index, under `index_reports` of its assessment: a description that did
    not lead it to an element. The key is optional. A report names one of `modules` or a folder above one of
    them, and an element of `known`; `where` says, in the refusal, where such a module or folder was looked for."""
    try:
        reports = check_reports(data.get('index_reports', []), '"index_reports" in assessment.json')
    except CanonError as exc:
        raise Invalid(str(exc)) from None
    described = modules | set(folders_of(modules))
    for report in reports:
        need(report['description'] in described,
             f'index_reports names no folder or module {where}: ' + report['description'])
        need(report['element'] in known, 'index_reports names an unknown element: ' + report['element'])


def comprehensive_check(data, root, model):
    file(root, data.get('feedback'), 'assessment.feedback')
    findings_check(data.get('findings'), model, set(model['elements']))
    concerns_check(data.get('concerns', []), set(model['elements']))
    # A comprehensive review assesses no candidate, so its reports name descriptions and elements of the canon.
    # They are published with the assessment and listed as those of a change are (knowledge.assessment_event).
    index_reports_check(data, set(model['modules']), set(model['elements']), 'of the canon')


def retirement_check(model, item):
    """One entry of `retire` in an organizer's change: the alternative is another proof of the statement it goes
    into, its proof does not stand lower than the proof it displaces, and the statement keeps what it has
    through the displaced proof alone.

    The proof under the statement's own name leaves the source, and no review has compared the two. Two accepted
    proofs stand equally and can still differ in what they settle. Where the statement is settled, or formal,
    through the proof under its own name alone (carried_by), the alternative's proof is not settled, or not both
    settled and formal, and under it the statement would lose that, and with it every statement whose proof
    rests on it. The check is made of the organizer's output (organization_check). A publication that is made
    while that output waits for its turn can give the statement's own declaration a proof that stands higher,
    withdraw the confirmation of the alternative's, or leave the statement settled through its own proof alone,
    so the runner makes it again of the research as it is when it applies the change, and a change that no
    longer passes goes to a replacement organizer with the reason (Runner.advance_build)."""
    need(model['elements'].get(item['alternative'], {}).get('statement_of') == item['into'],
         f"{item['alternative']} is not another proof of {item['into']}")
    moving, leaving = model['elements'][item['alternative']], model['elements'][item['into']]
    rank = lambda e: (('no_proof', 'not_confirmed', 'held', 'accepted').index(e['standing']),
                      e['lean_proof'] == 'complete')
    need(rank(moving) >= rank(leaving),
         f"{item['alternative']} would take the place of a proof of {item['into']} that stands higher; "
         'a retirement keeps the proof with the higher standing, and of two proofs with the same standing '
         'the one that is complete in Lean')
    # What the statement has through the proof under its own name alone, the alternative's proof does not give it.
    carried = carried_by(model, item['into'])
    need('settled' not in carried,
         f"{item['into']} is settled through the proof under its own name alone, and the proof of "
         f"{item['alternative']} is not settled; under that proof the statement would no longer be settled. "
         'Leave the two declarations as they are until the proof of the alternative is settled')
    need('formal' not in carried,
         f"{item['into']} is formal through the proof under its own name alone, and the proof of "
         f"{item['alternative']} is not both settled and formal; under that proof the statement would no longer "
         'be formal. Leave the two declarations as they are until the proof of the alternative is settled and formal')


def organization_check(data, root, model):
    """An organizer's output: what it says of its organization, question merges, subinstances, and optionally a
    change of its own.

    Its change adds theorems proved in Lean from the allowed axioms, among them agreements of two definitions
    or statements and private theorems of the canon made public, or rearranges modules; `retire` names an
    alternative proof whose text now stands under the statement's own name. It also carries descriptions,
    and the account of the problem as a whole. The machine checks of that change are made when it is
    prepared and again at publication. Which published changes the organizer answers for is the runner's
    record and not part of this output (Runner.make_pack, Runner.publish)."""
    for key in ('title', 'description'):
        text(data.get(key), f'"{key}" in organization.json')
    for item in array(data.get('subinstances', []), 'subinstances'):
        need(isinstance(item, dict) and set(item) == {'goal', 'reason'}, 'a subinstance has exactly "goal" and "reason"')
        text(item['reason'], 'the reason of a subinstance')
        goal, element = item['goal'], model['elements'].get(item['goal'])
        need(element is not None and element['statement_of'] == goal,
             f'the goal of a subinstance is a statement of the canon, under the name of its own declaration, which '
             f'{goal!r} is not')
        need(not element['statement_settled'] and not element['refuted_by'] and not element['contested'],
             f'{goal} is settled, refuted or contested, and a subinstance takes an open statement for its goal')
        need(goal != model['elements'][model['root']]['statement_of'],
             'the goal of a subinstance is narrower than the root')
        need(goal not in model['subinstances'],
             f'{goal} has been the goal of a subinstance already; the operator can have stopped that one')
    for merge in array(data.get('merge_questions', []), 'merge_questions'):
        for key in ('from', 'into'):
            need(merge.get(key) in model['questions'],
                 f'question merge needs existing questions: "{key}" is {merge.get(key)!r}, which names no question')
        need(ROOT_QUESTION not in (canonical_question(model, merge['from']), canonical_question(model, merge['into'])),
             'question q0 keeps its identity: it is not merged into another question, and no question is merged into it')
        text(merge.get('reason'), 'question merge reason')
    if not (Path(root) / 'change.json').exists():
        held = [name for name in ('lean', 'rewrite', 'replace', 'records', 'questions', 'descriptions')
                if (Path(root) / name).exists()] + (['"delete" of organization.json'] if data.get('delete') else [])
        need(not held, ', '.join(held) + ': this takes effect only as part of a change; write change.json and prepare '
                       'the change')
    else:
        try:
            change = load_change(root)
        except CanonError as exc:
            raise Invalid(str(exc)) from None
        prepared_candidate(root)
        need(not change['questions'] and not change['resolutions'] and not change['approaches']
             and set(change['understanding']) <= {ROOT_QUESTION + '.md'},
             'an organizer change holds Lean modules, replacements, records, descriptions and the account of '
             f'{ROOT_QUESTION} only')
        # The lines of modules and the descriptions of folders under descriptions/ are part of an organizer's
        # change as well; load_change has read them. A report that a description did not lead to an element is
        # a note for the organizers (canon_index.due_text), written by a peer in descriptions/reports.json of
        # its candidate and by a review in its assessment. The organizer that finds such a description is the
        # one that repairs it, so its change carries no report, and the publication of an organization reads
        # none.
        need(not change['index_reports'],
             'descriptions/reports.json belongs to the candidate of a peer, and a review reports under '
             '"index_reports" in its assessment. An organizer that finds a description which does not lead to an '
             'element rewrites that description in its own change; remove the file and prepare the change again')
        for item in change['retire']:  # load_change has confirmed the form of each entry
            retirement_check(model, item)


def repairs_check(data, output, rounds):
    """What a review wants repaired against which repair its candidate is (coordination.repair_round): `rounds` is
    0 for the review of work that is no repair, and for a comprehensive review.

    The ordinary repair is one round: such a review leaves output/repairs/ when it judges a repair worth its cost,
    and one peer is given it (Runner.queue_repairs). The review of a repair leaves the folder only where it finds an
    outstanding defect serious enough to warrant another peer, and says what that defect is and why it warrants one
    in `repair_exception`, nonempty text. What remains to improve otherwise stays in its feedback and in its reasons
    for the elements, where later sessions read it. So the field stands only with the folder, and only in the review
    of a repair, where the runner reads it."""
    exception = data.get('repair_exception')
    wanted = (output / 'repairs').exists()
    if exception is not None:
        text(exception, 'assessment.repair_exception')
        need(rounds > 0,
             'assessment.repair_exception is written only by the review of a repair, a candidate that a peer made '
             'from what an earlier review wanted repaired; the work you review is no repair, so what you list under '
             'output/repairs/ goes to a peer without it. Remove the field')
        need(wanted,
             'assessment.repair_exception explains why a further peer is to repair what you found, and your output '
             'holds no folder repairs/ for that peer; write output/repairs/report.md, or remove the field')
    elif wanted and rounds:
        raise Invalid(
            'the candidate you review is itself a repair'
            + (f' (repair {rounds} of its line of work)' if rounds > 1 else '') + ', so the ordinary repair of the work it comes from has been made. output/repairs/ goes to a further '
            'peer only where you find an outstanding defect serious enough to warrant one, as a missing essential '
            'argument or a false mathematical assertion can be; then say in "repair_exception" of assessment.json '
            'what that defect is and why it warrants another peer. Otherwise remove output/repairs/ and keep what '
            'remains to be done in your feedback and in your reasons for the elements, where later sessions read it')


def output_json(output, name):
    """The JSON file in which a review or an organizer writes what it decided, read from its output folder.

    Where the file is not there yet, or is not JSON, the fault says so in words and names the file: the system's
    error text for a missing file holds a path of this machine, and the parser's own sentence names no file."""
    need((output / name).is_file(), f'the output folder holds no {name}')
    try:
        return read_json(output / name)
    except ValueError as exc:
        raise Invalid(f'{name} is not JSON ({exc})') from None


def check_session(session, model=None):
    """The faults found in the output of a session, as a list of texts; an empty list where the output passes.

    `model` is the research state, from a caller that holds it as a replay would return it now: the runner,
    when it collects a peer, a review or an organizer (Runner.held_research). It is read here and not
    changed (the standings are computed again on copies: trial_model). Without it the research is built
    here, as for the session host and for the command `check`."""
    try:
        session = Path(session).resolve()
        inp = read_json(session / 'input.json')
        instance, role, task = Path(inp['instance']), inp['role'], inp['task']
        output = session / 'output'
        # Made here for every role, before the roles part: no output folder holds a filesystem link.
        regular_tree(output)
        if role in PRODUCERS:
            outcome = no_research_outcome(session, role)
            if outcome is not None:
                reported_availability(session, outcome)
            # Nothing else of a producing session's output is checked here: what the session retained goes to a
            # peer, or to a new session of its role that continues the task (Runner.finish, Runner.hand_over).
            return []
        # Made after the producing roles have returned: the check of their output reads the session's own folder alone.
        if model is None:
            model = replay(instance)
        if role == 'peer':
            change_check(output, model, session.name)
        elif role == 'review' and task['kind'] == 'candidate':
            candidate = Path(task['candidate'])
            # A script of the candidate that the review ran where it stands left Python's cache beside it, which
            # is no change to the candidate (canon.DERIVED). It is removed here, apart from the files of that
            # kind that the candidate was frozen with, and every file that is then there is compared.
            remove_derived(candidate, task['candidate_hashes'])
            need(tree_hashes(candidate) == task['candidate_hashes'], CANDIDATE_CHANGED)
            assessment = output_json(output, 'assessment.json')
            assessment_check(assessment, output, candidate, model, instance, inp['session'])
        elif role == 'review':
            assessment = output_json(output, 'assessment.json')
            comprehensive_check(assessment, output, model)
        elif role == 'organizer':
            organization_check(output_json(output, 'organization.json'), output, model)
        else:
            raise Invalid('unknown role')
        if role == 'review':
            # Which repair the candidate is, from the pipelines as the runner keeps them; a comprehensive review has
            # no pipeline and judges no repair.
            pipelines = read_json(instance / 'runner/state.json')['pipelines'] if inp.get('pipeline') else {}
            repairs_check(assessment, output, repair_round(pipelines, inp.get('pipeline')))
            if (output / 'repairs').exists():
                submission_folder(output / 'repairs')  # what the runner gives a peer (Runner.queue_repairs)
        # Checked last, after the output itself: a peer and an organizer commission an adversarial examination of
        # their substantially complete output before they end (examine.py).
        fault = mandate_fault(session, inp)
        need(fault is None, fault)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return [str(exc)]
    return []


def check_report(session):
    """What `commands.check` prints for a session: whether its output passed, and the faults that were found.

    Where the one fault is that the candidate under review changed, `candidate` names the files that differ
    (candidate_differences), so that the review which runs the command need not compare the folder with the
    identities in its input.json itself. The fault stays the one message by which the session host and the
    runner know it (CANDIDATE_CHANGED), and the files are compared for the list after check_session has
    returned, a second time."""
    errors = check_session(session)
    report = {'ok': not errors, 'errors': errors}
    if errors == [CANDIDATE_CHANGED]:
        task = read_json(Path(session) / 'input.json')['task']
        report['candidate'] = candidate_differences(task['candidate'], task['candidate_hashes'])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    args = parser.parse_args()
    report = check_report(args.session)
    print(json.dumps(report))
    return int(not report['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
