"""Check the output files and evidence required for your role.

Correct any reported error and run the check again. The command can stop
at the first problem. A pass covers only the file checks for your role.
You still need to judge the mathematics and finish any outstanding work.
A lead reviewer must obtain both independent reports."""
import argparse
from collections import ChainMap, deque
import hashlib
import json
from pathlib import Path
import re

from availability import no_research_outcome, reported_availability
from canon import (BESIDE_CANDIDATE, PREPARED, Canon, CanonError, load_candidate, load_change, name_path,
                   publication_conflicts, relative_file, relationship_errors, remove_derived, tree_hash)
from canon_index import check_reports, folders_of
from coordination import repair_round, submission_folder
from examine import mandate_fault
from knowledge import (ROOT_QUESTION, canonical_question, concern_targets, has_proof, instance_metadata, is_statement,
                       proof_premises, proof_version, replay, settle)
# Loaded with this module and not inside audit_formal: a session host checks a review's output when the session
# ends, possibly hours after it started, and a module it first loaded then would come from the installation as it
# then stands, beside the modules the host loaded at its start.
from lean_broker import BUILD_ID, Paths, job_record
from runtime_support import read_json
from settings import PRODUCERS

VERDICTS = ('confirmed', 'not_confirmed', 'undetermined', 'not_applicable')
# The one finding of check_session that does not hold back a review's decision to end (ending.own_ending), since
# a candidate that changed is the runner's to restore: the files of the candidate under review changed after the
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
         f'invalid identifier: {value!r}. Start with an ASCII letter or digit. Use only ASCII letters, digits, '
         'underscores and hyphens.')
    return value


def taken_question_ids(model):
    """IDs a new question cannot take, whether a peer proposes it or the operator publishes it."""
    return {key.casefold() for key in (*model['questions'], *model['question_aliases'])}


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
    seen, repeated = set(), set()
    for row in rows:
        value = identifier(row.get('id'))
        if value in seen:
            repeated.add(value)
        seen.add(value)
    need(not repeated, 'duplicate id: ' + ', '.join(sorted(repeated)))
    return seen


def prepared_candidate(root):
    """The receipt that `prepare` left for exactly these candidate files, or the reason there is none.

    prepare applies the candidate to a copy of the canon, builds it and extracts what it adds and
    replaces. The receipt names the files it saw, so a candidate edited afterwards has to be
    prepared again before review can rely on the lists of elements in it.

    What Python left in the folder after the receipt was written is no edit (canon.DERIVED). It is removed
    before the files are compared."""
    path = Path(root) / PREPARED
    need(path.is_file(), 'the candidate has not been prepared; run commands.prepare and correct the errors it reports')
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
    """Override verdicts by element for settle(trial, settlement_only=True).

    The runner repeats these checks as the canon grows. Give each trial its own
    verdict table and element dictionaries. Trials replace the pairs table when
    adding links and leave existing lists and questions untouched.
    """
    return {**model, 'verdicts': {**model['verdicts'], **verdicts},
            'elements': {name: dict(element) for name, element in model['elements'].items()}}


def settled_apart(model, declaration):
    """The elements as they stand when the proof of one declaration settles nothing.

    A statement that is settled here is settled through proofs that do not rest on that declaration.
    The standings are computed again on a copy of the model in which the declaration is given a proof that
    is not confirmed (trial_model). Only replacements that rely on an existing theorem need this
    independence check."""
    trial = trial_model(model, {declaration: {'element': declaration, 'correct': 'not_confirmed', 'accepted': False}})
    settle(trial, settlement_only=True)
    return trial['elements']


def named_additions(receipt, declaration):
    """The theorems a candidate adds on which the new proof of one declaration rests, in the order they are reached.

    The new proof names them itself, or the proof of an added theorem it rests on names them. What the canon
    already holds is not followed further: its standing says what rests on what (knowledge.settle)."""
    entries, added = receipt['entries'], set(receipt['added'])
    found, pending = {}, deque(proof_premises(entries[declaration], entries))
    while pending:
        name = pending.popleft()
        if name in added and name not in found and entries[name]['kind'] == 'theorem':
            found[name] = None
            pending.extend(proof_premises(entries[name], entries))
    return list(found)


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
    # Another route can still settle the statement in writing even when the only
    # route to formal settlement is being displaced.
    formal_only = carried == {'formal'}
    guarantee = 'formal settlement' if formal_only else 'settlement'
    together = ' formally' if formal_only else ''
    if not carried <= carried_by(model, declaration):
        together += ' only through proofs that this candidate replaces together'
    need(has_proof(entries[declaration]),
         f'{statement} is settled{together}, and the new proof of {declaration} ends in sorry in Lean and has no '
         'written proof in its record. Keep the existing proof or supply a complete Lean proof'
         + ('' if 'formal' in carried else
            ' or a written argument under "## Proof" with its premises named in Lean'))
    apart = None
    for name in [declaration, *named_additions(receipt, declaration)]:
        proof = entries[name]
        names = f'the new proof of {declaration} names'
        if name != declaration:
            names = f'the new proof of {declaration} rests on {name}, a theorem this candidate adds. Its proof uses'
            need(has_proof(proof),
                 f'{statement} is settled{together}, and the new proof of {declaration} rests on {name}, which this '
                 f'candidate adds without a proof. Preserving {guarantee} requires a proof of {name}. '
                 f'Supply one or keep the existing proof of {declaration}')
        for used in proof_premises(proof, ChainMap(entries, elements)):
            if used not in elements or elements[used]['kind'] != 'theorem':
                continue
            target = elements[elements[used]['statement_of']]
            need(target['statement_settled'],
                 f'{statement} is settled{together}, and {names} {used}, which is not settled. '
                 f'To preserve {guarantee}, use premises already settled without the proof of {declaration} '
                 'or offer a separate proof under a new name with "proves" in its record')
            # A named statement that is settled through the replaced proof alone would wait for the new proof,
            # and the new proof for it: neither would be settled, and the statement would not be either.
            if apart is None:
                apart = settled_apart(model, declaration)
            need(apart[target['name']]['statement_settled'],
                 f'{statement} is settled{together}, and {names} {used}, which is settled only through the proof '
                 f'of {declaration} that this candidate replaces. This would make the argument circular. '
                 f'Look for an independent proof of {target["name"]} or keep the existing proof in place')


def unsettled_after(model, receipt, records, replaced, rows=None):
    """Return the settled statements that would lose settlement under the combined replacements.

    Changing a `proves` link can also affect a statement whose proof still names the same declaration.
    That name can now refer to a statement with different support.

    stays_settled asks of one replaced proof at a time, with every other proof as the canon has it. Three
    things pass it and leave a statement unsettled once the candidate is published. Two new proofs each name
    the other's statement, which the other's old proof still settles while one of them is asked. Both proofs
    of one statement come to name a statement that is settled only through it, which the other old proof
    still settles while one of them is asked. And a statement has a second proof that rests on the first:
    carried_by counts the second as keeping the statement settled, so nothing is asked of a replacement of
    the first.

    So the standings are computed on the research as the candidate leaves it (trial_model, knowledge.settle).
    Include every selected replacement whose declaration still exists and every addition. A theorem
    whose record says `proves` can supply an independent proof of a statement whose other proofs
    would depend on one another.
    `records` are the candidate's, by name path (canon.candidate_records); the receipt of `prepare` does not
    hold `proves`. `rows` are the elements of an assessment, and the new and the added proofs have its
    verdicts. Without `rows` each of them counts as confirmed and accepted, which is all that can be asked
    of a peer's candidate before its review.

    Compare settlement before and after replacing proofs of settled statements. Both trials include
    additions and replacements for open statements. They can supply a missing premise or expose a
    conflict independently of the proofs being displaced. As with additions, a newly proposed
    refutation is left to the conflict calculation at publication."""
    elements = model['elements']
    current = {name: elements[name]['statement_of'] for name in replaced
               if elements.get(name, {}).get('statement_of')}
    held = {name: statement for name, statement in current.items() if elements[statement]['statement_settled']}
    if not held:
        return []
    given = {row['element']: row for row in rows or []}

    def after(put):
        trial = trial_model(model, {name: given[name] if rows is not None else
                                    {'element': name, 'correct': 'confirmed', 'accepted': True}
                                    for name in [*put, *receipt['added']]})
        # Collect the links Lean confirmed during candidate preparation (canon.check_applied).
        links = {}
        for name in put:
            entry = receipt['entries'][name]
            trial['elements'][name].update(lean_proof=entry['lean_proof'], written_proof=entry['written_proof'],
                                           uses=entry['uses'], axioms=entry['axioms'])
            # A replacement without a record retains the current link. A supplied record replaces it in full.
            record = records.get(name_path(name))
            if record is not None:
                proves = record['meta'].get('proves')
                trial['elements'][name]['proves'] = proves
                if proves:
                    links[f'same|{name}|{proves}'] = True
        for name in receipt['added']:
            proves = records[name_path(name)]['meta'].get('proves')
            # The keys of an element of the model that the receipt does not give (knowledge.new_model) are set as
            # for an element whose record says nothing; the computation reads none of them for what is settled.
            trial['elements'][name] = {'name': name, 'module': '', 'library': [], 'weight': 'step', 'short': '',
                                       'description': '', 'proves': proves, 'refutes': None, 'source': None,
                                       'approaches': [], 'concerns': [], 'findings': [], **receipt['entries'][name]}
            if proves:
                links[f'same|{name}|{proves}'] = True
        if links:
            trial['pairs'] = {**trial['pairs'], **links}
        settle(trial, settlement_only=True)
        return trial['elements']

    without, under = after(current.keys() - held.keys()), after(current)
    # A declaration may now be an alternative itself. Read settlement at the statement it represents.
    affected = set(held.values())
    if any(under[name]['statement_of'] != original for name, original in held.items()):
        affected.update(name for name, element in elements.items() if element['statement_settled'])
    lost = []
    for statement in sorted(affected):
        before = without[statement]
        after_change = under[under[statement]['statement_of']]
        if before['statement_settled'] and not after_change['statement_settled']:
            lost.append(statement)
        elif elements[statement]['statement_formal'] and before['statement_formal']:
            need(after_change['statement_formal'],
                 f'The proposed replacements would lose formal settlement of {statement}. '
                 'Check which declaration still proves it and whether its record retains the link. '
                 'Keep the existing formal proof in place if necessary')
    return lost


def change_check(root, model, owner):
    """A peer's candidate change: its manifest, its files, and what a machine can decide about them.

    Any peer can propose to replace the proof of a declaration, whatever its task's description of its work
    names: review decides whether the new proof takes the place of the one the canon has. What a machine
    decides is checked here and where the candidate is prepared and published (canon.check_applied,
    canon.apply_lean): a statement that stays as it is, a settlement that the replacement keeps, and a proof
    that no other publication replaced in between."""
    try:
        change, records, _ = load_candidate(root)
    except CanonError as exc:
        raise Invalid(str(exc)) from None
    for key in ('title', 'description'):
        text(change.get(key), f'"{key}" in change.json')  # An organizer gives these in organization.json.
    receipt = prepared_candidate(root)
    known = set(model['elements']) | set(receipt['added'])
    faults = relationship_errors(model, records, receipt['added'], receipt['replaced'])
    need(not faults, '; '.join(faults))
    for item in change['replace']:
        statement = model['elements'].get(item['declaration'], {}).get('statement_of')
        if statement and model['elements'][statement]['statement_settled']:
            stays_settled(model, receipt, item['declaration'], [other['declaration'] for other in change['replace']])
    # The new proofs taken together, each proof the candidate brings counted as accepted (unsettled_after).
    lost = unsettled_after(model, receipt, records, [item['declaration'] for item in change['replace']])
    need(not lost,
         f"{', '.join(lost)} would no longer be settled with the new proofs of this candidate in place, "
         'even if review accepted every proposed proof. Check the replacements together. A remaining '
         'proof can rely on the very argument you would remove. Keep independent support in place or '
         'offer another proof under a new name with "proves" in its record')
    paths = {name_path(name): name for name in known}
    for relative in change['approaches']:
        folder, _, entry = relative.rpartition('/')
        need(folder in paths, f'approaches/{relative}: the folder must match an element in the canon or the candidate')
        # An entry stands under the statement its approach was aimed at. Under a declaration that is another proof
        # of that statement, the view of the statement does not print it. A declaration that this candidate adds
        # is not in the research yet: its record says which statement it is another proof of, which Lean
        # confirmed when the candidate was prepared (canon.check_applied).
        declared = paths[folder]
        proves = None if declared in model['elements'] else records[folder]['meta'].get('proves')
        statement = model['elements'].get(proves or declared, {}).get('statement_of') or proves
        if statement not in (None, declared):
            raise Invalid(f'approaches/{relative}: {declared} is another proof of {statement}. Put this approach '
                          'entry under the statement it addresses — '
                          f'approaches/{name_path(statement)}/{entry}')
        identifier(entry[:-3])
    accounts = {}
    for relative in change['understanding']:
        need('/' not in relative, f'questions/{relative}: one file per question, named by its ID')
        survivor = canonical_question(model, relative[:-3])
        previous = accounts.setdefault(survivor, relative)
        need(previous == relative, f'questions/{previous} and questions/{relative} now address the same question. '
             f'Combine the accounts in questions/{survivor}.md and reconsider any proposed resolutions')
        qid = relative[:-3]
        need(qid in model['questions'] or qid in model['question_aliases'],
             f'questions/{relative} does not match an existing question ID or alias. For a new question, '
             'give its ID, statement and grounds in change.json. Supply an account only for an existing question')
        need(survivor != ROOT_QUESTION,
             f'questions/{relative}: the account of the problem as a whole is written by the organizer. Explain in the '
             'change description what the organizer should revise and why.')
    questions = array(change['questions'], 'questions')
    proposed = unique(questions)
    prefix = identifier(owner) + '-'
    need(all(q.startswith(prefix) and len(q) > len(prefix) for q in proposed),
         'Each new question ID needs a nonempty label after your peer session prefix — ' + prefix)
    need(len({qid.casefold() for qid in proposed}) == len(proposed),
         'Question IDs must be distinct even when capitalization is ignored.')
    reserved = taken_question_ids(model)
    taken = sorted(qid for qid in proposed if qid.casefold() in reserved)
    need(not taken, 'question proposal ID already names a question or a question alias: ' + ', '.join(taken))
    for question in questions:
        need(set(question) == {'id', 'statement', 'grounds'},
             'Give each question proposal exactly three fields — "id", "statement" and "grounds"')
        text(question.get('statement'), 'question.statement')
        text(question.get('grounds'), 'question.grounds')
    resolutions = array(change['resolutions'], 'resolutions')
    unique(resolutions)
    for resolution in resolutions:
        target = resolution.get('question')
        need(target in model['questions'] or target in model['question_aliases'],
             f"resolution {resolution['id']}: \"question\" must name an existing question, and {target!r} names none")
        survivor = canonical_question(model, target)
        need(survivor != ROOT_QUESTION,
             'Only formal settlement of the root or its negation resolves question q0. Remove the proposed resolution.')
        need(survivor in accounts,
             f'Include the account that answers {target} in questions/{target}.md. Check the current ID after a merge.')
    need(not change['retire'], 'only the organizer retires an alternative proof')
    return change, receipt


def versions_check(versions, label, model, proposed, actions=()):
    history = model['proof_versions']
    for name, version in versions.items():
        if version == 'statement':
            need(name not in actions and (name in model['elements'] or name in proposed),
                 f'{name}: use "statement" for a concern about the claim itself. '
                 'To change a proof verdict, give its version separately.')
        elif version == 'candidate':
            need(name in proposed,
                 f'{label}.proof_versions names no proposed proof of {name}. Use "candidate" only for an '
                 'addition or replacement in the frozen candidate you reviewed')
        else:
            # Check history, not just the current number. A replacement may already have arrived.
            # Never accept an arbitrary number that could match a publication still in the queue.
            available = history.get(name, [0] if name in model['elements'] else [])
            need(type(version) is int and version in available,
                 f'{label}.proof_versions has no published version {version!r} for {name}. Check the '
                 'argument against its record and Lean source. Use the integer proof version from the '
                 'view of the proof you examined, or "candidate" for a proposed proof')


def concerns_check(values, model, proposed=()):
    unique(array(values, 'concerns'))
    for concern in values:
        text(concern.get('reason'), 'concern.reason')
        text(concern.get('evidence'), 'concern.evidence')
        versions = concern.get('proof_versions')
        need(isinstance(versions, dict) and bool(versions),
             'concern.proof_versions must identify each statement or proof you question')
        for name in versions:
            need(name in model['elements'] or name in proposed or name in model['proof_versions'],
                 'concern targets an unknown element: ' + str(name))
        versions_check(versions, 'concern', model, proposed)


def findings_check(values, model, proposed=()):
    # A legitimate read can predate retirement. Such a finding stays in the assessment
    # under the retired name and cannot change the verdict under its new name.
    history = model['proof_versions']
    for finding in array(values, 'findings'):
        need(finding.get('status') in ('cleared', 'confirmed', 'undetermined'),
             'finding.status is one of cleared, confirmed, undetermined. Use confirmed when you establish a defect '
             'and cleared when you rule out the suspected defect. Use undetermined if you could not '
             'complete the check. Specify any change to the verdict separately')
        text(finding.get('reason'), 'finding.reason')
        for cid in array(finding.get('concerns'), 'finding.concerns'):
            need(cid in model['concerns'],
                 f'finding.concerns names {cid!r}, which does not identify a published concern. Use the full '
                 '"<publication ID>/<id>" from the element view or frontier. A concern raised in this '
                 'assessment has no published ID yet')
        targets = set()
        for key in ('invalidates', 'validates'):
            for name in array(finding.get(key, []), key):
                need(isinstance(name, str) and (name in model['elements'] or name in history or name in proposed),
                     'finding targets an unknown element: ' + str(name))
                targets.add(name)
        # Review's second judgment of the proofs whose confirmation the finding establishes (knowledge.apply_findings).
        need('accepted' not in finding or (type(finding['accepted']) is bool and bool(finding.get('validates'))),
             'finding.accepted is Boolean and requires a nonempty "validates" list. It applies to every proof in '
             'that list. Use separate findings for different acceptance decisions')
        versions = finding.get('proof_versions', {})
        related = [set(model['concerns'][cid]['targets']) for cid in finding['concerns']]
        need(isinstance(versions, dict) and targets <= versions.keys() <= targets.union(*related)
             and all(versions.keys() & names for names in related),
             'finding.proof_versions must give one version for each proof you act on and identify at least '
             'one target for each concern answered. Use separate findings for a statement and its proof '
             'or for different proof versions under one name')
        versions_check(versions, 'finding', model, proposed, targets)
        for cid in finding['concerns']:
            concern = model['concerns'][cid]
            scopes = {(name, statement) for _, name, statement in concern_targets(concern)}
            for name in versions.keys() & set(concern['targets']):
                need((name, versions[name] == 'statement') in scopes,
                     f'Answer {cid} for {name} at the same scope as the concern. '
                     'Use "statement" for the claim itself and a proof version for an argument.')
        reopens = finding.get('reopens', {})
        need(isinstance(reopens, dict), 'reopens maps each question ID to all the resolution IDs you examined')
        for qid, ids in reopens.items():
            need(qid in model['questions'] or qid in model['question_aliases'],
                 'finding reopens an unknown question: ' + str(qid))
            current = model['questions'][canonical_question(model, qid)]['resolutions']
            need(current and all(isinstance(rid, str) for rid in array(ids, 'reopens.' + qid))
                 and sorted(ids) == sorted(current),
                 f'Check all current resolutions of {qid} before reopening it: {", ".join(current) or "none"}. '
                 'Use withdraws to withdraw just one answer.')
        for rid in array(finding.get('withdraws', []), 'withdraws'):
            need(any(rid in q['resolutions'] for qid, q in model['questions'].items()
                     if qid not in model['question_aliases']),
                 f'finding withdraws an unknown or inactive resolution: {rid}')


def answers_check(assessment, task, model):
    """Only the concerns assigned at dispatch require answers. A concurrent publication may add others."""
    candidate = task['kind'] == 'candidate'
    if candidate and not assessment['publish']:
        return
    declined = {row['element'] for row in assessment.get('elements', []) if row.get('replaces') is False}
    for cid, targets in task.get('concern_targets', {}).items():
        concern = model['concerns'][cid]
        for key, name, statement in concern_targets(concern):
            if name not in targets or concern['by_target'][key] == 'cleared':
                continue
            if candidate and (statement or name in declined):
                continue
            version = 'statement' if statement else 'candidate' if candidate else proof_version(model, name)
            if version is None:
                continue
            need(any(cid in f['concerns'] and f.get('proof_versions', {}).get(name) == version
                     for f in assessment.get('findings', [])),
                 f'Address {cid} for {name} in a finding with proof version {version}. '
                 'If you cannot resolve the doubt, report undetermined and explain what remains to check.')


def audit_formal(instance, session, check, candidate_tree):
    """Review's own compile of the candidate: a finished build of this session whose targets were compiled afresh.

    The build is the one `commands.verify` made, which the last check below confirms, and the targets of that
    build are the modules the candidate changes on the canon as it stands, with the extraction. The modules
    named in the peer's receipt are not looked for: a rearrangement published after the candidate was prepared
    can have moved a declaration it replaces into another module, and the candidate still applies there."""
    need(isinstance(check, dict), 'confirming a proof that is complete in Lean needs formal_check. '
         'Run commands.verify in this session and include the successful build ID in formal_check.build')
    build = text(check.get('build'), 'formal_check.build')
    need(BUILD_ID.fullmatch(build), 'formal_check.build is the ID of the build that commands.verify reported')
    record = job_record(Paths(instance), build)
    if record and record['status'] == 'duplicate':
        record = job_record(Paths(instance), record['duplicate_of'])
    need(record and record['status'] == 'finished' and record['session'] == session,
         'formal check must be a finished build of this reviewing session. Run commands.verify here '
         'even if the peer or an earlier reviewer has already compiled the candidate')
    modules = record['modules']
    need(all(m['status'] == 'cached' or (m['status'] == 'finished' and m.get('exit_code') == 0) for m in modules.values()),
         'the review build did not compile successfully. Check the status and diagnostics for each module. '
         'A failed build alone does not show that the argument is wrong')
    for module in record['targets']:
        need(modules.get(module, {}).get('job') and modules[module]['status'] == 'finished',
             'This review must compile the changed modules with commands.verify. The build named in '
             f'formal_check does not show a fresh compile of {module}. Check the build ID and module status.')
    outcome = Path(instance) / 'sessions' / session / 'work/verify/outcome.json'
    verified = read_json(outcome) if outcome.is_file() else {}
    need(verified.get('build') == record['id'] and verified.get('ok') is True,
         'formal_check.build is not the build of the last successful commands.verify recorded in this session. '
         'Check "ok" and "build" in work/verify/outcome.json and resolve any failure before using the result')
    need(candidate_tree and verified.get('tree') == candidate_tree,
         'The verification does not match the frozen candidate. Run commands.verify on the assigned files '
         'and recheck the proofs and reported axioms before confirming them.')


def assessment_check(data, root, candidate, model, instance, sid):
    need(type(data.get('publish')) is bool, 'publish must be Boolean')
    text(data.get('reason'), 'assessment.reason')
    text(data.get('contribution'), 'assessment.contribution')
    file(root, data.get('feedback'), 'assessment.feedback')
    try:
        change, records, _ = load_candidate(candidate)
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
                     f"{row['element']} has no proof in the canon yet, so its first proof enters with your verdict "
                     'if installed. Omit "replaces" or set it to true. A proof under another name is separate')
            else:
                # An organizer may have retired the target since preparation. The reviewer still
                # judges the frozen proposal. Publication checks whether it can be installed.
                need(type(row.get('replaces')) is bool,
                     (f"{row['element']} already has a proof in the canon; say with \"replaces\" whether to use "
                      'the proposed proof (true) or keep the current one (false). Check the record for a written proof'
                      if row['element'] in model['elements'] else
                      f"{row['element']} is no longer in the canon. Check where its proof moved. "
                      'Give "replaces" for the name in the frozen proposal. Use false to decline it or true '
                      'to select it. A selected replacement goes to reconciliation if the name is still absent at publication.'))
                # A statement that is settled through this proof alone stays settled only under an accepted proof
                # that rests on settled statements (unaccepted). The theorems of this candidate on which the new
                # proof rests (named_additions) have their verdicts from this assessment and from no other, and the
                # check of the peer's candidate found what their proofs name of the canon settled (stays_settled).
                # The proofs that this assessment puts in place go out together (carried_by).
                withheld = unaccepted(model, receipt, rows, row['element'],
                                      [r['element'] for r in rows if r.get('replaces') is True]) if row['replaces'] else []
                need(row['element'] not in withheld,
                     f"{row['element']}: this replacement must preserve settlement. Only a confirmed, accepted "
                     'proof can do that. Keep your verdict and set "replaces": false. The current proof may be '
                     'needed for formal settlement even when a written proof would still settle the statement')
                if withheld:
                    raise Invalid(
                        f"{row['element']}: this replacement depends on {withheld[0]}, a theorem added by the "
                        'candidate. This replacement must preserve settlement, including formal settlement '
                        'where applicable. The supporting theorem must therefore be confirmed and accepted too. '
                        'Keep your verdict on that theorem and set "replaces": false for the replacement')
        else:
            need(row.get('replaces') is None,
                 f"{row['element']} is added by the candidate. Use \"replaces\" only for a proof that would take "
                 'the place of an existing proof. Omit "replaces" even if the addition proves an existing statement.')
        formal = formal or (proved and entry['lean_proof'] == 'complete' and row['correct'] == 'confirmed')
    # The proofs this assessment puts in place, taken together under its verdicts (unsettled_after). A statement
    # that would be unsettled under any verdicts is left to the runner, as the conditions of stays_settled are:
    # the research changed after the peer's check, and the runner asks again when it applies the candidate
    # (Runner.advance_build).
    put = [row['element'] for row in rows if row['element'] in receipt['replaced'] and row.get('replaces') is not False]
    lost = unsettled_after(model, receipt, records, put, rows)
    lost = sorted(set(lost) - set(unsettled_after(model, receipt, records, put))) if lost else []
    need(not lost,
         f"{', '.join(lost)} would no longer be settled under the verdicts of this assessment. "
         'The selected replacements leave no accepted proof with settled premises. Keep your judgments '
         'of the proofs and set "replaces": false where needed to preserve a supporting argument')
    findings_check(data.get('findings', []), model, judged)
    confirmed_in_findings = any(
        finding['proof_versions'][name] == 'candidate'
        and is_statement(receipt['entries'][name])
        and receipt['entries'][name]['lean_proof'] == 'complete'
        for finding in data.get('findings', []) for name in finding.get('validates', []))
    if formal or confirmed_in_findings:
        audit_formal(instance, sid, data.get('formal_check'), receipt.get('tree'))
    if data['publish']:
        entry_reviews_check(data.get('entry_reviews'), change)
    questions = {q['id'] for q in change['questions']}
    verdicts = {}
    for row in array(data.get('questions', []), 'assessment.questions'):
        need(row.get('proposal') in questions,
             f"\"questions\" judges {row.get('proposal')!r}, which the candidate does not propose. "
             'Proposed question IDs — ' + (', '.join(sorted(questions)) or 'none'))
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
         '"questions" needs one entry per proposed question. Missing judgments — '
         + ', '.join(sorted(questions - set(verdicts))))
    resolutions = {r['id'] for r in change['resolutions']}
    resolved = {}
    for row in array(data.get('resolutions', []), 'assessment.resolutions'):
        need(row.get('proposal') in resolutions,
             f"\"resolutions\" judges {row.get('proposal')!r}, which the candidate does not propose. "
             'Proposed resolution IDs — ' + (', '.join(sorted(resolutions)) or 'none'))
        need(row['proposal'] not in resolved, f"\"resolutions\" judges the proposal {row['proposal']} twice")
        need(type(row.get('resolved')) is bool, f"resolution {row['proposal']}: resolved must be Boolean")
        text(row.get('reason'), f"resolution {row['proposal']}: reason")
        resolved[row['proposal']] = row['resolved']
    need(set(resolved) == resolutions,
         '"resolutions" needs one entry per proposed resolution. Missing judgments — '
         + ', '.join(sorted(resolutions - set(resolved))))
    known = set(model['elements']) | set(receipt['added'])
    concerns_check(data.get('concerns', []), model, judged)
    # A report names a description of the canon or one that the candidate brings: the line of a module the
    # candidate adds is the one this review was asked to judge, and the folders such a module opens come
    # with it, as the elements a report may name hold those the candidate adds.
    index_reports_check(data, set(model['modules']) | {relative[:-len('.lean')].replace('/', '.')
                                                        for relative in change['modules']},
                        known, 'of the canon or of this candidate')
    if not data['publish']:
        need(not any(v == 'admitted' for v in verdicts.values()) and not any(resolved.values())
             and not data.get('concerns') and not data.get('findings'),
             'With "publish": false, decline each proposed question or return it for revision, give each '
             'resolution "resolved": false and leave "concerns" and "findings" empty. You can still report '
             'index problems and request a repair')
    for path in Path(root).iterdir():
        need(path.name.casefold() not in ('change.json', 'applied.json', 'provenance.json', 'verify.json',
                                         'index_reports.json'),
             'The runner reserves change.json, applied.json, provenance.json, verify.json and index_reports.json '
             'for publication. '
             'Rename any file or folder with one of these names at the top level of output/ and update '
             'any references to it in assessment.json')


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
         'entry_reviews: an object required. '
         + ('Use each listed path as a key. Give the full commentary you want readers to see. '
            'A null value removes any earlier comments. Paths: ' + ', '.join(texts)
            if texts else 'This candidate has no approach entries or question accounts. Omit the field or use {}'))
    unknown = sorted(set(reviews) - set(texts))
    need(not unknown, f"entry_reviews names {', '.join(unknown)}, outside the set of approach entries and question accounts "
                      'in this candidate. Valid paths — '
                      + (', '.join(texts) or 'none'))
    missing = [key for key in texts if key not in reviews]
    need(not missing, f"entry_reviews is missing a judgment for {', '.join(missing)}. Supply commentary for each missing "
                      'path. Use null only if readers no longer need any comment, including earlier ones')
    for key, value in reviews.items():
        need(value is None or (isinstance(value, str) and bool(value.strip())),
             f'entry_reviews: {key} must have nonempty text or null. Use null only if readers no longer need '
             'commentary, including any earlier comments.')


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
    findings_check(data.get('findings'), model)
    concerns_check(data.get('concerns', []), model)
    # A comprehensive review assesses no candidate, so its reports name descriptions and elements of the canon.
    # They are published with the assessment and listed as those of a change are (knowledge.assessment_event).
    index_reports_check(data, set(model['modules']), set(model['elements']), 'of the canon')


def retirement_check(model, *items):
    """Check all transfers against the same canon, both at submission and at publication.

    A retirement moves an existing alternative intact. At the level of statements
    its premises and verdict already count, and references to it still need the
    same statement. What disappears is the proof formerly at each destination.
    Remove that support everywhere at once. Two alternatives can each appear to
    settle their statement only because the other's old proof is still in use.

    The checks of Lean sources, records and individual formal declarations belong
    to canon.check_applied. Here we check which routes settle the statements.
    """
    if not items:
        return
    displaced = {}
    for item in items:
        retirement_standing(model, item)
        name = item['into']
        need(name not in displaced, f'Only one alternative can take the place of {name}. '
                                    'Keep the other proofs under their own names')
        displaced[name] = {'element': name, 'correct': 'not_confirmed', 'accepted': False}
    retiring = {item['alternative'] for item in items}
    for name, element in model['elements'].items():
        if name in retiring:
            continue
        for key in ('proves', 'refutes'):
            target = element.get(key)
            need(target not in retiring,
                 f'The record of {name} still names {target} in "{key}". Keep {target} in the canon '
                 'until a peer has updated the link through official review')
    trial = trial_model(model, displaced)
    settle(trial, settlement_only=True)
    for name in displaced:
        before, after = model['elements'][name], trial['elements'][name]
        for flag, guarantee in (('statement_settled', 'settlement'), ('statement_formal', 'formal settlement')):
            need(not before[flag] or after[flag],
                 f'The proposed retirement would lose {guarantee} of {name}. Check all retirements together. '
                 'Follow the premises of the surviving proofs and keep an independent route in place')


def retirement_standing(model, item):
    """Check the rank and direct support of one proposed transfer."""
    need(item['alternative'] != item['into']
         and model['elements'].get(item['alternative'], {}).get('statement_of') == item['into'],
         f"{item['alternative']} is not another proof of {item['into']}")
    need(item['alternative'] != model['root_declaration'],
         f"{item['alternative']} is the original root declaration in instance.json. "
         "Keep it in the library even if its record identifies it as another proof.")
    moving, leaving = model['elements'][item['alternative']], model['elements'][item['into']]
    rank = lambda e: (('no_proof', 'not_confirmed', 'held', 'accepted').index(e['standing']),
                      e['lean_proof'] == 'complete')
    need(rank(moving) >= rank(leaving),
         f"Moving {item['alternative']} to {item['into']} would displace a proof with higher standing "
         'or replace a complete Lean proof with an incomplete one at the same standing. Keep the current '
         'proof in place')
    # What the statement has through the proof under its own name alone, the alternative's proof does not give it.
    carried = carried_by(model, item['into'])
    need('settled' not in carried,
         f"{item['into']} is settled through the proof under its own name alone. Moving {item['alternative']} "
         'there would remove that support. Keep both declarations until another proof independently '
         'settles the statement')
    need('formal' not in carried,
         f"Only the proof under {item['into']} itself gives formal settlement. Moving {item['alternative']} "
         'there would lose that guarantee. Keep both declarations until another formal proof '
         'independently settles the statement')


def organization_check(data, root, model):
    """An organizer's account of its work, any question merges and an optional change.

    Its change adds theorems proved in Lean from the allowed axioms, among them agreements of two definitions
    or statements and private theorems of the canon made public, or rearranges modules; `retire` names an
    alternative proof whose text now stands under the statement's own name. It also carries descriptions,
    bibliography entries for the works its texts cite, and the account of the problem as a whole. The
    machine checks of that change are made when it is prepared and again at publication. Which published
    changes the organizer answers for is the runner's record and not part of this output (Runner.make_pack,
    Runner.publish)."""
    for key in ('title', 'description'):
        text(data.get(key), f'"{key}" in organization.json')
    # Older guides asked organizers to supply batch and reread. Neither controls the assignment.
    unknown = set(data) - {'title', 'description', 'batch', 'reread', 'merge_questions', 'delete', 'description_revision'}
    need(not unknown, 'unknown field in organization.json: ' + ', '.join(sorted(unknown)))
    for merge in array(data.get('merge_questions', []), 'merge_questions'):
        for key in ('from', 'into'):
            need(merge.get(key) in model['questions'],
                 f'question merge needs existing questions: "{key}" is {merge.get(key)!r}, which names no question')
        need(ROOT_QUESTION not in (canonical_question(model, merge['from']), canonical_question(model, merge['into'])),
             'question q0 keeps its identity: it is not merged into another question, and no question is merged into it')
        text(merge.get('reason'), 'question merge reason')
    need(not (Path(root) / 'evidence').exists(),
         'An organizer’s change carries no evidence files. Evidence enters the canon with a peer’s candidate, '
         'whose review reads it. commands.submit gives a peer a folder of work with its report.md. '
         'Move evidence/ out of output/')
    if not (Path(root) / 'change.json').exists():
        held = [name for name in ('lean', 'rewrite', 'replace', 'records', 'questions', 'descriptions',
                                  'bibliography.bib')
                if (Path(root) / name).exists()] + (['"delete" of organization.json'] if data.get('delete') else [])
        need(not held, ', '.join(held) + ': this takes effect only as part of a change. Include change.json '
                       'and run commands.prepare with organization.json in place')
    else:
        try:
            change = load_change(root)
        except CanonError as exc:
            raise Invalid(str(exc)) from None
        prepared_candidate(root)
        need(not change['questions'] and not change['resolutions'] and not change['approaches']
             and set(change['understanding']) <= {ROOT_QUESTION + '.md'},
             'An organizer’s change holds only Lean modules, permitted replacements, records, bibliography entries, '
             'descriptions and the account of '
             f'{ROOT_QUESTION}. Other question accounts, proposed questions, resolutions and approach entries enter '
             'the canon with a peer’s candidate. commands.submit gives a peer a folder of work with its report.md. '
             'To merge equivalent questions, use "merge_questions" in organization.json.')
        # The lines of modules and the descriptions of folders under descriptions/ are part of an organizer's
        # change as well; load_change has read them. A report that a description did not lead to an element is
        # a note for the organizers (canon_index.due_text), written by a peer in descriptions/reports.json of
        # its candidate and by a review in its assessment. The organizer that finds such a description is the
        # one that repairs it, so its change carries no report, and the publication of an organization reads
        # none.
        need(not change['index_reports'],
             'Peers report index problems in descriptions/reports.json. Reviewers use '
             '"index_reports" in assessment.json. As organizer, revise the misleading description '
             'in your change, remove descriptions/reports.json and prepare again.')
        retirement_check(model, *change['retire'])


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
             'assessment.repair_exception is written only by the review of a repair. Remove the field. '
             'For this assignment, output/repairs/report.md requests the ordinary repair')
        need(wanted,
             'assessment.repair_exception explains why another repair is warranted, but output/repairs/ is '
             'missing. To request the repair, write output/repairs/report.md. Otherwise remove the field')
    elif wanted and rounds:
        raise Invalid(
            f'The candidate you review is itself a repair (round {rounds}). To request another, use '
            '"repair_exception" in assessment.json to explain which serious defect remains and why it '
            'warrants another peer and a full review. Otherwise remove output/repairs/ and keep your '
            'observations in the feedback and reasons')


def output_json(output, name):
    """The JSON file in which a review or an organizer writes what it decided, read from its output folder.

    Where the file is not there yet, or is not JSON, the fault says so in words and names the file: the system's
    error text for a missing file holds a path of this machine, and the parser's own sentence names no file."""
    need((output / name).is_file(), f'Missing file in output/ — {name}')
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
        if model is None and role in PRODUCERS and (instance / 'instance.json').exists():
            instance_metadata(instance)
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
            change, _ = change_check(output, model, session.name)
            held = (task.get('question') if task.get('source_role') == 'explore'
                    else (task.get('submission') or {}).get('held_question'))
            if held and held != ROOT_QUESTION:
                question = canonical_question(model, held)
                need(any(canonical_question(model, path[:-3]) == question for path in change['understanding']),
                     f'This exploration still holds {question}. Include the full updated account in '
                     f'questions/{question}.md even if the question remains open. Check the current '
                     'wording and any earlier accounts before preparing the candidate again.')
        elif role == 'review' and task['kind'] == 'candidate':
            candidate = Path(task['candidate'])
            # A script of the candidate that the review ran where it stands left Python's cache beside it, which
            # is no change to the candidate (canon.DERIVED). It is removed here, apart from the files of that
            # kind that the candidate was frozen with, and every file that is then there is compared.
            remove_derived(candidate, task['candidate_hashes'])
            need(tree_hashes(candidate) == task['candidate_hashes'], CANDIDATE_CHANGED)
            assessment = output_json(output, 'assessment.json')
            assessment_check(assessment, output, candidate, model, instance, inp['session'])
            answers_check(assessment, task, model)
        elif role == 'review':
            assessment = output_json(output, 'assessment.json')
            comprehensive_check(assessment, output, model)
            answers_check(assessment, task, model)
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


def overlaps(session):
    """What other publications have changed, since `prepare`, among the items a candidate would replace.

    The comparison is the one the runner makes at publication (canon.publication_conflicts). Made here, while the
    session that prepared the candidate is still at work, it lets the author compare the two versions. It is a
    report and no fault: the author judges what the other version changes for the candidate."""
    session = Path(session)
    inp, output = read_json(session / 'input.json'), session / 'output'
    if inp['role'] not in ('peer', 'organizer') or not (output / 'change.json').is_file():
        return []
    canon = Canon(inp['instance'])
    index = canon.load_index()
    change, records, _ = load_candidate(output)
    # A question merged since then has its account under the question that remains.
    model = replay(inp['instance'], index) if change['understanding'] else None
    return publication_conflicts(canon, change, records, read_json(output / PREPARED), index,
                                 lambda qid: canonical_question(model, qid))


def check_report(session):
    """What `commands.check` prints for a session: whether its output passed, and the faults that were found.

    Where the one fault is that the candidate under review changed, `candidate` names the files that differ
    (candidate_differences), so that the review which runs the command need not compare the folder with the
    identities in its input.json itself. The fault stays the one message by which the session host and the
    runner know it (CANDIDATE_CHANGED), and the files are compared for the list after check_session has
    returned, a second time.

    Where the output of a peer or an organizer passes, `overlaps` lists what other publications have changed
    under its candidate (overlaps). The key is there only where there is something to list."""
    errors = check_session(session)
    report = {'ok': not errors, 'errors': errors}
    if errors == [CANDIDATE_CHANGED]:
        task = read_json(Path(session) / 'input.json')['task']
        report['candidate'] = candidate_differences(task['candidate'], task['candidate_hashes'])
    found = [] if errors else overlaps(session)
    if found:
        report['overlaps'] = found
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path, help='your session folder, containing input.json and output/')
    args = parser.parse_args()
    report = check_report(args.session)
    print(json.dumps(report))
    return int(not report['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
