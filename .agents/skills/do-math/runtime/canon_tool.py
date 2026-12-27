"""Read the published canon or prepare a change.

For a reading command, give the session folder just after the command name.
Operators can use the instance folder instead. Use index to browse, list
to follow dependencies and view to check a particular result. These commands
read the stored index and judgments without starting Lean. Use bibliography
to read one published bibliography entry with its hash or to replace it.
"""
import argparse
import json
from pathlib import Path
import sys
import time

import canon_index
from canon import (supporting_files, BESIDE_CANDIDATE, EXTRACTION, PREPARED, Canon, CanonError, RevisionChanged, apply_lean, apply_rearrangement,
                   bibliography_entry, build_outcome, check_applied, check_definition_modules, copy_canon,
                   confirm_matches, declaration_text, definition_modules, drop_modules, entry_hash, history_files,
                   load_candidate, match_plan, name_path, needs_lean_tree, path_name,
                   read_approaches, read_question_account, read_record, remove_derived, replace_bibliography_entry,
                   required_pairs, REVIEW_SECTION, sha256_text, standing_pairs, start_build, statement_relations,
                   text_bases, tree_hash, update_index, wait_build, with_importers, with_review, written_base)
from coordination import board
from knowledge import (REMAINS, blocked_proof_issue, canonical_question, concern_targets, event_names, frontier_lines,
                       frontier_notes, is_statement, library_counts, line_standing, proof_premises, proof_version,
                       proposed_proof_count, question_aliases, question_lines, question_outcome, question_proposal_lines,
                       replay, resolved_question_lines, root_words, status_parts)
from runtime_support import read_json, require_current_instance, write_json
from settings import allowed_axioms


def context(session):
    given, session = session, Path(session).resolve()
    if (session / 'instance.json').is_file():
        require_current_instance(session)
        # The operator reads the canon with the same commands and gives the instance folder itself.
        return session, {'instance': str(session), 'role': 'operator', 'session': 'operator'}, session
    if not (session / 'input.json').is_file():
        # Another argument stands where the session folder belongs: it was left out, or it does not come first.
        raise CanonError(f'{given} is not a session folder. It has no input.json. Put the session folder '
                         'immediately after the command name, before any other arguments.')
    inp = read_json(session / 'input.json')
    instance = Path(inp['instance'])
    require_current_instance(instance)
    return session, inp, instance


def publication_under_way(instance, *, finishing=False):
    """Return runner state, a publication stamp and whether installation is in progress.

    Count events before the initial state check and after the final one. A publication
    that finishes between the checks will then change the count. Question accounts can
    move as soon as the runner saves the commit stage, before the event appears.
    A candidate still waiting for its build leaves the canon readable.
    """
    if not finishing:
        published = event_names(instance)
    state = read_json(instance / 'runner' / 'state.json')
    if finishing:
        published = event_names(instance)
    publication = state.get('publication')
    if not publication:
        return state, (len(published), None, None), False
    installed = bool(publication.get('installed'))
    event_id = publication['event']['id']
    busy = not installed and (publication.get('stage') == 'commit' or event_id + '.json' in published)
    return state, (len(published), event_id, installed), busy


def read_revision(instance, command, before=None, model=None):
    """Check the canon before reading the index and after gathering the evidence for one result."""
    instance = Path(instance)
    if (instance / 'runner/state.json').is_file():
        _, stamp, busy = publication_under_way(instance, finishing=before is not None)
        if busy:
            raise RevisionChanged(f'A publication is being installed. Run {command} again after it finishes.')
        count = stamp[0]
    else:
        # A frozen copy can have no runner state.
        count = len(event_names(instance))
    # Replay skips an event whose index is still pending.
    if before is not None and (count != before or (model is not None and model['sequence'] != before)):
        raise RevisionChanged(f'The canon changed during this read. Run {command} again after publication finishes.')
    return count


def head(element, *, remaining=False):
    """One line for a view that passes over many elements: what the record says, with where the element stands
    as line_standing gives it."""
    proves = f" · another proof of {element['statement_of']}" if element['statement_of'] not in (None, element['name']) else ''
    state = f" · {line_standing(element)}" if is_statement(element) else ''  # a definition has no proof and no standing
    if remaining and (issue := blocked_proof_issue(element)):
        state += (' · its own proof: ' if element['proved'] or element['disproved'] or element['contested']
                  else ' · ') + issue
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
        raise CanonError(f"The source of {entry['name']} in canon/lean/{entry['file']} does not match the index. "
                         'A publication may be in progress. After it finishes, run the command again. '
                         'Report a persistent mismatch to the operator.')
    return found


def approach_texts(entries, keys):
    """Print the requested entries in key order, each with its heading and original text.

    Publication writes beneath each entry review's commentary on that entry (canon.apply_written). Where one
    review wrote the same commentary on several entries of one statement, that text is printed under the first
    of them, and each later one says in its place under which entry it stands."""
    texts, first = [], {}
    for key in keys:
        entry = entries[key]
        text = entry['text']
        review = entry['sections'].get(REVIEW_SECTION)
        if review and review in first:
            text = with_review(text, f"See the same review comments above under approach {first[review]}.")
        elif review:
            first[review] = key
        texts.append(f'### Approach {key}\n\n' + text)
    return '\n\n'.join(texts)


def tried_on_statement(canon, element, inherited):
    """What the view of a declaration that is another proof of a statement says of the approaches tried on that
    statement; None where the declaration is no such proof or the statement carries none.

    The entries stand under the statement's own declaration (reference/records.md), so the view of another
    proof of the statement holds none of them. A derivation of an open statement from a conjecture is such a
    declaration, and a session that read its view alone would take the statement for one on which nothing
    was tried."""
    statement = element['statement_of']
    if statement in (None, element['name']):
        return None
    tried = len(read_approaches(canon, statement, also=inherited.get(statement, ())))
    return (f"{tried} approach{'' if tried == 1 else 'es'} recorded under the statement’s own name. "
            f"Use view {statement} --part approaches to read {'it' if tried == 1 else 'them'}.") if tried else None


def no_such_element(model, name):
    """The refusal of a name that is no element of the canon, as `view` and `list` give it.

    A declaration that an organizer retired is no element any more, and the research knows into which statement
    it was retired (knowledge.organization_event). Its name still stands in the log of changes, in approach
    entries and in assignments written before the retirement, and a session that comes with it would read the
    bare refusal as "the canon holds nothing of that name". So the refusal names the statement, under whose own
    name the proof was put, and the history of that statement, which holds the record the declaration had."""
    into = next((statement for statement, names in model['retired'].items() if name in names), None)
    return CanonError(f'no such element: {name}' + (
        f'. An organizer moved this proof to {into} and retired the old name. '
        f'Check the current proof and verdict (view {into}) and the retired record '
        f'(view {into} --part history).' if into else ''))


def view(instance, model, name, part=None, full=False, loaded_index=None, approach=None):
    """One element as one view: the structure Lean gave, joined by name with what its record says.

    `approach` is a list of keys of approaches tried on the element: the view is then those entries and nothing
    else (approach_texts). It is the command a search gives with an approach it names (search.render)."""
    canon = Canon(instance)
    element = model['elements'].get(name)
    if element is None:
        raise no_such_element(model, name)
    inherited = model.get('inherited_approaches', {})
    also = inherited.get(name, ())
    if approach:
        keys = list(dict.fromkeys(approach))
        entries = read_approaches(canon, name, include_text=True, keys=set(keys), also=also)
        missing = [key for key in keys if key not in entries]
        if missing:
            entries = read_approaches(canon, name, also=also)
            raise CanonError(f"no approach {', '.join(missing)} is recorded on {name}"
                             + (f": its approaches are {', '.join(entries)}" if entries else ''))
        return approach_texts(entries, keys)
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
                texts += [f'# Former proof name: {alternative}\n\nAn organizer moved the proof to {name}. '
                          'The record and earlier versions under the old name follow.', *held]
        return '\n\n'.join(texts) or 'No history.'
    if part == 'approaches':
        entries = read_approaches(canon, name, include_text=True, also=also)
        if not entries:
            elsewhere = tried_on_statement(canon, element, inherited)
            return f'No approaches recorded under {name}; {elsewhere}' if elsewhere else 'No approaches recorded.'
        return approach_texts(entries, entries)
    if part:
        title = part.capitalize()
        return sections.get(title) or f'The record has no text under "{title}".'
    statements = (element['premises'] if is_statement(element) else
                  [u for u in element['uses'] if u in model['elements'] and is_statement(model['elements'][u])])
    objects = sorted({u for u in element['uses'] + element['statement_uses']
                      if u in model['elements'] and not is_statement(model['elements'][u])})
    span = index['span']
    lines = [head(element), '', f"revision      {model['sequence']} (research)",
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
        lines.append(f"proof version {proof_version(model, name)}")
        lines.append('this proof    ' + '; '.join(status_parts(element, False, '')))
        form = ('complete in Lean; ' + ('formally verified using only the allowed axioms throughout'
                                        if element['formal'] else 'not formally verified. This proof or a '
                                        'dependency uses an axiom outside the allowed set')
                if element['lean_proof'] == 'complete' else
                'written in the record; the Lean proof is incomplete' if element['written_proof'] else 'none')
        lines.append(f'proof form    {form}')
        # Show the standing of the premise beside the declaration this proof actually uses.
        premises, pointers = [], []
        for used in statements:
            dependency = model['elements'][used]
            claim = model['elements'][dependency['statement_of']]
            premises.append(f"{used} ({line_standing(claim, declaration=dependency)})")
            if claim['statement_formal'] and not dependency['formal']:
                route = next(n for n in claim['proofs'] if model['elements'][n]['settled'] and model['elements'][n]['formal'])
                pointers.append(f"              The status above applies to the statement. The declaration {used} "
                                f"itself is not formal. See view {route} for a formal proof that settles it.")
            elif claim['statement_settled'] and not dependency['settled']:
                pointers.append(f"              Another proof settles the premise named by {used}. See view {claim['name']}.")
        lines.append('rests on      ' + ('; '.join(premises) or '(none)'))
        lines.extend(pointers)
        indirect = sorted(set(statements) - set(element['uses']))
        if indirect:
            lines.append('via definitions  ' + ', '.join(indirect) +
                         f' (trace the bodies with list --uses {name} --deep)')
        if len(statement['proofs']) > 1:
            lines.append(f"proofs        {with_standing(model, statement['proofs'], proof_words)}")
            if statement['statement_settled'] and not statement['statement_formal']:
                for proof in statement['proofs']:
                    candidate = model['elements'][proof]
                    if candidate['formal']:
                        reason = {'held': 'review held it for improvement',
                                  'not_confirmed': 'it lacks confirmation'}.get(
                                      candidate['standing'], 'at least one premise is unsettled')
                        lines.append(f"              {proof} is formal but does not settle the statement because {reason}.")
    else:
        # The body of a definition is what the definition says, so its view carries the Lean text.
        lines += ['', '```lean', lean_text(canon, index), '```', '']
    type_theorems = [n for n in element['statement_uses']
                     if n in model['elements'] and is_statement(model['elements'][n])]
    if type_theorems:
        lines.append('type mentions ' + ', '.join(type_theorems))
    if not is_statement(element) and statements:
        lines.append('body uses     ' + ', '.join(statements))
    lines.append(f"objects       {', '.join(objects) or '(none)'}")
    # The first forty, and the number of the rest with the command that lists them. A definition that much of
    # the library speaks of is named by hundreds of proofs, and their names would be most of what the view prints.
    users = element['used_by']
    rest = f" and {len(users) - 40} more (list --used-by {name})" if len(users) > 40 else ''
    lines.append(f"used by       {with_standing(model, users[:40])}{rest}")
    if element['mentioned_by']:
        count = len(element['mentioned_by'])
        lines.append(f"stated with   {canon_index.plural(count, 'declaration')} "
                     f"mention{'s' if count == 1 else ''} it in {'its type' if count == 1 else 'their types'} "
                     f"(list --about {name} also includes uses in bodies)")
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
    if element['concerns'] or element['findings']:
        lines.append('review notes  In a concern or later review, confirmed refers to a defect. '
                     'Check the current verdict and proof version. The verdict ID identifies the source of the '
                     'judgment. A concern ID identifies the issue.')
    for cid in element['concerns']:
        concern = model['concerns'][cid]
        targets = [(key, claim) for key, current, claim in concern_targets(concern) if current == name]
        for key, statement_target in targets:
            scope = (', about the statement' if statement_target else
                     ', raised about an earlier proof' if key in concern['earlier'] else
                     ', about the proof' if len(targets) > 1 else '')
            if key != name:
                scope += f', originally {key}'
            lines.append(f"concern       {cid} ({concern['by_target'][key]}{scope}): {concern['reason']}")
    for number in element['findings']:
        finding = model['findings'][number]
        if name in finding['statements']:
            note = ', about the statement'
        elif name in finding.get('unapplied', []):
            note = ', about an uninstalled proposal'
        elif name in finding['earlier']:
            note = ', about an earlier proof'
        else:
            note = ''
        lines.append(f"later review  {finding['source']} ({finding['status']}{note}): {finding['reason']}")
    # Work that names this element, or a declaration of the statement it carries, bears on it.
    statement = element['statement_of'] or name
    for row in board(instance, model=model):
        if any((model['elements'][n]['statement_of'] or n) == statement or n == name for n in row['elements']):
            # The objective whole, as the board shows it; the investigation is on the board.
            aim = (' '.join(row['work']['objective'].split()) if row['work'] else
                   f"Assigned to formalize the statement {row['element']}." if row['element'] else 'no description yet')
            lines.append(f"under way     {row['session'] or row['pipeline']} ({row['role']}, {row['stage']}): {aim}")
    approaches = read_approaches(canon, name, include_text=full, also=also)
    for key, entry in approaches.items():
        # The beginning only: the line is one of a list, and `--part approaches` prints every entry whole, which for
        # one statement can be many pages. A text that goes on beyond the line ends there in ` ...`.
        stops = ' '.join(entry['sections']['Where it stops'].split())
        lines.append(f"approach      {key}: {entry['meta']['title']} — stops: "
                     + (stops if len(stops) <= 200 else stops[:200] + ' ...'))
    elsewhere = tried_on_statement(canon, element, inherited)
    if elsewhere:
        lines.append('approaches    ' + elsewhere)
    available = [title for title in ('Statement', 'Explanation', 'Proof', 'Literature') if sections.get(title)]
    if full:
        for title in available:
            lines += ['', '## ' + title, '', sections[title]]
        if approaches:
            lines += ['', approach_texts(approaches, approaches)]
    else:
        # The parts are named as --part takes them, so that a name read off this line can be given to the option.
        if not available and not approaches:
            lines += ['', 'record parts  No further sections to display. Use --part source for the Lean declaration.']
            return '\n'.join(lines)
        parts = ', '.join([title.lower() for title in available] + (['approaches'] if approaches else []))
        one = '; --approach <key> prints one approach entry' if approaches else ''
        lines += ['', f'record parts  {parts} (read one with --part, all with --full; --part source prints the Lean '
                      f'text{one})']
    return '\n'.join(lines)


def unlinked(index, model, links=None):
    """The names that still represent separate statements after the proposed links, if any."""
    links = links or {}
    for group in index.get('matches', ()):
        heads = [n for n in group if not links.get(n, model['elements'].get(n, {}).get('proves'))]
        if len(heads) > 1:
            yield heads


def proof_inventory(instance, index, model):
    elements = model['elements']
    counts = library_counts(model)
    lines = [f"Research revision {model['sequence']}",
             canon_index.plural(counts['elements'], 'element') + ' = ' +
             ' + '.join(canon_index.plural(counts[key], noun) for key, noun in (
                 ('definitions', 'definition'), ('statements', 'statement'), ('alternatives', 'alternative declaration'))),
             f"Settled statements: {counts['settled']} ({counts['formally_settled']} formally)", '',
             'Matching theorem statements with separate records and no link between them:']
    groups = list(unlinked(index, model))
    lines.extend(['  ' + ', '.join(group) for group in groups] or ['  None found.'])
    if index.get('match_check_failed'):
        lines.append('Comparison incomplete. Check build ' + index['match_check_failed'] + '.')
    if any(e['kind'] == 'theorem' and not e.get('match_hash') for e in index['entries'].values()):
        lines.append('Earlier declarations lack a comparison hash. Some matches may be missing.')
    fixed = set(definition_modules(instance))
    lines += ['', 'Protected modules: ' + (', '.join(sorted(fixed)) or 'none'), '',
              'Possible transfers into declarations with no proof of their own and one alternative:',
              'Check the argument, imports and surviving uses before proposing a transfer.']
    candidates = []
    for name, item in elements.items():
        if item['standing'] != 'no_proof' or len(item['proofs']) != 2 or item['module'] in fixed:
            continue
        other = item['proofs'][1]
        proof = elements[other]
        if (other == model['root_declaration'] or proof['module'] in fixed or proof['standing'] == 'no_proof'
                or name in proof['premises']):
            continue
        count = len(set(proof['used_by']) | set(proof['mentioned_by']))
        same = item['module'] == proof['module']
        candidates.append((not same, count, name, other))
    for separate, count, name, other in sorted(candidates):
        where = 'different modules' if separate else 'same module'
        lines.append(f'  {other} into {name} ({where}, {canon_index.plural(count, "user")} of {other})')
    return '\n'.join(lines if candidates else lines + ['  None found.'])


def listing(model, names, units=False, *, remaining=False):
    names = [n for n in names if n in model['elements'] and (not units or model['elements'][n]['weight'] == 'unit')]
    blocked = model['blocked_proofs'] if remaining else {}
    lines = []
    for name in names:
        line = head(model['elements'][name], remaining=remaining)
        if name in blocked:
            total = proposed_proof_count(model, name)
            count = len(blocked[name])
            how_many = 'all' if count == total else f'{count} of {total}'
            line += f' · {how_many} proposed proofs blocked. ' + ' '.join(
                f"{proof} relies on " + ', '.join(model['elements'][proof]['names_refuted'])
                + ' (refuted).' for proof in blocked[name])
        lines.append(line)
    return '\n'.join(lines + [canon_index.plural(len(names), 'element') + '.'])


def select(model, args):
    elements = model['elements']
    if args.module:
        prefix = args.module
        return sorted(n for n, e in elements.items() if e['module'] == prefix or e['module'].startswith(prefix + '.'))
    for start, key in ((args.uses, 'uses'), (args.used_by, 'used_by'), (args.used_by_statement, 'used_by')):
        if start:
            # The keys of a dict, in the order in which the elements are reached.
            sources = [start]
            if args.used_by_statement:
                statement = elements[start]['statement_of']
                if not statement:
                    raise CanonError('--used-by-statement needs the name of a theorem.')
                sources = elements[statement]['proofs']
            closure, pending = {}, [n for source in sources for n in elements[source][key]]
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
            standing = ('not accepted' if not item['resolved'] else
                        'accepted' if item['id'] in question['resolutions'] else 'accepted, later withdrawn')
            lines += [f"Review of the resolution proposed by change {item['change']} "
                      f"({standing}): {item['reason'].strip()}", '']
    for item in model['question_merges']:
        if canonical_question(model, item['into']) == qid:
            lines += [f"Question {item['from']} was merged into this one by {item['organization']}: "
                      f"{item['reason'].strip()}", '']
    aliases = question_aliases(model, qid)
    if question['resolutions'] and aliases:
        lines += ['A resolution may refer to an account filed under an earlier ID. Compare the current '
                  'account with the reviewer’s reason and check the evidence behind the answer.', '']
    # Merges move current accounts. Earlier versions stay under their original IDs.
    earlier = []
    for key in [qid, *aliases]:
        earlier.extend((canon.history / 'questions' / key).glob('*.md'))
    if history:
        texts = [f"### {path.relative_to(canon.root).as_posix()}\n\n" + path.read_text(encoding='utf-8')
                 for path in sorted(earlier, key=lambda path: path.name)]
        lines += ['## Earlier texts', '', '\n\n'.join(texts) or 'None.', '']
    elif earlier:
        lines += ['Use --history to read ' + canon_index.plural(len(earlier), 'earlier text') + ' for this question.', '']
    return '\n'.join(lines)


def change_heading(change):
    return f"{change['id']} · revision {change['sequence']} · {change['role']} · {change['title']}"


def whole_change(change):
    withheld = change.get('withheld')
    # The record can change even when the proof keeps its version.
    other_records = sorted(set(change['records']) - set(change['added']) - set(change['replaced']))
    return [change_heading(change),
            *([f"  Question explored: {change['question']}"] if change['question'] else []),
            f"  {change['description']}", f"  Review: {change['contribution']}",
            f"  Added: {', '.join(change['added']) or '(none)'}; proofs replaced: "
            f"{', '.join(change['replaced']) or '(none)'}",
            *([f"  Records supplied without replacing a proof: {', '.join(other_records)}"] if other_records else []),
            # What the publication held back because the canon had changed there since the candidate was prepared;
            # the description above is that of the whole candidate.
            *([f"  Deferred because of conflicting publications: "
               + ', '.join([*(f'the new proof of {name}' for name in withheld['replace']), *withheld['texts'],
                            *(f'the proposal for question {qid}' for qid in withheld.get('questions', ())),
                            *(f'the resolution {rid}' for rid in withheld['resolutions'])])
               + f". See pipeline {withheld['pipeline']} for reconciliation."] if withheld else []), '']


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
                      if one else ['Changes not yet grouped under an organizer’s published decision', ''])
            shown = one
        if one is not row:
            lines += whole_change(row) if full else [change_heading(row)]
    return '\n'.join(lines).rstrip('\n') or 'No change has been published yet.'


# ----------------------------------------------------------------------------- preparing a change

def entry_info(index, name, written):
    entry = index['entries'][name]
    return {'kind': entry['kind'], 'statement': entry['statement'], 'statement_hash': entry['statement_hash'],
            'lean_proof': entry['lean_proof'], 'written_proof': written, 'uses': entry['uses'],
            'premises': proof_premises(entry, index['entries']),
            'statement_uses': entry['statement_uses'], 'axioms': entry['axioms']}


def module_names(folder):
    """The modules whose files stand under a module root, by name; none when the folder is not there."""
    folder = Path(folder)
    return sorted('.'.join(path.relative_to(folder).with_suffix('').parts)
                  for path in folder.rglob('*.lean') if path.is_file()) if folder.is_dir() else []


def modules_after(candidate, modules, deleted, added=None):
    """Predict the modules after the change. Preparation already has the names under lean/."""
    candidate = Path(candidate)
    if added is None:
        added = module_names(candidate / 'lean')
    return (set(modules) | set(added) | set(module_names(candidate / 'rewrite/lean'))) - set(deleted)


def description_errors(change, index, role, described, added, modules, results, invalid):
    """What `prepare` finds wrong with the descriptions of a change; empty when they are in order.

    Asked where `prepare` builds the candidate (build_candidate).
    Every module the change creates has its line. A peer carries the lines of the modules it adds and
    nothing else; an organizer may carry the line of any module and the description of any folder that
    exist after its change. A report of descriptions/reports.json names a folder or module and an element
    of the canon. And every
    description the change carries has taken the blind descent test on the text it has now: a module line
    on one purpose at least and a folder description on three different purposes, as the command
    `descent-test` records them in descriptions/tests.json. `results` are the results of that file and
    `invalid` says why the file does not count as the receipt of a test, where it does not
    (canon_index.taken_results). A result counts as a test taken whatever the reader chose, and so does one
    that says the reader was unavailable. Which items the reader named is for the session to weigh
    (descent_reports), and a description published without a passed result is recorded as untested, unless
    the canon already holds the same text as tested (canon_index.apply_descriptions, canon_index.gather).

    Everything here is read from the files of the candidate, the index of the canon and the folder of the
    test, so a candidate that fails is refused before anything is compiled."""
    path = canon_index.description_path
    created = added
    if role == 'organizer':
        created = added | modules.difference(index['modules'])
    errors = [f"Module {name} needs a description. Write one paragraph in {path('module', name)} "
              'and run descent-test.'
              for name in sorted(created) if name not in described['modules']]
    if role == 'organizer':
        existing = {'module': modules, 'folder': set(canon_index.folders_of(modules))}
        errors += [f'{path(kind, name)} describes a {kind} that would not exist after this change.'
                   for kind, key in canon_index.KINDS.items() for name in sorted(described[key])
                   if name not in existing[kind]]
    else:
        errors += [f"Remove {path('module', name)}. A peer describes only the modules the candidate adds. "
                   'The organizer maintains descriptions of existing modules.'
                   for name in sorted(set(described['modules']) - set(added))]
        errors += [f"Remove {path('folder', name)}. Only the organizer writes folder descriptions."
                   for name in sorted(described['folders'])]
    known = set(index['modules']) | set(canon_index.folders_of(index['modules']))
    # The reports of the file descriptions/reports.json (canon_index.candidate_reports).
    for report in change['index_reports']:
        if report['description'] not in known:
            errors.append(f'{canon_index.REPORTS} names no folder or module of the canon: ' + report['description'])
        if report['element'] not in index['entries']:
            errors.append(f'{canon_index.REPORTS} names no element of the canon: ' + report['element'])
    if invalid:
        # Said once, for the file: every description would otherwise be reported as one without a test.
        return errors + [f'Invalid receipt in descriptions/tests.json: {invalid}. Run descent-test to generate '
                         'a new receipt. Check its results, then run prepare again.']
    for kind, key in canon_index.KINDS.items():
        required = canon_index.TESTS_REQUIRED[kind]
        for name, text in sorted(described[key].items()):
            # Different purposes: one purpose written three times asks the reader one thing.
            purposes = len({result.get('purpose') for result in canon_index.results_for(results, kind, name, text)})
            if purposes < required:
                example = json.dumps({'target': f'{name} ({kind})', 'purpose': '...'}, ensure_ascii=False)
                errors.append(f'{path(kind, name)} needs at least {required} distinct '
                              f'{"purpose" if required == 1 else "purposes"} for the blind descent test. '
                              f'The receipt covers {purposes} for the current text. In descriptions/purposes.json, '
                              f'give each purpose as {example}. Run descent-test.')
    return errors


def descent_reports(described, results):
    """The purposes on which the reader of the blind descent test did not name the description under test, for
    the descriptions a change carries with the texts they have now.

    Each is a result of the receipt as the test left it (search.descent_work): `target` and `kind` name the
    description, `level` the listing the reader was shown, `purpose` what it was asked to find, and `opened`
    the items it named, none where it named none. A result that says the reader was unavailable is none of
    these. `prepare` holds them in the receipt and prints them in its summary under `descent_reports`. They
    are no errors and leave `ok` as it is.

    Each miss reflects one reader's response at one level. The response does not say why the reader
    passed over the target."""
    return [{'target': name, 'kind': kind, 'level': result.get('level'), 'purpose': result.get('purpose'),
             'opened': result.get('opened') or []}
            for kind, key in canon_index.KINDS.items() for name, text in sorted(described[key].items())
            for result in canon_index.results_for(results, kind, name, text)
            if result.get('passed') is not True and not result.get('unavailable')]


# The extra questions for statement reports affect only the builds saved by prepare and verify.
CANDIDATE_EXTRACTION = EXTRACTION + '-quoted-standing-pairs'


def build_candidate(instance, session_id, candidate, folder, expect_mb, timeout, role, fresh=False,
                    descriptions=False):
    """Apply a candidate to a copy of the current canon, build it and say what it adds and replaces.

    Returns None while the build runs, so that the caller can come back for it; the build is kept
    with the candidate's file identity, and is started again only when the candidate changed, the canon
    was published to, the extraction changed (CANDIDATE_EXTRACTION), or
    the build ended without compiling.

    With `descriptions`, the descriptions of the change are checked as well (description_errors) and the
    result names them, with the revision of the canon they are prepared against, and, for a change that
    carries a description of a module or folder the canon already has, with the reports now listed against
    the descriptions it carries (`open_reports`). It also holds, under `descent_reports`, the purposes on
    which the reader of the blind descent test did not name a description the change carries (descent_reports).
    They are no errors and leave `ok` as it is, as the statement reports below do. `prepare` asks for all
    that. Review's `verify` does not: nothing is asked of the descriptions there, and the result has no such
    keys. The publication applies a candidate itself (Runner.advance_build) and asks for no line either.

    `prepare` saves `statement_reports` in the receipt and `verify` in the review's result. Each report
    gives the new statement hash and this build's answers about pairs the canon's index marked as
    confirmed (canon.statement_relations). The report leaves `ok` unchanged. Each build separately
    checks the claims in the records it applies (canon.check_applied). Publication compares the declaration
    and new hash with those in the saved reports (Runner.advance_build)."""
    canon = Canon(instance)
    meta = read_json(Path(instance) / 'instance.json')
    candidate, folder = Path(candidate), Path(folder)
    started = time.monotonic()
    tree = tree_hash(candidate, skip=BESIDE_CANDIDATE)
    command = 'prepare' if descriptions else 'verify' if fresh else None
    if command:
        before = read_revision(instance, command)
    index = canon.load_index()
    result = {'ok': False, 'tree': tree, 'revision': index['revision'], 'build': None, 'errors': [],
              'statement_reports': [], 'changed_modules': [], 'added': [], 'replaced': [], 'records': [],
              'retired': [], 'entries': {}, 'bases': {}, 'written_bases': {}, 'text_bases': {}}
    organizer = role == 'organizer'
    if organizer and not (candidate / 'organization.json').is_file():
        # Said in words: reading the missing file would answer the session with the system's error text and a path.
        # And said before change.json is read: without this file beside it, load_candidate takes the change for a
        # peer's and asks change.json for the title and the description, which an organizer gives in this file.
        raise CanonError('Write output/organization.json before running prepare. Its "delete" field affects the '
                         'proposed change, and the receipt covers the file.')
    try:
        change, records, described = load_candidate(candidate)
        if not fresh:
            supporting_files(canon, candidate, change)
    except (CanonError, OSError, ValueError) as exc:
        result['errors'] = [str(exc)]
        return result
    try:
        organization = read_json(candidate / 'organization.json') if organizer else {}
    except ValueError as exc:
        result['errors'] = [f'organization.json is not JSON ({exc})']
        return result
    if not isinstance(organization, dict):
        result['errors'] = ['organization.json must contain a JSON object.']
        return result
    deleted = organization.get('delete', [])
    if not isinstance(deleted, list) or not all(isinstance(name, str) for name in deleted):
        result['errors'] = ['In organization.json, use an array of module names such as Small.Old for "delete". '
                            'Omit the field if no module should be removed.']
        return result
    unknown = sorted(set(deleted).difference(index['modules']))
    if unknown:
        result['errors'] = ['The current index has no matching modules for these names in "delete": '
                            + ', '.join(map(repr, unknown)) + '. Check the spelling and capitalization in organization.json.']
        return result
    model = None  # the research, read once where a part of the change asks for it
    if descriptions:
        added = {'.'.join(Path(relative).with_suffix('').parts) for relative in change['modules']}
        left = modules_after(candidate, index['modules'], deleted, added)
        result['descriptions'] = {'modules': change['module_lines'], 'folders': change['folder_descriptions']}
        if change['module_lines'] or change['folder_descriptions']:
            model = replay(instance, index)
            revision = organization.get('description_revision') if organizer else model['sequence']
            if type(revision) is not int or not 0 <= revision <= model['sequence']:
                result['errors'] = ['Set description_revision in organization.json to the revision shown '
                                    'by index when you read the descriptions.']
                return result
            result['descriptions']['revision'] = revision
            # A report is answered only if the author consulted a revision that contained it.
            # Where a folder and module share a name, both descriptions must reach that revision.
            # A report names a place in the index even if a rearrangement changes its kind.
            existing = set(index['modules']) | set(canon_index.folders_of(index['modules']))
            carrying = {'modules': set(change['module_lines']), 'folders': set(change['folder_descriptions'])}
            carried = existing & (carrying['modules'] | carrying['folders'])
            if carried:
                summary = canon_index.read_summary(instance)
                after = {'modules': left, 'folders': set(canon_index.folders_of(left))}

                def answered(report):
                    name, needs = report['description'], report['needs']
                    return revision >= needs and all(
                        name in carrying[key] or (summary[key].get(name) or {}).get('revision', -1) >= needs
                        for key in canon_index.KINDS.values() if name in after[key])

                listed = canon_index.open_reports(model, summary, canon_index.kept_reports(instance, model['changes']))
                result['open_reports'] = [
                    {'description': report['description'], 'element': report['element'], 'purpose': report['purpose'],
                     'from': report['from'], 'answered_at_this_revision': answered(report)}
                    for report in listed if report['description'] in carried]
        results, invalid = canon_index.taken_results(candidate, instance)
        result['descent_reports'] = descent_reports(described, results)
        refused = description_errors(change, index, role, described, added, left, results, invalid)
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
    if descriptions:
        read_revision(instance, 'prepare', before, model)
    state_path = folder / 'state.json'
    state = read_json(state_path) if state_path.exists() else {}
    lean_root = folder / 'lean'
    touches_lean = needs_lean_tree(candidate, change, deleted)
    new_index = index
    answers = {}
    if touches_lean:
        kept = (state.get('tree') == tree and state.get('revision') == index['revision']
                and state.get('fresh') == fresh and state.get('extraction') == CANDIDATE_EXTRACTION)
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
            # Lean is asked about what the candidate's records claim, and again about each claim it confirmed
            # for the canon that has a declaration in a module read again or removed: the statement reports
            # carry those answers (canon.standing_pairs).
            asked = required_pairs(records)
            standing = [pair for pair in standing_pairs(index, [*extracted, *removed]) if pair not in asked]
            build = start_build(instance, lean_root, meta['library'], session_id, expect_mb, extracted,
                                asked, fresh=fresh, targets=changed if fresh else None, index=index, standing=standing)
            state = {'tree': tree, 'revision': index['revision'], 'fresh': fresh, 'build': build,
                     'changed': changed, 'extracted': extracted, 'removed': removed, 'extraction': CANDIDATE_EXTRACTION}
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
        answers = outcome['pairs']
        new_index = update_index(drop_modules(index, state['removed']), outcome['rows'], answers,
                                 lean_root, index['revision'], state['extracted'])
    # An organizer's change is compared with the text of the canon whose index was read above
    # (canon.organizer_text_errors).
    if model is None and (change['replace'] or new_index['entries'].keys() - index['entries'].keys()):
        model = replay(instance, index)
    checked = check_applied(index, new_index, change, records, lambda name: read_record(canon, name),
                            allowed_axioms(instance), organizer=organizer, model=model,
                            sources=(canon.lean, lean_root) if touches_lean else None, root=meta['root'])
    for report in checked['statement_reports']:
        report['relations'] = statement_relations(index, new_index, report['declaration'], answers)
    if checked['added'] and not checked['errors']:
        # Keep the comparison separate so a timeout can resume it and verification always
        # cites the build that actually compiled the changed targets afresh.
        pairs = match_plan(new_index, checked['added'], records)
        if pairs:
            if 'comparison' not in state:
                state['comparison'] = start_build(instance, lean_root, meta['library'], session_id, expect_mb,
                                                  [], pairs, targets=[], index=new_index)
                write_json(state_path, state)
            remaining = None if timeout is None else max(0, timeout - (time.monotonic() - started))
            comparison = wait_build(instance, state['comparison'], remaining)
            if comparison is None:
                return None
            confirm_matches(new_index, pairs, comparison)
            if new_index.get('match_check_failed') == comparison['build']:
                result['match_check_failed'] = comparison['build']
        added = set(checked['added'])
        if any(added.intersection(group) for group in new_index['matches']):
            if model is None:
                model = replay(instance, index)
            links = {path_name(path): record['meta'].get('proves') for path, record in records.items()}
            result['matching_statements'] = [g for g in unlinked(new_index, model, links) if added.intersection(g)]
    paths = {name_path(name): name for name in new_index['entries']}
    by_name = {paths[path]: record for path, record in records.items() if path in paths}

    def written(name):
        record = by_name.get(name) or read_record(canon, name)
        return bool(record and record['sections'].get('Proof'))

    # A retirement displaces the destination's Lean proof even when only a module rewrite changes it.
    lean_names = checked['replaced'] + [item['into'] for item in checked['retired']]
    # `ok` says that nothing is refused. What the check reports of statement hashes stands beside it for the
    # session to judge and takes no part in it (canon.check_applied).
    result.update(ok=not checked['errors'], errors=checked['errors'],
                  statement_reports=checked['statement_reports'], added=checked['added'],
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

    Report any unlinked matches or failed comparison separately from the candidate's build.
    The summary holds `ok`, `build`, `added`, `replaced`, `records` and `errors` as the result has them and,
    under `axioms`, the axioms of each theorem the candidate adds or whose proof it replaces. For a candidate
    in order it holds `replaced_texts`: the approach entries and understanding texts of the candidate, by their
    paths in it, at whose places the canon held a text when the result was made (canon.text_bases). The
    receipt ties the candidate to those texts, and the publication puts the candidate's texts over them
    (canon.publication_conflicts, canon.apply_written). A peer that wrote such a text as a new entry, or as the first
    text of a question, sees in this list that another publication filled the place after the peer read it,
    which no other line of the summary shows. A record is left out, since its place follows from the name of
    its declaration. A result that ended before its check holds no such places, and an empty list would then
    read as a candidate that replaces no text, so the key is there only with `ok`.

    Where the check found any, the summary holds `statement_reports` as the result has them: the declarations
    whose unchanged text Lean gives another statement hash with the candidate, each with what the index holds
    of it before and after (canon.statement_report) and what Lean answers about the claims it is part of
    (`relations`, build_candidate). In the same way it holds `descent_reports` for a change
    with descriptions: the purposes of the blind descent test on which the reader did not name the description
    under test, each with the items the reader named (descent_reports). Both stand beside `ok` and `errors` and
    change neither."""
    if result is None:
        print(json.dumps({'waiting': True, 'hint': 'The build continues. Repeat the same candidate command to collect the result.'}))
        return 124
    summary = {key: result[key] for key in ('ok', 'build', 'added', 'replaced', 'records', 'errors')}
    summary['axioms'] = {name: info['axioms'] for name, info in result['entries'].items() if info['kind'] == 'theorem'}
    if result['ok']:
        summary['replaced_texts'] = sorted(path for path, held in result['text_bases'].items()
                                           if held is not None and not path.startswith('records/'))
    for key in ('statement_reports', 'descent_reports', 'matching_statements', 'match_check_failed'):
        if result.get(key):
            summary[key] = result[key]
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
        raise CanonError('Only a peer or organizer can run prepare. Producers build their own Lean files with '
                         'commands.lean.')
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
        raise CanonError('verify is for the review of a candidate. Run it from the assigned reviewer’s session.')
    candidate = inp['task']['candidate']
    if 'candidate_hashes' in inp['task']:
        remove_derived(candidate, inp['task']['candidate_hashes'])
    result = build_candidate(instance, inp['session'], candidate, session / 'work/verify',
                             expect_mb, timeout, 'peer', fresh=True)
    if result is not None:
        # A candidate without a Lean part makes no build, so nothing has created the folder yet.
        (session / 'work/verify').mkdir(parents=True, exist_ok=True)
        write_json(session / 'work/verify/outcome.json', result)
    return report(result)


def bibliography(session, key, sha256=None, replacement=None):
    """One entry of the canon's bibliography, printed with its hash or replaced; returns the exit code.

    Without a replacement the command prints a line with the key and the hash of the entry and, after an empty
    line, the entry as the bibliography holds it. With `replacement`, a file that holds the new entry, and
    `sha256`, the hash the entry was read with, it replaces the entry if it still has that hash and prints the
    result as JSON: `replaced`, the key, and under `sha256` the hash of the entry the bibliography holds after
    the command. A failure adds under `failed` the check that did not hold and under `reason` what was found,
    and leaves the bibliography as it was (canon.replace_bibliography_entry). The exit code is 0 for an entry
    printed or replaced and 1 otherwise.

    Any session runs it, and so does the operator with the instance folder (context). The command reads the
    file as it stands and replays nothing: the file is replaced in one step, so a reader sees one complete
    version of it, and the hash ties a replacement to the entry that was read. It touches the published
    bibliography alone, and no file of a candidate."""
    _, _, instance = context(session)
    canon = Canon(instance)
    if (sha256 is None) != (replacement is None):
        raise CanonError('To replace an entry, give --sha256 with the hash printed for the entry and '
                         '--replacement with the file that holds the new entry. To read an entry, give neither.')
    if replacement is None:
        entry = bibliography_entry(canon, key)
        if entry is None:
            raise CanonError(f'The bibliography has no entry under the key {key}.')
        sys.stdout.buffer.write(f'{key} · sha256 {entry_hash(entry)}\n\n{entry}\n'.encode('utf-8'))
        return 0
    result = replace_bibliography_entry(canon, key, sha256.strip().lower(), replacement)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result['replaced'] else 1


def checkout(session, target):
    """A copy of the canon's module root for a session to build its own Lean files against."""
    session, inp, instance = context(session)
    target = Path(target)
    target = target if target.is_absolute() else session / target
    if not target.resolve().is_relative_to(session):
        raise CanonError('Choose a destination inside your session folder. A relative path starts there.')
    if target.exists() and any(target.iterdir()):
        raise CanonError(f'{target} is not empty. Choose a new folder to avoid overwriting your files.')
    revision = Canon(instance).load_index()['revision']
    copy_canon(instance, target, revision)
    return {'checked_out': str(target), 'revision': revision}


def restore(session, archived, paths, target):
    """Copies of files from another session's archived work/, or without a target the names of those files."""
    import lzma
    import tarfile
    from restore_work import restore as restored
    operator = (session / 'instance.json').is_file()
    own, _, instance = context(session)
    archived = instance / 'sessions' / archived
    if not (archived / 'work.tar.xz').is_file():
        raise CanonError(f'{archived} has no work.tar.xz. ' + (
            'Its files are still in work/.' if (archived / 'work').is_dir() else 'Check the session ID or folder.'))
    if target is not None:
        target = target if operator or target.is_absolute() else own / target
        if not operator and not target.resolve().is_relative_to(own):
            raise CanonError('Choose a destination inside your session folder. A relative path starts there.')
        if operator and target.resolve().is_relative_to(instance):
            raise CanonError('Choose a destination outside the instance.')
        if target.exists() and any(target.iterdir()):
            raise CanonError(f'{target} is not empty. Choose a new folder to avoid overwriting your files.')
    try:
        names = restored(archived, target, paths)
    except (OSError, ValueError, tarfile.TarError, lzma.LZMAError, EOFError) as exc:
        raise CanonError(f'Could not restore the files from {archived}: {exc}') from exc
    return names if target is None else {'restored': len(names), 'folder': str(target)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    commands = {
        'frontier': 'see which premises the proposed proofs of the root still need',
        'view': 'inspect a declaration and see which proofs support its statement',
        'list': 'list public elements by module, dependency or remaining work on the frontier',
        'index': 'browse the library, compare proofs or find descriptions that need attention',
        'question': 'see why researchers asked a question and what they’ve learned so far',
        'questions': 'list resolved questions or proposals that reviewers returned or declined',
        'log': 'inspect published changes and the organizer’s summaries',
        'bibliography': 'read a published bibliography entry with its hash, or replace the entry',
        'checkout': 'copy the Lean sources into your session folder',
        'restore': 'recover files from the archived work folder of a finished session',
        'prepare': 'check your proposed change and save the receipt',
        'verify': 'check a frozen candidate in the reviewing session',
        'descent-test': 'check whether readers can find the mathematics from your proposed descriptions',
    }
    for name, description in commands.items():
        building = name in ('prepare', 'verify')
        note = ('Repeating this command can reuse a previous build even after the Lean environment changes. '
                'Check the build ID and compare its environment_key and version with broker status.') if building else None
        p = sub.add_parser(name, help=description, description=description[0].upper() + description[1:] + '.', epilog=note)
        reading = not building and name not in ('checkout', 'descent-test')
        p.add_argument('session', type=Path, help='your session folder' + (' or the instance folder for an operator'
                                                                        if reading else ''))
        if name == 'index':
            # The descent through the index of the canon, one level for each command (canon_index).
            p.add_argument('name', nargs='?', help='folder or module name. Omit it to see the top level of the index.')
            group = p.add_mutually_exclusive_group()
            group.add_argument('--proofs', action='store_true', help='count statements and show unlinked matches and possible proof transfers')
            group.add_argument('--due', action='store_true',
                           help='show missing, outdated or untested descriptions and reported problems')
        if name == 'view':
            p.add_argument('element', help='full Lean name of the declaration')
            p.add_argument('--part', choices=('statement', 'explanation', 'proof', 'literature', 'approaches',
                                              'history', 'source'),
                           help='print one section. Use --part source for Lean and --part proof for the written argument.')
            p.add_argument('--full', action='store_true', help='include the written sections and approaches under this name. Use --part source separately for the Lean declaration.')
            p.add_argument('--approach', action='append', metavar='KEY',
                           help='print the full approach entry for this key. Repeat to read several entries.')
        if name == 'list':
            group = p.add_mutually_exclusive_group()
            group.add_argument('--module', help='include the named module and all modules below it')
            group.add_argument('--uses', metavar='ELEMENT', help='declarations used in this proof or definition body')
            group.add_argument('--used-by', metavar='ELEMENT', help='proofs and definition bodies using this declaration')
            group.add_argument('--used-by-statement', metavar='ELEMENT', help='users of any proof of this statement')
            group.add_argument('--about', metavar='ELEMENT', help='declarations that refer directly to ELEMENT in a statement, type, proof or body')
            group.add_argument('--remaining', action='store_true', help=REMAINS + ' An empty list alone cannot establish settlement.')
            p.add_argument('--deep', action='store_true', help='follow body dependencies recursively after the initial selection')
            p.add_argument('--units', action='store_true', help='show only units. A deep traversal still follows dependencies through steps.')
        if name == 'question':
            p.add_argument('question', help='current question ID or an earlier ID from a merge')
            p.add_argument('--history', action='store_true', help='show earlier versions and changes, even under former question IDs')
        if name == 'questions':
            # What the list of questions that every session is given leaves out (knowledge.question_lines).
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--resolved', action='store_true', help='list resolved questions with their statements')
            group.add_argument('--proposals', action='store_true',
                               help='show returned and declined proposals with the reviewer’s reasons')
        if name == 'log':
            # The log of a research that has run for days is longer than a session can read at once, so the most
            # recent changes are printed and the output says how many came before them (log). The number twenty
            # is a choice and rests on no measurement; a reader that needs more gives `--last`.
            p.add_argument('change', nargs='?', help='print the full entry for this change ID')
            p.add_argument('--last', type=int, default=20, help='how many recent changes to show (at least one)')
            p.add_argument('--full', action='store_true', help='show details of each selected change (default selection is the last 20)')
        if name == 'bibliography':
            p.add_argument('key', help='key of the entry in canon/bibliography.bib')
            p.add_argument('--sha256', metavar='HASH',
                           help='hash this command printed for the entry. With --replacement, the entry is '
                                'replaced only if it still has this hash.')
            p.add_argument('--replacement', type=Path, metavar='FILE',
                           help='file holding the complete new entry under the same key')
        if name == 'checkout':
            p.add_argument('target', type=Path, help='new or empty destination inside your session folder. '
                                                       'Relative paths start in the session folder.')
        if name == 'restore':
            p.add_argument('archived', help='ID of the archived session or the full path to its folder')
            p.add_argument('paths', nargs='*', help='archived files or folders, such as work/literature. '
                                                    'Omit them to select everything.')
            p.add_argument('--to', type=Path, metavar='FOLDER', dest='target',
                           help='copy the selected files to this new or empty folder. A session’s relative path '
                                'starts in its own folder. Without this option, the command only lists the files.')
        if name in ('prepare', 'verify'):
            p.add_argument('--expect-mb', type=int, default=None,
                           help='the peak private memory you expect the largest single compile to reach, as a '
                                'positive integer in MiB (see context/reference/lean.md)')
            # Without it the command waits until the build has ended, as a search waits for its answer
            # (reference/change-format.md, "Preparing the candidate").
            p.add_argument('--timeout', type=float, default=None,
                           help='stop waiting after this many seconds. Exit 124 means the build continues. Repeat the command to collect the result.')
    args = parser.parse_args(argv)
    try:
        if args.command in ('prepare', 'verify', 'checkout') and (args.session / 'instance.json').is_file():
            raise CanonError(args.command + ' works in a session folder; the instance folder serves the reading '
                             'commands and bibliography')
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
            # The broker's client validates the estimate or computes the default (lean_broker.build).
            return (prepare if args.command == 'prepare' else verify)(args.session, args.expect_mb, args.timeout)
        if args.command == 'checkout':
            print(json.dumps(checkout(args.session, args.target)))
            return 0
        if args.command == 'restore':
            answer = restore(args.session, args.archived, args.paths, args.target)
            if args.target is None:
                sys.stdout.reconfigure(encoding='utf-8')
                print('\n'.join(answer))
            else:
                print(json.dumps(answer))
            return 0
        if args.command == 'bibliography':
            return bibliography(args.session, args.key, args.sha256, args.replacement)
        _, _, instance = context(args.session)
        before = read_revision(instance, args.command)
        # Read once: the model is made from the index, and `view` takes an element's place in the source from it.
        index = Canon(instance).load_index()
        model = replay(instance, index)
        if args.command == 'frontier':
            text = '\n'.join([f"Root: {model['root']} · state: {root_words(model, '')} · revision {model['sequence']}", '']
                             + frontier_lines(model, board(instance, model=model)) + frontier_notes(model)
                             + ['', f"Declarations in list --remaining: {len(model['remaining'])}. {REMAINS}"]
                             + question_lines(model))
        elif args.command == 'view':
            if args.approach and (args.part or args.full):
                raise CanonError('view takes --approach <key>, which prints approach entries alone. '
                                 'Remove --part and --full, or omit --approach to read the record.')
            text = view(instance, model, args.element, args.part, args.full, index, args.approach)
        elif args.command == 'list':
            for name in (args.uses, args.used_by, args.used_by_statement, args.about):
                if name and name not in model['elements']:
                    raise no_such_element(model, name)
            text = listing(model, select(model, args), args.units, remaining=args.remaining)
        elif args.command == 'index' and args.proofs:
            if args.name:
                raise CanonError('index --proofs covers the whole library. Omit the folder or module name.')
            text = proof_inventory(instance, index, model)
        elif args.command == 'index':
            if args.due and args.name:
                raise CanonError('index takes the name of a folder or a module, or --due, and not both')
            summary = canon_index.read_summary(instance)
            text = (canon_index.due_text(model, summary, canon_index.kept_reports(instance, model['changes'])) if args.due
                    else canon_index.index_text(model, summary, args.name, head))
        elif args.command == 'question':
            text = question_view(instance, model, args.question, args.history)
        elif args.command == 'questions':
            text = '\n'.join(resolved_question_lines(model) if args.resolved else question_proposal_lines(model))
        else:
            text = log(model, args.last, args.full, args.change)
        read_revision(instance, args.command, before, model)
        sys.stdout.buffer.write((text + '\n').encode('utf-8'))
        return 0
    except (CanonError, OSError, ValueError, KeyError, RuntimeError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=True))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
