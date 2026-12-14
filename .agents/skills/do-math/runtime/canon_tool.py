"""What a session runs to read the canon and to prepare a change to it. See ../reference/canon.md.

Reading is deterministic traversal: a command names a starting point and a rule, and returns
everything the rule selects, in an order fixed by the Lean structure, with the count. No command
here starts Lean to read. `prepare` and `verify` build through the instance's Lean broker.
"""
import argparse
import json
from pathlib import Path
import sys

import canon_index
from canon import (BESIDE_CANDIDATE, EXTRACTION, PREPARED, Canon, CanonError, apply_lean, apply_rearrangement,
                   build_outcome, candidate_records, check_applied, check_definition_modules, copy_canon,
                   declaration_text, drop_modules, history_files,
                   load_change, name_path, read_approaches, read_question_account, read_record, remove_derived,
                   required_pairs, sha256_text, split_review, start_build, text_bases, tree_hash, update_index,
                   wait_build, with_importers, with_review, written_base)
from coordination import board
from knowledge import (REMAINS, canonical_question, question_aliases, frontier_lines, frontier_notes, is_statement, line_standing,
                       look_from, question_lines, question_outcome, question_proposal_lines, replay,
                       resolved_question_lines, root_words, status_parts)
from runtime_support import LEAN_DEFAULTS, read_json, write_json
from settings import allowed_axioms


def context(session):
    given, session = session, Path(session).resolve()
    if (session / 'instance.json').is_file():
        # The operator reads the canon with the same commands and gives the instance folder itself.
        return session, {'instance': str(session), 'role': 'operator', 'session': 'operator'}, session
    if not (session / 'input.json').is_file():
        # Another argument stands where the session folder belongs: it was left out, or it does not come first.
        raise CanonError(f'{given} is not a session folder: it holds no input.json. The session folder comes '
                         'directly after the name of the command, and the arguments of the command follow it')
    inp = read_json(session / 'input.json')
    return session, inp, Path(inp['instance'])


def head(element):
    """One line for a view that passes over many elements: what the record says, with where the element stands
    as line_standing gives it."""
    proves = f" · another proof of {element['statement_of']}" if element['statement_of'] not in (None, element['name']) else ''
    state = f" · {line_standing(element)}" if is_statement(element) else ''  # a definition has no proof and no standing
    return f"{element['name']} · {element['kind']} · {element['weight']}{state}{proves} — {element['description']}"


def mentions(canon, question, name):
    """Whether a question, or the understanding written for it, names an element between backticks."""
    mark = '`' + name + '`'
    if mark in question['statement'] or mark in (question['grounds'] or ''):
        return True
    path = canon.questions / (question['id'] + '.md')
    return path.is_file() and mark in path.read_text(encoding='utf-8')


def with_standing(model, names, words=line_standing):
    """Names, each with where it stands in `words`. The words can hold commas, so the names are parted by
    semicolons."""
    return '; '.join(f"{n} ({words(model['elements'][n])})" if n in model['elements'] else n for n in names) or '(none)'


def proof_words(element):
    """What the proof of a declaration does, apart from the other proofs of its statement."""
    return '; '.join(status_parts(element, own=False))


# Review's judgment of a proof in the view of the element: the values of `correct` in assessment.json, and for a
# proof found correct whether review accepted it (reference/review-output.md).
JUDGED = {'confirmed': 'found the proof correct', 'not_confirmed': 'found a gap or an error in the proof',
          'undetermined': 'did not decide whether the proof is correct', 'not_applicable': 'had no proof to judge'}


def lean_text(canon, entry):
    """The Lean text of a declaration, cut from the file of its module at the place its index entry gives.

    The runner puts the modules of a publication into the canon before its index (Runner.install_canon). A
    command that comes between the two holds the index from before the publication, and the places of that
    index are places in the earlier files: what stands there now is another text, or no file at all where the
    publication removed the module, as a rearrangement or a retirement does. The entry carries the identity
    of the text it was taken from, so a text that is not that one is refused and not printed."""
    try:
        text = (canon.lean / entry['file']).read_text(encoding='utf-8').replace('\r\n', '\n')
        found = declaration_text(text, entry['span'])
    except (FileNotFoundError, IndexError):  # the file is gone, or it ends before the place
        found = None
    if found is None or sha256_text(found) != entry['source_sha']:
        raise CanonError(f"the Lean text of {entry['name']} is not where the index places it in "
                         f"canon/lean/{entry['file']}: the modules of a publication are in the canon and its "
                         'index is not yet; run the command again')
    return found


def approach_texts(canon, name, keys):
    """The approach entries `keys` of an element as a view prints them: the file of each, whole, under a heading
    with its key, in the order given.

    Publication writes beneath each entry review's commentary on that entry (canon.apply_written). Where one
    review wrote the same commentary on several entries of one statement, that text is printed under the first
    of them, and each later one says in its place under which entry it stands."""
    texts, first = [], {}
    for key in keys:
        text = (canon.approaches / name_path(name) / (key + '.md')).read_text(encoding='utf-8')
        body, review = split_review(text)
        if review and review in first:
            text = with_review(body, f"Review's assessment is the one printed above under approach {first[review]}.")
        elif review:
            first[review] = key
        texts.append(f'### Approach {key}\n\n' + text)
    return '\n\n'.join(texts)


def tried_on_statement(canon, element):
    """What the view of a declaration that is another proof of a statement says of the approaches tried on that
    statement; None where the declaration is no such proof or the statement carries none.

    The entries stand under the statement's own declaration (reference/records.md), so the view of another
    proof of the statement holds none of them. A derivation of an open statement from a conjecture is such a
    declaration, and a session that read its view alone would take the statement for one on which nothing
    was tried."""
    statement = element['statement_of']
    if statement in (None, element['name']):
        return None
    tried = len(read_approaches(canon, statement))
    return (f"{tried} approach{'' if tried == 1 else 'es'} tried on {statement}, the statement this declaration is "
            f'another proof of: view {statement}') if tried else None


def no_such_element(model, name):
    """The refusal of a name that is no element of the canon, as `view` and `list` give it.

    A declaration that an organizer retired is no element any more, and the research knows into which statement
    it was retired (knowledge.organization_event). Its name still stands in the log of changes, in approach
    entries and in assignments written before the retirement, and a session that comes with it would read the
    bare refusal as "the canon holds nothing of that name". So the refusal names the statement, under whose own
    name the proof was put, and the history of that statement, which holds the record the declaration had."""
    into = next((statement for statement, names in model['retired'].items() if name in names), None)
    return CanonError(f'no such element: {name}' + (
        f'. An organizer retired that declaration into {into}, the statement it was another proof of: its proof '
        f'was put under the name {into} (view {into}), and the record it had is in the history of that statement '
        f'(view {into} --part history)' if into else ''))


def view(instance, model, name, part=None, full=False, loaded_index=None, approach=None):
    """One element as one view: the structure Lean gave, joined by name with what its record says.

    `approach` is a list of keys of approaches tried on the element: the view is then those entries and nothing
    else (approach_texts). It is the command a search gives with an approach it names (search.render)."""
    canon = Canon(instance)
    element = model['elements'].get(name)
    if element is None:
        raise no_such_element(model, name)
    if approach:
        keys = list(dict.fromkeys(approach))
        entries = read_approaches(canon, name)
        missing = [key for key in keys if key not in entries]
        if missing:
            raise CanonError(f"no approach {', '.join(missing)} is recorded on {name}"
                             + (f": its approaches are {', '.join(entries)}" if entries else ''))
        return approach_texts(canon, name, keys)
    record = read_record(canon, name)
    sections = record['sections'] if record else {}
    if loaded_index is None:  # the caller read the index for the model, or it is read here
        loaded_index = canon.load_index()
    index = loaded_index['entries'][name]
    if part == 'source':
        return lean_text(canon, index)
    if part == 'history':
        texts = [p.read_text(encoding='utf-8') for p in history_files(canon, name)]
        # A proof that an organizer retired into this statement stood under a name that is no element any more,
        # so no view of its own prints what the history holds under that name: the record of the declaration,
        # which went there when the declaration was removed (Runner.publish), and what its replaced texts left.
        for alternative in model['retired'].get(name, []):
            held = [p.read_text(encoding='utf-8') for p in history_files(canon, alternative)]
            if held:
                texts += [f'# {alternative}: a proof of this statement that an organizer retired into it. Its '
                          'record and the earlier texts of that declaration follow.', *held]
        return '\n\n'.join(texts) or 'No history.'
    if part == 'approaches':
        entries = read_approaches(canon, name)
        if not entries:
            elsewhere = tried_on_statement(canon, element)
            return f'No approaches recorded under {name}; {elsewhere}' if elsewhere else 'No approaches recorded.'
        return approach_texts(canon, name, entries)
    if part:
        title = part.capitalize()
        return sections.get(title) or f'The record has no "{title}" part.'
    statements = [u for u in element['uses'] if u in model['elements'] and is_statement(model['elements'][u])]
    objects = sorted({u for u in element['uses'] + element['statement_uses']
                      if u in model['elements'] and not is_statement(model['elements'][u])})
    span = index['span']
    lines = [head(element), '',
             f"Lean          {element['statement']}",
             f"source        canon/lean/{index['file']}, lines {span[0]}-{span[2]}"]
    if element['short']:
        lines.append(f"short name    {element['short']}")
    if is_statement(element):
        # Where the statement stands, through any of its proofs, and what the proof of this declaration does. The
        # two differ where the statement has several proofs, and for another proof of a statement.
        statement = model['elements'][element['statement_of']]
        stands = '; '.join(status_parts(statement, True, ''))
        lines.append('statement     ' + (stands if statement is element else f"{statement['name']}: {stands}"))
        lines.append('this proof    ' + '; '.join(status_parts(element, False, '')))
        form = ('complete in Lean; ' + ('formally verified, with everything it rests on, from the allowed axioms'
                                        if element['formal'] else 'not formally verified, since something it rests '
                                        'on is not, or it uses an axiom outside those the instance allows')
                if element['lean_proof'] == 'complete' else
                'written in the record; its Lean proof ends in sorry' if element['written_proof'] else 'none')
        lines.append(f'proof form    {form}')
        # A premise is named as the proof names it, with where its statement stands.
        lines.append('rests on      ' + ('; '.join(
            f"{used} ({line_standing(model['elements'][model['elements'][used]['statement_of']])})"
            for used in statements) or '(none)'))
        if len(element['proofs']) > 1:
            lines.append(f"proofs        {with_standing(model, element['proofs'], proof_words)}")
    else:
        # The body of a definition is what the definition says, so its view carries the Lean text.
        lines += ['', '```lean', lean_text(canon, index), '```', '']
    lines.append(f"objects       {', '.join(objects) or '(none)'}")
    # The first forty, and the number of the rest with the command that lists them. A definition that much of
    # the library speaks of is named by hundreds of proofs, and their names would be most of what the view prints.
    users = element['used_by']
    rest = f" and {len(users) - 40} more (list --used-by {name})" if len(users) > 40 else ''
    lines.append(f"used by       {with_standing(model, users[:40])}{rest}")
    if element['mentioned_by']:
        count = len(element['mentioned_by'])
        lines.append(f"stated with   {canon_index.plural(count, 'statement')} mention{'s' if count == 1 else ''} it "
                     f"(list --about {name})")
    if element['library']:
        # Every name. No command lists the theorems of the imported library that a declaration uses, so a name
        # left out of this line could be read only in the Lean source of the declaration.
        lines.append(f"library       {', '.join(element['library'])}")
    if element['axioms']:
        lines.append(f"axioms        {', '.join(element['axioms'])}")
    verdict = element['verdict']
    if verdict:
        # Acceptance is a judgment of a confirmed proof. While a later review has withdrawn the
        # confirmation, the earlier acceptance is not in force, and the review that withdrew it is named.
        # After a later review the change that brought the proof is named as well: a review that needs the
        # originals of the proof finds them through that change (roles/review.md).
        judged = JUDGED.get(verdict.get('correct'), str(verdict.get('correct')))
        if verdict.get('correct') == 'confirmed':
            judged += (' and accepted it' if verdict.get('accepted') else
                       ' and did not accept it: a simpler or more explanatory proof is sought')
        carried = verdict.get('later_review') or verdict.get('change')
        if verdict.get('later_review') and verdict.get('change'):
            carried += '; the proof came with ' + verdict['change']
        # An organizer's new theorem enters on Lean's check, without an official review.
        if not verdict.get('later_review') and any(item['id'] == carried for item in model['passes']):
            attribution = f"added by the organizer ({carried})"
        else:
            attribution = f"review {judged} ({carried})"
        lines.append(f"verdict       for statement {element['statement_hash']}: {attribution}")
        lines.append(f"              {verdict.get('reason', '')}")
    if is_statement(element) and statement['contested']:
        lines.append('contested     neither side can settle another statement until review resolves the conflict')
    if element['refuted_by']:
        lines.append(f"disproved by  {with_standing(model, element['refuted_by'])}")
    asking = sorted(qid for qid, question in model['questions'].items()
                    if question['canonical'] == qid and mentions(canon, question, name))
    if asking:
        lines.append(f"questions     {', '.join(asking)} (their text names this element)")
    for cid in element['concerns']:
        concern = model['concerns'][cid]
        # The proof the element has now came in after the concern (knowledge.proof_changed).
        earlier = ', raised about an earlier proof' if name in concern['earlier'] else ''
        lines.append(f"concern       {cid} ({concern['status']}{earlier}): {concern['reason']}")
    for number in element['findings']:
        finding = model['findings'][number]
        # The proof the element has now came in after the finding (knowledge.proof_changed).
        earlier = ', about an earlier proof' if name in finding['earlier'] else ''
        lines.append(f"later review  {finding['source']} ({finding['status']}{earlier}): {finding['reason']}")
    # Work that names this element, or a declaration of the statement it carries, bears on it.
    statement = element['statement_of'] or name
    for row in board(instance, model=model):
        if any((model['elements'][n]['statement_of'] or n) == statement or n == name for n in row['elements']):
            # The objective whole, as the board shows it; the investigation is on the board.
            aim = (' '.join(row['work']['objective'].split()) if row['work'] else
                   'formalizing it' if row['element'] else 'no description yet')
            lines.append(f"under way     {row['session'] or row['pipeline']} ({row['role']}, {row['stage']}): {aim}")
    approaches = read_approaches(canon, name)
    for key, entry in approaches.items():
        # The beginning only: the line is one of a list, and `--part approaches` prints every entry whole, which for
        # one statement can be many pages. A text that goes on beyond the line ends there in ` ...`.
        stops = ' '.join(entry['sections']['Where it stops'].split())
        lines.append(f"approach      {key}: {entry['meta']['title']} — stops: "
                     + (stops if len(stops) <= 200 else stops[:200] + ' ...'))
    elsewhere = tried_on_statement(canon, element)
    if elsewhere:
        lines.append('approaches    ' + elsewhere)
    available = [title for title in ('Statement', 'Explanation', 'Proof', 'Literature') if sections.get(title)]
    if full:
        for title in available:
            lines += ['', '## ' + title, '', sections[title]]
        if approaches:
            lines += ['', approach_texts(canon, name, approaches)]
    else:
        # The parts are named as --part takes them, so that a name read off this line can be given to the option.
        parts = ', '.join([title.lower() for title in available] + (['approaches'] if approaches else [])) or 'none'
        one = '; --approach <key> prints one approach entry' if approaches else ''
        lines += ['', f'record parts  {parts} (read one with --part, all with --full; --part source prints the Lean '
                      f'text{one})']
    return '\n'.join(lines)


def listing(model, names, units=False):
    names = [n for n in names if n in model['elements'] and (not units or model['elements'][n]['weight'] == 'unit')]
    return '\n'.join([head(model['elements'][n]) for n in names] + [canon_index.plural(len(names), 'element') + '.'])


def select(model, args):
    elements = model['elements']
    if args.module:
        prefix = args.module
        return sorted(n for n, e in elements.items() if e['module'] == prefix or e['module'].startswith(prefix + '.'))
    for start, key in ((args.uses, 'uses'), (args.used_by, 'used_by')):
        if start:
            # The keys of a dict, in the order in which the elements are reached.
            closure, pending = {}, list(elements[start][key])
            for name in pending:  # which grows while it is gone through
                if name in elements and name not in closure:
                    closure[name] = None
                    if args.deep:
                        pending += elements[name][key]
            return list(closure)
    if args.about:
        return sorted(set(elements[args.about]['mentioned_by']) | set(elements[args.about]['used_by']))
    if args.remaining:
        return [n for n in model['remaining']]
    return sorted(elements)


def question_view(instance, model, qid, history=False):
    canon = Canon(instance)
    if qid not in model['questions'] and qid not in model['question_aliases']:
        raise CanonError('no such question: ' + qid)
    qid = canonical_question(model, qid)
    question = model['questions'][qid]
    lines = [f"{qid} · {question['state']}", '', question['statement'], '']
    if question['grounds']:
        lines += ['Grounds: ' + question['grounds'], '']
    outcome = question_outcome(model, question)
    if outcome:
        lines += [*outcome, '']
    body, review = read_question_account(canon, qid)
    if body or review:
        lines += ['## Understanding so far', '', body.strip(), '']
        if review:
            lines += ['## Review of this account', '', review, '']
    else:
        lines += ['No current account is available for this question.', '']
    # What review and the organizers wrote for the sessions that read this question later (knowledge.new_model).
    for item in model['resolution_verdicts']:
        if canonical_question(model, item['question']) == qid:
            lines += [f"Review of the resolution proposed by change {item['change']} "
                      f"({'accepted' if item['resolved'] else 'not accepted'}): {item['reason'].strip()}", '']
    for item in model['question_merges']:
        if canonical_question(model, item['into']) == qid:
            lines += [f"Question {item['from']} was merged into this one by {item['organization']}: "
                      f"{item['reason'].strip()}", '']
    # A merge moves only the account, leaving earlier files under the former IDs. In a chain processed
    # in reverse order an account can even remain under an alias. It is no longer the current account.
    earlier = []
    for key in [qid, *question_aliases(model, qid)]:
        folder = canon.history / 'questions' / key
        earlier.extend(folder.glob('*.md'))
        if key != qid and (path := canon.questions / (key + '.md')).is_file():
            earlier.append(path)
    if history:
        texts = [f"### {path.relative_to(canon.root).as_posix()}\n\n" + path.read_text(encoding='utf-8')
                 for path in sorted(earlier, key=lambda path: path.name)]
        lines += ['## Earlier texts', '', '\n\n'.join(texts) or 'None.', '']
    elif earlier:
        lines += [canon_index.plural(len(earlier), 'earlier text') + ' of this understanding '
                  'can be read with --history.', '']
    return '\n'.join(lines)


def whole_change(change):
    withheld = change.get('withheld')
    return [f"{change['id']} · revision {change['sequence']} · {change['role']} · {change['title']}",
            *([f"  Question explored: {change['question']}"] if change['question'] else []),
            f"  {change['description']}", f"  Review: {change['contribution']}",
            f"  Added: {', '.join(change['added']) or '(none)'}; proofs replaced: "
            f"{', '.join(change['replaced']) or '(none)'}",
            # What the publication held back because the canon had changed there since the candidate was prepared;
            # the description above is that of the whole candidate.
            *([f"  Not published with this change, because other publications had changed the canon there: "
               + ', '.join([*(f'the new proof of {name}' for name in withheld['replace']), *withheld['texts'],
                            *(f'the resolution {rid}' for rid in withheld['resolutions'])])
               + f"; pipeline {withheld['pipeline']} reconciles it"] if withheld else []), '']


def log(model, last, full=False, name=None):
    """The published changes, each under the organizer's pass that answered for it, with what that organizer wrote
    of its batch; a pass without a batch stands in its turn among them. A change is one line or, with `full`, whole;
    with `name`, that one change is printed whole."""
    if name is not None:
        if name not in model['changes']:
            raise CanonError(f'no published change has the ID {name}')
        return '\n'.join(whole_change(model['changes'][name])).rstrip('\n')
    if last < 1:
        # As a slice, [-0:] is the whole list and a negative number leaves out the oldest changes.
        raise CanonError('--last takes the number of recent changes to print, 1 or more')
    published = sorted(model['changes'].values(), key=lambda c: c['sequence'])
    changes = published[-last:]
    # Said before the first change printed, where the list would otherwise seem to begin: a reader that looks
    # for one change, or for everything published since some revision, has to know that changes came before.
    earlier = len(published) - len(changes)
    lines = [canon_index.plural(earlier, 'earlier change') + ' not printed; '
             f"--last {len(published)} prints every change.", ''] if earlier else []
    covered = {cid: one for one in model['passes'] for cid in one['batch']}
    # The operator can ask for an organizer when no change waits for one. That organizer has no batch.
    alone = [one for one in model['passes']
             if not one['batch'] and (not earlier or one['sequence'] > changes[0]['sequence'])]
    shown = None
    for number, row in enumerate(sorted(changes + alone, key=lambda row: row['sequence'])):
        one = row if 'batch' in row else covered.get(row['id'])
        if number == 0 or one is not shown:
            if lines and lines[-1]:
                lines.append('')
            lines += ([f"Organized at revision {one['sequence']} · {one['title']}", f"  {one['description']}", '']
                      if one else ['No organizer has written of these changes yet', ''])
            shown = one
        if one is not row:
            lines += whole_change(row) if full else [whole_change(row)[0]]
    return '\n'.join(lines).rstrip('\n') or 'No change has been published yet.'


# ----------------------------------------------------------------------------- preparing a change

def entry_info(index, name, written):
    entry = index['entries'][name]
    return {'kind': entry['kind'], 'statement': entry['statement'], 'statement_hash': entry['statement_hash'],
            'lean_proof': entry['lean_proof'], 'written_proof': written, 'uses': entry['uses'],
            'statement_uses': entry['statement_uses'], 'axioms': entry['axioms']}


def module_names(folder):
    """The modules whose files stand under a module root, by name; none when the folder is not there."""
    folder = Path(folder)
    return sorted('.'.join(path.relative_to(folder).with_suffix('').parts)
                  for path in folder.rglob('*.lean') if path.is_file()) if folder.is_dir() else []


def modules_after(candidate, modules, deleted):
    """The names of the modules of the canon as a change leaves it: `modules`, those the canon has, and those whose
    files the candidate carries, a peer's under lean/ and an organizer's also under rewrite/lean/, without
    `deleted`, the modules an organizer's change deletes."""
    candidate = Path(candidate)
    return (set(modules) | set(module_names(candidate / 'lean'))
            | set(module_names(candidate / 'rewrite/lean'))) - set(deleted)


def description_errors(candidate, change, index, role, organization, instance, session):
    """What `prepare` finds wrong with the descriptions of a change; empty when they are in order.

    Asked where `prepare` builds the candidate (build_candidate).
    Every module the change creates has its line. A peer carries the lines of the modules it adds and
    nothing else; an organizer may carry the line of any module and the description of any folder that
    exist after its change. A report of descriptions/reports.json names a folder or module and an element
    of the canon. And every
    description the change carries has passed the blind descent test on the text it has now: a module line
    on one purpose at least and a folder description on three different purposes, as the command
    `descent-test` records them in descriptions/tests.json. That file counts only as the receipt of a test
    that this session, `session`, had taken (canon_index.taken_results). A result that says the reader was
    unavailable stands where a passed one would, and a description with such results only is published as
    untested (canon_index.apply_descriptions).

    Everything here is read from the files of the candidate, the index of the canon and the folder of the
    test, so a candidate that fails is refused before anything is compiled."""
    candidate = Path(candidate)
    described = canon_index.candidate_descriptions(candidate)
    path = canon_index.description_path
    added = module_names(candidate / 'lean')
    created, modules = set(added), modules_after(candidate, index['modules'], organization.get('delete', []))
    if role == 'organizer':
        created |= set(module_names(candidate / 'rewrite/lean')) - set(index['modules'])
    errors = [f"the module {name} has no line; write {path('module', name)}, one paragraph that says what the "
              'module holds, and take the blind descent test on it'
              for name in sorted(created) if name not in described['modules']]
    if role == 'organizer':
        existing = {'module': modules, 'folder': set(canon_index.folders_of(modules))}
        errors += [f'{path(kind, name)} names no {kind} of the canon as it is after this change'
                   for kind, key in canon_index.KINDS.items() for name in sorted(described[key])
                   if name not in existing[kind]]
    else:
        errors += [f"{path('module', name)} is the line of a module this candidate does not add; a peer writes the "
                   'line of each module it adds, and the lines of the other modules are the organizer\'s to write'
                   for name in sorted(set(described['modules']) - set(added))]
        errors += [f"{path('folder', name)}: the description of a folder is the organizer's to write; remove the file"
                   for name in sorted(described['folders'])]
    known = set(index['modules']) | set(canon_index.folders_of(index['modules']))
    # The reports of the file descriptions/reports.json (canon_index.candidate_reports).
    for report in change['index_reports']:
        if report['description'] not in known:
            errors.append(f'{canon_index.REPORTS} names no folder or module of the canon: ' + report['description'])
        if report['element'] not in index['entries']:
            errors.append(f'{canon_index.REPORTS} names no element of the canon: ' + report['element'])
    results, refused = canon_index.taken_results(candidate, instance, session)
    if refused:
        # Said once, for the file: every description would otherwise be reported as one without a test.
        return errors + [refused]
    for kind, key in canon_index.KINDS.items():
        required = canon_index.TESTS_REQUIRED[kind]
        for name, text in sorted(described[key].items()):
            label = ('the line of the module ' if kind == 'module' else 'the description of the folder ') + name
            taken = canon_index.results_for(results, kind, name, text)
            # Different purposes: one purpose written three times asks the reader one thing.
            purposes = len({result.get('purpose') for result in taken})
            if purposes < required:
                errors.append(f'{label} has taken the blind descent test on '
                              f'{canon_index.plural(purposes, "different purpose")} with the text it has now and needs at least '
                              f'{required}; give it {"a purpose" if required == 1 else str(required) + " different purposes"} '
                              'in descriptions/purposes.json, each as {"target": "' + name + '", "purpose": "..."}, '
                              'and run the canon command descent-test')
            for result in taken:
                if result.get('passed') is not True and not result.get('unavailable'):
                    opened = ', '.join(str(item) for item in result.get('opened') or []) or 'nothing'
                    errors.append(f'{label} did not pass the blind descent test for the purpose '
                                  f'"{result.get("purpose")}": the reader opened {opened}. Rewrite the description '
                                  f'so that it leads a reader with that purpose there, or the purpose if the {kind} '
                                  'does not hold what it asks for, and run descent-test again')
    return errors


def build_candidate(instance, session_id, candidate, folder, expect_mb, timeout, role, fresh=False,
                    descriptions=False):
    """Apply a candidate to a copy of the current canon, build it and say what it adds and replaces.

    Returns None while the build runs, so that the caller can come back for it; the build is kept
    with the candidate's file identity, and is started again only when the candidate changed, the canon
    was published to, the build was made with another extraction than this code's (canon.EXTRACTION), or
    the build ended without compiling.

    With `descriptions`, the descriptions of the change are checked as well (description_errors) and the
    result names them, with the revision of the canon they are prepared against, and, for a change that
    carries a description of a module or folder the canon already has, with the reports now listed against
    the descriptions it carries (`open_reports`). `prepare` asks for that. Review's `verify` does not: nothing
    is asked of the descriptions there, and the result has no such keys. The publication applies a candidate
    itself (Runner.advance_build) and asks for no line either."""
    canon = Canon(instance)
    meta = read_json(Path(instance) / 'instance.json')
    candidate, folder = Path(candidate), Path(folder)
    tree = tree_hash(candidate, skip=BESIDE_CANDIDATE)
    index = canon.load_index()
    result = {'ok': False, 'tree': tree, 'revision': index['revision'], 'build': None, 'errors': [],
              'changed_modules': [], 'added': [], 'replaced': [], 'records': [], 'retired': [], 'entries': {},
              'bases': {}, 'written_bases': {}, 'text_bases': {}}
    organizer = role == 'organizer'
    if organizer and not (candidate / 'organization.json').is_file():
        # Said in words: reading the missing file would answer the session with the system's error text and a path.
        # And said before change.json is read: without this file beside it, load_change takes the change for a
        # peer's and asks change.json for the title and the description, which an organizer gives in this file.
        raise CanonError('organization.json is not in the output folder yet; write it before you prepare the '
                         'change, since its "delete" is part of the change and the receipt is bound to the file')
    try:
        change = load_change(candidate)
    except (CanonError, OSError, ValueError) as exc:
        result['errors'] = [str(exc)]
        return result
    try:
        organization = read_json(candidate / 'organization.json') if organizer else {}
    except ValueError as exc:
        result['errors'] = [f'organization.json is not JSON ({exc})']
        return result
    if not isinstance(organization, dict):
        result['errors'] = ['organization.json is an object']
        return result
    records = candidate_records(candidate, change)
    model = None  # the research, read once where a part of the change asks for it
    if descriptions:
        result['descriptions'] = {'modules': change['module_lines'], 'folders': change['folder_descriptions']}
        if change['module_lines'] or change['folder_descriptions']:
            # The revision of the canon these descriptions are written or confirmed against: the sequence of
            # the latest publication, the number `index` shows. It becomes the revision of each description
            # when the change is published (canon.apply_written). The revision of the result above is that of
            # the Lean library, which a publication without a Lean part leaves as it is, and a report about a
            # description can come with such a publication.
            model = replay(instance, index)
            result['descriptions']['revision'] = model['sequence']
            # A description of a module or folder that the canon already has answers the reports listed
            # against it, from the revision of this preparation on (canon_index.open_reports). This is the
            # moment at which the session has to have those reports, so they are named here: each with
            # whether a description prepared now answers it. A report that the runner kept at this very
            # revision is not answered by this preparation and stays listed. A name that is both a module and
            # a folder has two descriptions, and a report against it stays listed until both have reached it
            # (canon_index.open_reports). So this preparation answers such a report only when it carries
            # both, or when the one it does not carry already stands in the canon at a revision that
            # reaches the report. Whether a name is a module, a folder or both is asked of the canon as this
            # change leaves it, because the list is read from that canon once the change is published: a
            # module that the change gives a module beneath it is then a folder as well, and a name whose
            # module the change deletes is then a folder alone.
            existing = {'modules': set(index['modules']), 'folders': set(canon_index.folders_of(index['modules']))}
            carrying = {'modules': set(change['module_lines']), 'folders': set(change['folder_descriptions'])}
            carried = (carrying['modules'] & existing['modules']) | (carrying['folders'] & existing['folders'])
            if carried:
                summary = canon_index.read_summary(instance)
                left = modules_after(candidate, index['modules'], organization.get('delete', []))
                after = {'modules': left, 'folders': set(canon_index.folders_of(left))}

                def answered(report):
                    name, needs = report['description'], report['needs']
                    return model['sequence'] >= needs and all(
                        name in carrying[key] or (summary[key].get(name) or {}).get('revision', -1) >= needs
                        for key in canon_index.KINDS.values() if name in after[key])

                listed = canon_index.open_reports(model, summary, canon_index.kept_reports(instance))
                result['open_reports'] = [
                    {'description': report['description'], 'element': report['element'], 'purpose': report['purpose'],
                     'from': report['from'], 'answered_at_this_revision': answered(report)}
                    for report in listed if report['description'] in carried]
        refused = description_errors(candidate, change, index, role, organization, instance, session_id)
        if refused:
            # Before the build: a correction changes the files of the candidate, and the build is made again
            # for the changed candidate in any case.
            result['errors'] = refused
            return result
    # Capture the current proofs before waiting for the build. A retirement carries the target's record,
    # but the verdict follows the alternative's proof. Its written argument can change while Lean stays the same.
    proof_names = [item['declaration'] for item in change['replace']]
    if organizer:
        proof_names.extend(item['alternative'] for item in change['retire'])
    written_before = {name: written_base(canon, name) for name in proof_names if name in index['entries']}
    # A merged question's account goes to the surviving question (Runner.join_question_texts).
    if change['understanding'] and model is None:
        model = replay(instance, index)
    texts_before = text_bases(canon, change, lambda qid: canonical_question(model, qid))
    state_path = folder / 'state.json'
    state = read_json(state_path) if state_path.exists() else {}
    lean_root = folder / 'lean'
    touches_lean = bool(change['modules'] or change['replace'] or (candidate / 'rewrite').is_dir()
                        or organization.get('delete'))
    new_index = index
    if touches_lean:
        kept = (state.get('tree') == tree and state.get('revision') == index['revision']
                and state.get('fresh') == fresh and state.get('extraction') == EXTRACTION)
        if kept:
            # A build is kept while it runs, once it has compiled, and where Lean rejected a module of it: the same
            # files would be rejected again, so the same command, run again after it returned with exit code 124,
            # gives that outcome and builds nothing. A build in which Lean gave no verdict on any module is not
            # kept. A compile can end for a reason that is not in the candidate's files: the system ended Lean, the
            # broker refused or lost the compile, the build was cancelled. The same command, run again, then has
            # to build again. Lean's verdict is an exit code from 1 up to 2**31 - 1 (canon.ended_early).
            ended = build_outcome(instance, state['build'])
            kept = ended is None or ended['ok'] or any(
                error['status'] == 'finished' and error.get('exit_code') is not None
                and 0 < error['exit_code'] < 2 ** 31 for error in ended['errors'])
        if not kept:
            folder.mkdir(parents=True, exist_ok=True)
            # The saved state says from which candidate and which canon the files under lean_root were made. It
            # is removed before they are made again: a run that ends before it has saved a build of its own, as
            # one does whose candidate cannot be applied, must leave no state that a later run would keep.
            state_path.unlink(missing_ok=True)
            copy_canon(instance, lean_root, index['revision'])
            try:
                changed = apply_lean(lean_root, candidate, change, index, library=meta['library'])
                removed = []
                if organizer:
                    written, removed = apply_rearrangement(lean_root, candidate, organization.get('delete', []))
                    changed = sorted(set(changed) | set(written))
                # Before anything is compiled: no build makes a changed definition module acceptable.
                check_definition_modules(instance, lean_root, [*changed, *removed])
            except (CanonError, OSError) as exc:
                result['errors'] = [str(exc)]
                return result
            # A module that imports a changed one is compiled in a new environment, so its index is taken again too.
            extracted = with_importers(lean_root, meta['library'], changed)
            build = start_build(instance, lean_root, meta['library'], session_id, expect_mb, extracted,
                                required_pairs(records), fresh=fresh, targets=changed if fresh else None,
                                index=index)
            state = {'tree': tree, 'revision': index['revision'], 'fresh': fresh, 'build': build,
                     'changed': changed, 'extracted': extracted, 'removed': removed, 'extraction': EXTRACTION}
            write_json(state_path, state)
        outcome = wait_build(instance, state['build'], timeout)
        if outcome is None:
            return None
        result.update(build=outcome['build'], changed_modules=state['changed'])
        if not outcome['ok']:
            result['errors'] = [f"{e['module'] or 'build'}: {e['status']}"
                                + (f" (exit code {e['exit_code']})" if e.get('exit_code') is not None else '')
                                + (f": {e['reason']}" if e.get('reason') else '')
                                + ('\n' + e['output'] if e.get('output') else '') for e in outcome['errors']]
            return result
        new_index = update_index(drop_modules(index, state['removed']), outcome['rows'], outcome['pairs'],
                                 lean_root, index['revision'], state['extracted'])
    # An organizer's change is compared with the text of the canon whose index was read above
    # (canon.organizer_text_errors).
    checked = check_applied(index, new_index, change, records, lambda name: read_record(canon, name),
                            allowed_axioms(instance), organizer=organizer,
                            sources=(canon.lean, lean_root) if touches_lean else None)
    paths = {name_path(name): name for name in new_index['entries']}
    by_name = {paths[path]: record for path, record in records.items() if path in paths}

    def written(name):
        record = by_name.get(name) or read_record(canon, name)
        return bool(record and record['sections'].get('Proof'))

    # A retirement displaces the destination's Lean proof even when only a module rewrite changes it.
    lean_names = checked['replaced'] + [item['into'] for item in checked['retired']]
    result.update(ok=not checked['errors'], errors=checked['errors'], added=checked['added'],
                  replaced=checked['replaced'], records=checked['records'], retired=checked['retired'],
                  entries={name: entry_info(new_index, name, written(name))
                           for name in checked['added'] + checked['replaced'] if name in new_index['entries']},
                  bases={name: index['entries'][name]['source_sha'] for name in lean_names
                         if name in index['entries']},
                  written_bases=written_before,
                  text_bases=texts_before)
    return result


def report(result):
    """Print the summary of a result of build_candidate for the session and give the exit code: 124 while the
    build runs, 0 for a candidate in order, 1 otherwise.

    The summary holds `ok`, `build`, `added`, `replaced`, `records` and `errors` as the result has them and,
    under `axioms`, the axioms of each theorem the candidate adds or whose proof it replaces. For a candidate
    in order it holds `replaced_texts`: the approach entries and understanding texts of the candidate, by their
    paths in it, at whose places the canon held a text when the result was made (canon.text_bases). The
    receipt ties the candidate to those texts, and the publication puts the candidate's texts over them
    (canon.publication_conflicts, canon.apply_written). A peer that wrote such a text as a new entry, or as the first
    text of a question, sees in this list that another publication filled the place after the peer read it,
    which no other line of the summary shows. A record is left out, since its place follows from the name of
    its declaration. A result that ended before its check holds no such places, and an empty list would then
    read as a candidate that replaces no text, so the key is there only with `ok`."""
    if result is None:
        print(json.dumps({'waiting': True, 'hint': 'the build continues; run the same command again'}))
        return 124
    summary = {key: result[key] for key in ('ok', 'build', 'added', 'replaced', 'records', 'errors')}
    summary['axioms'] = {name: info['axioms'] for name, info in result['entries'].items() if info['kind'] == 'theorem'}
    if result['ok']:
        summary['replaced_texts'] = sorted(path for path, held in result['text_bases'].items()
                                           if held is not None and not path.startswith('records/'))
    if 'open_reports' in result:
        # Only for a change that carries a description of a module or folder the canon already has
        # (build_candidate).
        summary['open_reports'] = result['open_reports']
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0 if result['ok'] else 1


def prepare(session, expect_mb, timeout):
    """A peer's or organizer's own check of its candidate before it ends: output/prepared.json.

    What Python left in the output folder is removed first (canon.DERIVED), so that the receipt is for the
    candidate's own files and the candidate is frozen without it."""
    session, inp, instance = context(session)
    if inp['role'] not in ('peer', 'organizer'):
        raise CanonError('prepare is for the session that writes a change: a peer or an organizer; '
                         'a producing session builds its working Lean files through commands.lean')
    remove_derived(session / 'output')
    result = build_candidate(instance, inp['session'], session / 'output', session / 'work/prepare',
                             expect_mb, timeout, inp['role'], descriptions=True)
    if result is not None:
        write_json(session / 'output' / PREPARED, result)
    return report(result)


def verify(session, expect_mb, timeout):
    """Review's own compile of the frozen candidate on the current canon: work/verify/outcome.json."""
    session, inp, instance = context(session)
    if inp['role'] != 'review' or inp['task'].get('kind') != 'candidate':
        raise CanonError('verify is for the review of a candidate')
    result = build_candidate(instance, inp['session'], inp['task']['candidate'], session / 'work/verify',
                             expect_mb, timeout, 'peer', fresh=True)
    if result is not None:
        # A candidate without a Lean part makes no build, so nothing has created the folder yet.
        (session / 'work/verify').mkdir(parents=True, exist_ok=True)
        write_json(session / 'work/verify/outcome.json', result)
    return report(result)


def checkout(session, target):
    """A copy of the canon's module root for a session to build its own Lean files against."""
    session, inp, instance = context(session)
    target = Path(target)
    target = target if target.is_absolute() else session / target
    if not target.resolve().is_relative_to(session):
        raise CanonError('check the canon out inside your session folder')
    if target.exists() and any(target.iterdir()):
        raise CanonError(f'{target} is not empty; choose a new folder, so that your own files are not overwritten')
    revision = Canon(instance).load_index()['revision']
    copy_canon(instance, target, revision)
    return {'checked_out': str(target), 'revision': revision}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('frontier', 'view', 'list', 'index', 'question', 'questions', 'log', 'checkout', 'prepare', 'verify',
                 'descent-test'):
        p = sub.add_parser(name)
        p.add_argument('session', type=Path)
        if name == 'index':
            # The descent through the index of the canon, one level for each command (canon_index).
            p.add_argument('name', nargs='?', help='a folder or a module; without it, the folder level')
            p.add_argument('--due', action='store_true',
                           help='what the index lacks and what has been reported about it')
        if name == 'view':
            p.add_argument('element')
            p.add_argument('--part', choices=('statement', 'explanation', 'proof', 'literature', 'approaches',
                                              'history', 'source'),
                           help='print just one part. Use source for Lean and proof for the written argument.')
            p.add_argument('--full', action='store_true', help='include the record sections and approach entries')
            p.add_argument('--approach', action='append', metavar='KEY',
                           help='one approach entry of the statement, whole, by its key; may be given several times')
        if name == 'list':
            group = p.add_mutually_exclusive_group()
            group.add_argument('--module', help='every element of a module, or of the modules under a prefix')
            group.add_argument('--uses', metavar='ELEMENT', help='declarations used in this proof or definition body')
            group.add_argument('--used-by', metavar='ELEMENT', help='proofs and definition bodies using this declaration')
            group.add_argument('--about', metavar='ELEMENT', help='direct references in statements, types, proofs or bodies')
            group.add_argument('--remaining', action='store_true', help='the work that remains for the root')
            p.add_argument('--deep', action='store_true', help='follow --uses or --used-by all the way')
            p.add_argument('--units', action='store_true', help='only the units of the proof')
        if name == 'question':
            p.add_argument('question')
            p.add_argument('--history', action='store_true', help='also print the texts this understanding replaced')
        if name == 'questions':
            # What the list of questions that every session is given leaves out (knowledge.question_lines).
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--resolved', action='store_true', help='the resolved questions with their statements')
            group.add_argument('--proposals', action='store_true',
                               help='the proposals review did not admit, with its reasons')
        if name == 'log':
            # The log of a research that has run for days is longer than a session can read at once, so the most
            # recent changes are printed and the output says how many came before them (log). The number twenty
            # is a choice and rests on no measurement; a reader that needs more gives `--last`.
            p.add_argument('change', nargs='?', help='the ID of a change, to print that change whole')
            p.add_argument('--last', type=int, default=20)
            p.add_argument('--full', action='store_true', help='show details of each selected change (default selection is the last 20)')
        if name == 'checkout':
            p.add_argument('target', type=Path)
        if name in ('prepare', 'verify'):
            p.add_argument('--expect-mb', type=int, default=None,
                           help='your probable peak private memory of one module compile in MiB (context/reference/lean.md)')
            # Without it the command waits until the build has ended, as a search waits for its answer
            # (reference/change-format.md, "Preparing the candidate").
            p.add_argument('--timeout', type=float, default=None,
                           help='seconds after which the command returns with exit code 124 while the build goes on')
    args = parser.parse_args(argv)
    try:
        if args.command in ('prepare', 'verify', 'checkout') and (args.session / 'instance.json').is_file():
            raise CanonError(args.command + ' works in a session folder; the instance folder serves the reading commands only')
        if args.command == 'descent-test':
            # The blind descent test of the descriptions in a peer's or an organizer's output folder. It runs
            # light sessions and is the search program's (search.py), which is loaded only for this command, so
            # that no reading command depends on it. That program says for which folders the test is.
            try:
                import search
            except ImportError as exc:
                raise CanonError(f'the blind descent test cannot be run: runtime/search.py could not be loaded ({exc})') from None
            return search.descent_test_command(args.session)
        if args.command in ('prepare', 'verify'):
            _, _, instance = context(args.session)
            # A key that settings.json leaves out has its default, and so has the whole of `lean`, as they have
            # for the runner and the broker (settings.validate).
            lean = {**LEAN_DEFAULTS, **read_json(instance / 'settings.json').get('lean', {})}
            expect = args.expect_mb or lean['calibration_expect_mb']
            return (prepare if args.command == 'prepare' else verify)(args.session, expect, args.timeout)
        if args.command == 'checkout':
            print(json.dumps(checkout(args.session, args.target)))
            return 0
        _, inp, instance = context(args.session)
        # Read once: the model is made from the index, and `view` takes an element's place in the source from it.
        index = Canon(instance).load_index()
        model = replay(instance, index)
        if goal := inp.get('task', {}).get('goal'):
            look_from(model, goal)  # a session of a subinstance
        if args.command == 'frontier':
            text = '\n'.join([f"Root: {model['root']} · state: {root_words(model, '')} · revision {model['sequence']}", '']
                             + frontier_lines(model, board(instance, model=model)) + frontier_notes(model)
                             + ['', f"Elements of this view that are work that remains: {len(model['remaining'])}. "
                                    f'Each is a line {REMAINS}.']
                             + question_lines(model))
        elif args.command == 'view':
            if args.approach and (args.part or args.full):
                raise CanonError('view takes --approach <key>, which prints approach entries alone, or --part or '
                                 '--full, and not both')
            text = view(instance, model, args.element, args.part, args.full, index, args.approach)
        elif args.command == 'list':
            for name in (args.uses, args.used_by, args.about):
                if name and name not in model['elements']:
                    raise no_such_element(model, name)
            text = listing(model, select(model, args), args.units)
        elif args.command == 'index':
            if args.due and args.name:
                raise CanonError('index takes the name of a folder or a module, or --due, and not both')
            summary = canon_index.read_summary(instance)
            text = (canon_index.due_text(model, summary, canon_index.kept_reports(instance)) if args.due
                    else canon_index.index_text(model, summary, args.name, head))
        elif args.command == 'question':
            text = question_view(instance, model, args.question, args.history)
        elif args.command == 'questions':
            text = '\n'.join(resolved_question_lines(model) if args.resolved else question_proposal_lines(model))
        else:
            text = log(model, args.last, args.full, args.change)
        sys.stdout.buffer.write((text + '\n').encode('utf-8'))
        return 0
    except (CanonError, OSError, ValueError, KeyError, RuntimeError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=True))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
