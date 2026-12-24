"""Create and operate a do-math research instance."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import time
import traceback
import uuid

from canon import (BUILD_AGAIN, EXTRACT_MODULE, EXTRACTION, WINDOWS_RESERVED, Canon, CanonError, apply_lean, apply_rearrangement,
                   apply_written, beneath_sections, build_outcome, carries_anything, check_applied,
                   check_definition_modules, confirm_matches, copy_tree, declaration_text, match_plan,
                   definition_modules, drop_modules, empty_index, ended_early, history_entry, library_modules,
                   load_candidate, load_change, module_file, name_path, needs_lean_tree, parse_record,
                   publication_conflicts, relationship_errors, supporting_files,
                   read_record, record_file, remove_derived, required_pairs,
                   separate, sha256_text, start_build,
                   statement_differences, statement_report_words, sync_tree, update_index, wait_build,
                   with_importers, withhold)
from check import (CANDIDATE_CHANGED, IDENTIFIER, PREPARED, carried_by, check_session, regular_tree, retirement_check, stays_settled,
                   taken_question_ids, tree_hashes, unaccepted, unsettled_after)
import accounting
import cleanup
from cli_adapter import provider_for_model
from launch import open_messages, send_message, worker_command
import message_hook
from coordination import (ACTIVE_STATUSES, board, claims_lock, copy_submission, pipeline_work, question_availability,
                          question_entry, repair_round, submission_folder, unseen_requests, work_entry)
from availability import (NO_NONDUPLICATIVE_WORK, availability_view, no_research_outcome, opening_since,
                          reported_availability)
from knowledge import (ROOT_QUESTION, canonical_question, carry_events, concern_targets, instance_metadata,
                       library_counts, merge_question, proof_premises, proof_version, question_aliases,
                       record_summary, render, replay, replay_stamp, root_settlement,
                       root_solved, statement_now)
from retention import capture, model_blocked, refusal, usage
from ending import CONTEXT_LIMIT, HANDED_OVER, authorize, turn_directory
from runtime_support import (INSTANCE_SCHEMA, EmergencyMemory, InstanceLock, Repeats, alive, append_lines, archive_raw,
                             archive_subagents, archive_work, available_memory,
                             copy_to_disk, file_stamp, first_commit, git, git_environment, out_of_memory,
                             popen_options, process_identity, raise_priority, read_json, read_json_cached, remove_tree,
                             remove_unfinished_writes, rename_directory, replace_file, runner_alive, session_host,
                             terminate_process, write_json, write_json_compact, write_text)
from settings import PRODUCERS, defaults, load_settings, validate
# Preload local dependencies so a long-running host cannot pick up part of a later installation.
import canon_index
import context
import lean_broker
import package
import search

SCRIPT = Path(__file__).resolve()
RUNTIME = SCRIPT.parent
SKILL = RUNTIME.parent
# The order in which waiting jobs are offered a slot (dispatch_pending).
PRIORITY = {'organizer': 0, 'review': 1, 'peer': 2, 'formalizer': 3, 'explore': 4, 'attempt': 5}


def uid(prefix):
    return prefix + uuid.uuid4().hex


def operator_questions(data, model):
    """The reason and questions of an operator publication, checked against the current research.

    The questions command checks its file with this. The runner checks the request again when it collects
    it, and once more when the request's turn to be published comes (Runner.prepare_questions), because
    a question with the same ID can be published in between."""
    if not isinstance(data, dict):
        raise ValueError('a questions file is an object with "reason" and "questions"')
    extra = sorted(set(data) - {'reason', 'questions'})
    if extra:
        raise ValueError('unknown key in a questions file: ' + ', '.join(extra))
    reason, items = data.get('reason'), data.get('questions')
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError('a questions file needs a nonempty "reason"')
    if not isinstance(items, list) or not items:
        raise ValueError('a questions file needs a nonempty "questions" array')
    taken = taken_question_ids(model)
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('each question is an object with "id", "statement" and "grounds"')
        extra = sorted(set(item) - {'id', 'statement', 'grounds'})
        if extra:
            raise ValueError('unknown key in a question: ' + ', '.join(extra))
        qid = item.get('id')
        if not isinstance(qid, str) or not IDENTIFIER.fullmatch(qid):
            raise ValueError('Question IDs must start with an ASCII letter or digit and can contain only '
                             f'ASCII letters, digits, hyphens and underscores. The file contains an invalid question id: {qid!r}')
        if qid.upper() in WINDOWS_RESERVED:
            raise ValueError(f'Question id {qid} is a reserved filename. Choose another ID.')
        if qid.casefold() == ROOT_QUESTION:
            raise ValueError('q0 is the root question. The runner creates it automatically. Choose a different ID.')
        if qid.casefold() in seen:
            raise ValueError('duplicate question id: ' + qid)
        if qid.casefold() in taken:
            raise ValueError('question id already names a question or a question alias: ' + qid)
        for key in ('statement', 'grounds'):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ValueError(f'question {qid} needs a nonempty "{key}"')
        seen.add(qid.casefold())
    return reason, [{'id': q['id'], 'statement': q['statement'], 'grounds': q['grounds']} for q in items]


def operator_descriptions(folder):
    """The descriptions an operator publication carries, each text checked in its form (canon_index).

    `folder` holds descriptions/modules/<Module path>.md and descriptions/folders/<Folder path>.md, as a
    candidate does. The describe command checks its folder with this, and the runner checks the copy the
    command made when it collects the request and again when the request's turn comes (prepare_descriptions).
    Whether each name is a module or a folder of the canon is asked by the command, of the canon as it is
    then; at publication a description whose module or folder is gone is left out."""
    folder = Path(folder)
    if not (folder / 'descriptions').is_dir():
        raise ValueError(f'{folder} holds no descriptions/ folder. Set --folder to the directory that contains descriptions/. '
                         'Place the files under descriptions/modules/ or descriptions/folders/.')
    try:
        described = canon_index.candidate_descriptions(folder)
    except CanonError as exc:
        raise ValueError(str(exc)) from None
    if not (described['modules'] or described['folders']):
        raise ValueError(f'{folder / "descriptions"} holds no description files under modules/ or folders/. '
                         'Use a separate path component for each part of the name. '
                         'For example, put the description of module Lib.A.B in modules/Lib/A/B.md.')
    return described


@contextmanager
def operator_request(instance, rid, copy):
    """Keep the copy if the runner could already have seen its request."""
    path = instance / 'control/requests' / (rid + '.json')
    try:
        yield path
    except BaseException:
        try:
            path.stat()
        except FileNotFoundError:
            remove_tree(copy)
        raise


def intake_hold(state):
    """Whether an intake holds back new attempts, explorations and formalizers: while an intake that the runner has
    collected has not ended (Runner.advance_intake)."""
    return any(intake['ended_at'] is None for intake in state.get('intakes', ()))


def submission_children(pipelines):
    """Group submitted parts, repairs and reconciliations by submission.task.

    Keep siblings in the order they appear in pipelines.
    """
    below = {}
    for pipeline in pipelines.values():
        above = (pipeline.get('submission') or {}).get('task')
        if above:
            below.setdefault(above, []).append(pipeline['id'])
    return below


def intake_chain(pipelines, pid, *, children=None):
    """List a pipeline and all its descendants in breadth-first order.

    An intake waits for the entire chain before assigning the next part.
    The peer for a whole investigation waits only for the descendants
    (awaited_submissions). A review queues its follow-ups before its pipeline
    reaches the final stage, so a completed chain cannot grow.
    """
    below = submission_children(pipelines) if children is None else children
    chain, place = [pid], 0
    while place < len(chain):
        chain += below.get(chain[place], [])
        place += 1
    return chain


def intake_view(state):
    """What `status` shows of the intakes that the runner has collected, or None while it has collected none:
    whether new attempts, explorations and formalizers are held, and for each intake its parts, each with its
    status and the stage of the part's pipeline and of each repair that descends from it (intake_chain)."""
    intakes = state.get('intakes')
    if not intakes:
        return None
    shown = []
    children = None
    for intake in intakes:
        parts = []
        for part in intake['parts']:
            chain = []
            if part['pipeline']:
                if children is None:
                    children = submission_children(state['pipelines'])
                chain = intake_chain(state['pipelines'], part['pipeline'], children=children)
            parts.append({'folder': part['folder'],
                          'status': ('done' if part['done_at'] is not None else
                                     'in_progress' if part['pipeline'] else
                                     # A part that an operator withdrew before it was given (Runner.ingest_inputs).
                                     'withdrawn' if intake.get('withdrawn') else 'waiting'),
                          'pipelines': {pid: state['pipelines'][pid]['stage'] for pid in chain},
                          'done_at': part['done_at']})
        shown.append({'request': intake['request'], 'reason': intake['reason'], 'at': intake['at'],
                      'ended_at': intake['ended_at'], 'parts': parts})
    return {'held': intake_hold(state), 'intakes': shown}


def git_blob(instance, commit, path):
    """The bytes of the file `path` of an instance's repository at `commit`, as Git holds them, or None where the
    commit has no such file. runtime_support.git gives text without its last line end, and a text found here is
    compared by the identity of its bytes (text_in_history)."""
    result = subprocess.run(['git', '-C', str(instance), 'show', f'{commit}:{path}'], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=git_environment(), **popen_options())
    return result.stdout if result.returncode == 0 else None


def text_in_history(instance, path, sha):
    """(commit, bytes) of the latest version of the file `path` of an instance's repository whose SHA-256 is `sha`,
    or None where none is found.

    A publication commits the canon (Runner.publish), so the text that a candidate was written against, whose
    identity its receipt holds (canon.text_bases), stands in the commit of the publication that wrote it. The
    material of a reconciliation gives it to the peer (Runner.write_reconciliation). It is a help for that peer and
    nothing depends on it, so a history that cannot be read gives None."""
    try:
        for commit in git(instance, 'log', '--format=%H', '--', path).split():
            data = git_blob(instance, commit, path)
            if data is not None and hashlib.sha256(data).hexdigest() == sha:
                return commit, data
    except (OSError, RuntimeError):
        pass
    return None


def revision_commit(instance, revision):
    if revision == 0:
        return first_commit(instance)
    for path in (Path(instance) / 'knowledge/events').glob('*.json'):
        if read_json(path).get('sequence') == revision:
            return git(instance, 'log', '-1', '--format=%H', '--', f'knowledge/events/{path.name}') or None
    return None


def check_descriptions(instance, descriptions, revision, present):
    """Compare each proposed text with both the description read by its author and the one it would replace."""
    if revision == present:
        return
    commit = revision_commit(instance, revision)
    if not commit:
        raise ValueError(f'Cannot read descriptions at revision {revision}. Read the current index and try again.')
    path = 'canon/descriptions.json'
    before = json.loads(git(instance, 'show', f'{commit}:{path}')) if git(instance, 'ls-tree', commit, path) else {}
    current = canon_index.read_summary(instance)
    for key in canon_index.KINDS.values():
        for name, text in descriptions[key].items():
            base = before.get(key, {}).get(name, {}).get('text')
            now = current[key].get(name, {}).get('text')
            if now not in (base, text.rstrip('\n')):
                raise ValueError(f'The description of {name} ({key}) changed since revision {revision}. '
                                 'Read the current text, combine the edits and resubmit at the revision you read.')


def declaration_in_history(instance, name, sha, revision):
    """(commit, text) of the declaration `name` as the canon held it at the index revision `revision`, where its
    text then had the identity `sha`; None otherwise.

    The receipt of `prepare` names the revision of the index it was made on and the identity of the text of each
    declaration whose proof the candidate replaces (canon_tool.build_candidate). The Lean sources change only with a
    publication that builds, which gives the index its sequence as revision (canon.update_index), so the sources of
    that revision are those of the commit of that publication, or of the first commit for revision 0. As for
    text_in_history, what cannot be read gives None."""
    try:
        commit = revision_commit(instance, revision)
        if commit is None or sha is None:
            return None
        entry = json.loads(git_blob(instance, commit, 'canon/index.json'))['entries'].get(name)
        if not entry or entry['source_sha'] != sha:
            return None
        source = git_blob(instance, commit, 'canon/lean/' + entry['file']).decode('utf-8').replace('\r\n', '\n')
        return commit, declaration_text(source, entry['span'])
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError):
        return None


def awaited_submissions(state, job):
    """List the unfinished pipelines that must finish before this peer can start.

    A producer can submit a part while the investigation continues. The peer
    for the whole task needs to know what each submission actually published,
    including any repairs and reconciliation. Wait without reserving a slot so
    those jobs can run. A submission's own peer has no descendants to wait for
    because its review has yet to start.
    """
    if job['role'] != 'peer' or not job['pipeline']:
        return []
    pipelines = state['pipelines']
    return [pid for pid in intake_chain(pipelines, job['pipeline'])[1:] if pipelines[pid]['stage'] != 'done']


def schedule_view(state):
    """Show which submissions each deferred peer still needs."""
    deferred = [{'job': job['id'], 'pipeline': job['pipeline'], 'awaits': awaited}
                for job in state['jobs'].values() if job['status'] == 'pending'
                for awaited in [awaited_submissions(state, job)] if awaited]
    return {'deferred_peers': deferred}


def in_index(index, described):
    """The names of descriptions that are modules and folders of an index, and the names that are neither:
    ({'modules': [...], 'folders': [...]}, [...])."""
    existing = {'modules': set(index['modules']), 'folders': set(canon_index.folders_of(index['modules']))}
    return ({key: sorted(name for name in described[key] if name in existing[key]) for key in existing},
            sorted(name for key in existing for name in described[key] if name not in existing[key]))


def finished_before_reconsideration(session, end_check):
    """Decide whether to send an interrupted producer's work directly to a peer.

    A producer can spend a whole resumed turn developing the argument further.
    An interruption in that turn usually calls for a successor. Make an exception
    only when the files still show a normal ending in the preceding turn.

    * The host recorded an ordinary request to reconsider. Its round number
      identifies the next turn, even if the host died before launching it.
      A warning about space rules out this exception as soon as the host records
      it, even if the producer never receives it. An unavailable resumption has
      its own authorization and also falls outside this exception.
    * The preceding CLI invocation exited successfully. A turn that reached the
      response limit can also prompt a resumption, but its response was lost.
    * The outcome dates from that invocation. Check for the report it names
      under output/, defaulting to report.md. Only the outcome needs to be
      new. Copies can have fresh timestamps, so reject an outcome identical
      to any predecessor's.
    * Nothing under output/, including the directory itself, has a modification
      time later than the request. This check can miss copies that preserve old
      timestamps, changes confined to work/ and submissions made separately.

    If we cannot verify the evidence, return False so Runner.finish can pass the
    task to another producer.
    """
    try:
        request = end_check.get('request') or {}
        if (end_check.get('authorization') or {}).get('basis') != 'interrupted' or 'context' in request:
            return False
        session = Path(session)
        output = session / 'output'
        before = read_json(turn_directory(session, request['round'] - 1) / 'turn-termination.json')['result']
        outcome = read_json(output / 'outcome.json')
        if before['exit_code'] != 0 or 'disposition' in outcome:
            return False
        report = output / outcome.get('report', 'report.md')
        if not report.is_file() or output.resolve() not in report.resolve().parents:
            return False
        for folder in read_json(session / 'input.json')['task'].get('continues', ()):
            earlier = Path(folder) / 'output/outcome.json'
            if earlier.is_file() and read_json(earlier) == outcome:
                return False
        if (output / 'outcome.json').stat().st_mtime < before['invocation_started_at']:
            return False
        asked = (session / 'end-request.json').stat().st_mtime_ns
        return all(path.stat().st_mtime_ns <= asked for path in (output, *output.rglob('*')))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return False


def initialize(instance, root_file, canon_folder, root_declaration, settings_file=None, *, check_challenge=False):
    """Create an instance whose root is fixed in Lean.

    Read Challenge.lean or the research modules from canon_folder, the records for public elements
    from canon_folder/records/ and bibliography.bib if present. Compile the library through
    the instance's broker and build its structural index. Validation can fail after copying
    the files. Only the first commit completes initialization."""
    from lean_broker import Paths, end_brokers
    instance = Path(instance).resolve()
    root = Path(root_file).read_bytes()
    try:
        stated = root.decode('utf-8-sig').strip()
    except UnicodeDecodeError:
        # A root file in another encoding is refused with the sentence of an empty one, which names both
        # requirements. The error of the decoding names no file, and init reads several files.
        stated = ''
    if not stated:
        raise ValueError('the root statement must be nonempty UTF-8')
    source = Path(canon_folder).resolve()
    problem = source / 'Challenge.lean'
    challenge = problem.read_text(encoding='utf-8-sig') if problem.is_file() else None
    if challenge is None:
        if check_challenge:
            raise ValueError('--check-challenge requires Challenge.lean in the canon folder.')
        if not (source / 'lean').is_dir():
            raise ValueError('the canon folder needs lean/ with the modules that state the root or Challenge.lean')
    for folder in (source / 'lean', source / 'records'):
        if instance.is_relative_to(folder.resolve()):
            raise ValueError(f'The instance path {instance} is inside {folder}. '
                             'Choose a new path outside the folders that init copies.')
    tops = sorted({p.relative_to(source / 'lean').parts[0].removesuffix('.lean')
                   for p in (source / 'lean').rglob('*.lean')})
    if challenge is not None:
        library, _, theorem = root_declaration.partition('.')
        if not re.fullmatch('[A-Za-z][A-Za-z0-9_]*', library) or not theorem or library in ('Challenge', 'Solution'):
            raise ValueError('Give a qualified root name such as OddSum.sum_eq_square for Challenge.lean.')
        working = package.challenge_modules(challenge, library)
        for file in working:
            if (source / 'lean' / library / file).exists():
                raise ValueError(f'Challenge.lean supplies {library}/{file}. Remove the duplicate from lean/.')
        tops = sorted(set(tops) | {library})
    if not tops:
        raise ValueError('The lean/ folder contains no .lean files. Include the modules that state the root.')
    if len(tops) != 1:
        raise ValueError('The canon needs one top-level library name. Found ' + ', '.join(tops))
    library = tops[0]
    if settings_file:
        try:
            given = read_json(settings_file)
        except ValueError as exc:
            # A file that is not UTF-8 or not JSON. The error of the reading names no file, and init reads several.
            raise ValueError(f'the settings file {settings_file} is not UTF-8 JSON: {exc}') from None
        config = validate(given)
    else:
        config = defaults()
    # A session whose server does not start begins its turn without the tool and says nothing, so a
    # server that cannot be started is refused here. The default names the literature server.
    absent = [f'{name} ({server["command"]})' for name, server in config['mcp_servers'].items()
              if 'command' in server and not shutil.which(str(server['command']))]
    if absent:
        raise ValueError('mcp_servers names a command that was not found: ' + ', '.join(absent)
                         + '. Check the executable path for each missing server. If the user agrees to run '
                           'without any attached servers, set "mcp_servers" to {}. Sessions will still have '
                           'shell and network access.')
    instance.mkdir(parents=True, exist_ok=False)
    for name in ('knowledge/events', 'knowledge/changes', 'knowledge/reviews', 'knowledge/organizations',
                 'sessions', 'runner', 'control/inputs', 'control/requests', 'canon'):
        (instance / name).mkdir(parents=True)
    canon = Canon(instance)
    # Copied without the read-only flag that a file of the canon folder can carry (shutil.copyfile), as the
    # bibliography is below. Windows refuses to replace or to remove a file with that flag: a publication could
    # not put the root's proof into its module and its record (canon.sync_tree, canon.apply_written), and a
    # command of a session could not remove its copy of the module root to make the next one (canon.copy_tree).
    if (source / 'lean').is_dir():
        shutil.copytree(source / 'lean', canon.lean, copy_function=shutil.copyfile)
    if challenge is not None:
        write_text(canon.root / 'Challenge.lean', challenge)
        for file, body in working.items():
            package.write_text(canon.lean / library / file, body)
    if (source / 'records').is_dir():
        shutil.copytree(source / 'records', canon.records, copy_function=shutil.copyfile)
    if (source / 'bibliography.bib').is_file():
        shutil.copyfile(source / 'bibliography.bib', canon.bibliography)
    (instance / 'root.md').write_bytes(root)
    write_json(instance / 'settings.json', config)
    write_text(instance / '.gitignore', '/sessions/\n/runner/\n/control/\n')
    state = {'schema': INSTANCE_SCHEMA, 'sessions': {}, 'pipelines': {}, 'jobs': {}, 'blocks': {},
             'attempt_launches': 0,
             'attempt_availability_epoch': 0, 'attempt_dispatch_gate': None,
             'explore_requested': False, 'complete': False,
             'processed_concerns': [], 'processed_conflicts': [], 'publication': None, 'publish_queue': [],
             'seen_requests': [], 'last_error': None, 'finished': False}
    write_json(instance / 'runner/state.json', state)
    records = {}
    for p in (sorted(canon.records.rglob('*.md')) if canon.records.is_dir() else ()):
        name = p.relative_to(canon.records).as_posix()
        try:
            text = p.read_text(encoding='utf-8-sig')
        except UnicodeDecodeError:
            # The error of the decoding names no file, and the canon folder holds a record for every declaration.
            raise ValueError(f'{name}: the record is not UTF-8') from None
        records[name[:-3]] = parse_record(text, name)
    stage = instance / 'runner/stage-genesis/lean'
    copy_tree(canon.lean, stage)
    modules = [module for module, _ in library_modules(stage, library)]
    paths = Paths(instance)
    try:
        build = start_build(instance, stage, library, 'operator', config['lean']['calibration_expect_mb'],
                            modules, required_pairs(records))
        outcome = wait_build(instance, build)
        if not outcome['ok']:
            # Include each available compiler exit code alongside the broker status. A failed
            # build can also end without a compiler verdict (reference/lean.md).
            raise ValueError('The initial build failed. Check the build status and any compiler messages below. '
                             'Keep the partial instance separate. Once you have fixed the problem, '
                             'run init with a new destination.\n' + '\n'.join(
                f"{e['module'] or 'build'}: {e['status']}"
                + (f" (exit code {e['exit_code']})" if e.get('exit_code') is not None else '')
                + f" {e.get('reason') or ''} {e['output']}" for e in outcome['errors']))
        index = update_index(empty_index(), outcome['rows'], outcome['pairs'], stage, 0, modules=modules)
        checked = check_applied(empty_index(), index, {'replace': [], 'retire': []}, records, lambda name: False,
                                config['lean']['allowed_axioms'])
        if not checked['errors']:
            pairs = match_plan(index, checked['added'], records)
            if pairs:
                comparison = start_build(instance, stage, library, 'operator', config['lean']['calibration_expect_mb'],
                                         [], pairs, targets=[], index=index)
                confirm_matches(index, pairs, wait_build(instance, comparison))
        entry = index['entries'].get(root_declaration)
        if entry is None or entry['kind'] != 'theorem' or not entry['prop']:
            checked['errors'].append(f'the root declaration {root_declaration} is not a theorem of the canon')
        elif entry['lean_proof'] != 'sorry' or (records.get(name_path(root_declaration)) or {}).get('sections', {}).get('Proof'):
            # The research is what proves or refutes the root, and the frontier begins at a root without a proof.
            checked['errors'].append(f'the root declaration {root_declaration} already has a proof. '
                                     'Use `by sorry` for the initial Lean proof and omit "## Proof" from the record.')
        else:
            fixed = package.definition_modules(stage, library, entry['module'])
            problems = package.proof_problems(index, config['lean']['allowed_axioms'], fixed)
            if problems:
                checked['errors'].append(
                    'The root imports these local modules directly or indirectly: ' + ', '.join(fixed) +
                    '. Their files must stay unchanged. Finish their proofs using only allowed axioms or '
                    'move the open work outside these imports before initialization.')
                checked['errors'].extend(problems)
        if checked['errors']:
            raise ValueError('Initialization stopped after the build. Do not start the runner in this folder. '
                             'Correct the source files and run init with a new destination.\n' + '\n'.join(checked['errors']))
        if challenge is not None:
            if entry['module'] != library + '.Root' or any(
                    e['module'] == entry['module'] and name != root_declaration
                    for name, e in index['entries'].items()):
                raise ValueError('Place only the root theorem after the marker in Challenge.lean.')
            package.checked_challenge(instance, challenge, root_declaration, index,
                                      config['lean']['calibration_expect_mb'], stage.parent / 'challenge')
    finally:
        # No session exists yet; the runner starts the broker it needs when it runs. The broker is gone
        # before this command returns or refuses, so that a refused instance's folder can be removed at once:
        # a process that is still ending keeps its log file open. A broker writes its receipt some seconds
        # after it was started, and the build above refuses when none is alive at the end of its wait
        # (lean_broker.ensure_broker): the broker it started has no receipt then. So the brokers that this
        # command started are ended as well, by the function with which the finalize pipeline ends its own
        # (lean_broker.end_brokers).
        end_brokers(paths)
    remove_tree(instance / 'runner/stage-genesis')
    write_json(canon.index, index)
    write_json(canon.root / 'records.json', record_summary(instance, index))
    write_json(instance / 'instance.json', {'schema': INSTANCE_SCHEMA, 'root_sha256': hashlib.sha256(root).hexdigest(),
                                            'root': root_declaration, 'library': library,
                                            'root_statement_hash': entry['statement_hash']})
    render(instance, replay(instance), [])
    git(instance, 'init')
    # With -f, as in the commit of a publication (Runner.publish): Git leaves out of `add` what an ignore rule
    # names, and such a rule can stand in a .gitignore that came with the canon folder or in the Git configuration
    # of whoever runs init. The first commit is what the lock on the definition modules and the check of a settled
    # root read the index and the files of the modules from (canon.definition_modules, Runner.check_root).
    git(instance, 'add', '-f', '--', 'root.md', 'settings.json', 'instance.json', '.gitignore', 'knowledge', 'canon')
    git(instance, 'commit', '-m', 'Initialize autonomous mathematical research')
    protected = {module: [] for module in fixed}
    for name, item in sorted(index['entries'].items()):
        if item['module'] in protected:
            protected[item['module']].append(name)
    return protected


class Runner:
    def __init__(self, instance, skill=SKILL):
        self.instance = Path(instance).resolve()
        self.skill = Path(skill).resolve()
        if not (self.instance / '.git').is_dir():
            raise ValueError(f'{self.instance} has no Git repository of its own (no .git folder). '
                             'Check the instance path. If init stopped before creating the repository, '
                             'follow operator/start.md to inspect the partial folder and run init at a new path.')
        metadata = instance_metadata(self.instance)
        fixed = Canon(self.instance).load_index()['entries'].get(metadata.get('root'), {}).get('statement_hash')
        if (fixed != metadata['root_statement_hash']
                or hashlib.sha256((self.instance / 'root.md').read_bytes()).hexdigest() != metadata['root_sha256']):
            raise ValueError('The root statement changed. Check root.md and the root entry in canon/index.json '
                             'against the first commit. A different problem requires a new instance.')
        self.settings = load_settings(self.instance)
        self.state_path = self.instance / 'runner/state.json'
        self.state = self.read_state()
        self.identity = process_identity(os.getpid())
        self.hosts = {}
        self.broker = None
        self.broker_attempt = 0
        self.build_seen = None  # the build of a publication whose record this runner has read (advance_build)
        self.no_broker = None  # the event of a publication that found no broker for its build (advance_build)
        self.unknown_requests = set()  # the requests of a kind that this runner does not know (ingest_inputs)
        self.reserve = None
        self.read_research()
        self.last_board = None
        self.settings_stamp = None
        self.archiver = None
        self.archive_due = False

    def read_state(self):
        state = read_json(self.state_path)
        if state.get('schema') != INSTANCE_SCHEMA:
            raise ValueError('The saved runner state does not match this instance format. '
                             'Keep the files intact and use the original instance with its matching runtime.')
        return state

    def read_research(self, index=None):
        """Read the research anew (knowledge.replay). `index` is the canon's index where the caller holds it.

        The model from before is let go first: held through the reading, the runner would carry two models of
        the research at once. Before the reading begins, the runner notes the value by which it is told later
        whether anything that a replay reads has changed since (knowledge.replay_stamp). Where the value cannot
        be taken it is None, which no value taken later equals (held_research).

        The allowed axioms are those of the settings in force. So an edit of settings.json that the runner
        rejects (reload_settings) does not change which statements are formal, and one that cannot be parsed
        does not end the runner here."""
        self.model = None
        try:
            self.read_at = replay_stamp(self.instance)
        except OSError:
            self.read_at = None
        self.model = replay(self.instance, index, self.settings['lean']['allowed_axioms'])

    def held_research(self):
        """The model this runner holds, read anew first where something that a replay reads has changed since
        the reading of that model began (read_research), or where that cannot be told."""
        try:
            stands = replay_stamp(self.instance) == self.read_at
        except OSError:
            stands = False
        if not stands:
            self.read_research()
        return self.model

    def save(self):
        # Without indentation (write_json_compact): the state holds every session the instance has had, so in
        # a long run it is megabytes, and it is written whole at each step of a launch, a collection and a
        # publication.
        try:
            write_json_compact(self.state_path, self.state)
        except MemoryError:
            if self.reserve is None or not self.reserve.release():
                raise
            write_json_compact(self.state_path, self.state)

    def session_dir(self, sid):
        return self.instance / 'sessions' / sid

    def active(self):
        return [(sid, s) for sid, s in self.state['sessions'].items() if s['status'] in ACTIVE_STATUSES]

    def enqueue(self, role, task, pipeline=None, key=None, *, save=True):
        key = key or uid('j')
        exists = key in self.state['jobs']
        self.state['jobs'].setdefault(key, {'id': key, 'role': role, 'task': task, 'pipeline': pipeline,
                                           'status': 'pending', 'session': None, 'retries': 0, 'not_before': 0})
        if save and not exists:
            self.save()
        return key

    def producer(self, role, task=None):
        pid = uid('p')
        self.state['pipelines'][pid] = {'id': pid, 'role': role, 'stage': 'producing', 'producer': None,
                                         'peer': None, 'review': None, 'record': None,
                                         'element': (task or {}).get('element'), 'previous_peers': []}
        # enqueue saves the state, the new pipeline with it: the job's key is new with the pipeline's ID.
        return self.enqueue(role, task or {}, pid, pid + ':producer')

    def submission_source(self, name, folder, submission, fill=None):
        """The folder that holds a submission for its peer: sessions/<ID>/ with a new session ID, laid out as the
        folder of a producing session is. It holds a copy of `folder` as output/, an empty inbox/, and
        submission.json, which says who submitted the work, of which task, why, under which `name`
        (take_submission) and when. Returns the ID.

        With `fill`, the output/ is not copied from a folder: fill(output) writes it, as the material of a
        reconciliation is written (queue_reconciliation).

        The copy is made through to the disk as a candidate is frozen (copy_to_disk). Where any of the three
        fails, as the copy does on a full disk or a file that another process holds past the retries of the copy,
        the folder made here is removed and the error goes on: left behind, it would be one more under sessions/
        at each try."""
        sid = uid('s')
        source = self.session_dir(sid)
        source.mkdir()
        try:
            if fill is None:
                shutil.copytree(folder, source / 'output', copy_function=copy_to_disk)
            else:
                fill(source / 'output')
            (source / 'inbox').mkdir()
            write_json(source / 'submission.json', {**submission, 'request': name, 'at': time.time()})
        except BaseException:
            remove_tree(source)
            raise
        return sid

    def take_submission(self, name, sid, submission, pid=None):
        """Give a submission to a peer of a pipeline of its own, which then goes the way of every other: the peer
        makes a candidate, a review judges it, and the runner publishes it.

        A submission is work that a producing session gave a peer while its task goes on, work that an organizer
        gave one because its own change may not carry it (coordination.submit), what a review wants repaired
        (queue_repairs), or work that the operator gave one (main, `submit`, and each part of an intake,
        advance_intake). The pipeline that a producing task's work reaches a peer by stays with the task until the
        task ends (finish), so a submission has a pipeline of its own, and the task that it comes from is not
        touched.

        The source of the peer is the folder `sid`, which submission_source made. No session ran there, and the
        state has no session of that ID. The pipeline names the folder as its producer and is at the stage `peer`
        from the start. Its producing job is done from the start, with no session, so that what reads the
        producing job of a pipeline finds one (coordination.board, coordination.updates). Its role `submission`
        becomes the `producer_role` of the change that is published from it (prepare_publication).

        The pipeline, its two jobs and `name` recorded as seen go to the disk in one save, made by enqueue. A
        runner that ends before that save takes the submission again, and the folder that it made for it is left
        unnamed beside the others under sessions/.

        `name` is the file name of the request, or the name that queue_repairs gives what a review wants
        repaired, or advance_intake a part. `submission` holds `by`, `role`, `task` and `reason`: who submitted the
        work, in which role, the pipeline of the task it comes from, which is None for the work of an organizer, of
        the operator and of a comprehensive review, and why. `pid` is the ID of the new pipeline
        where the caller has chosen it, so that what it records of the pipeline goes to the disk in the same save."""
        pid = pid or uid('p')
        self.state['pipelines'][pid] = {'id': pid, 'role': 'submission', 'stage': 'peer', 'producer': sid,
                                         'peer': None, 'review': None, 'record': None, 'element': None,
                                         'previous_peers': [], 'submission': submission}
        self.state['jobs'][pid + ':producer'] = {'id': pid + ':producer', 'role': 'submission', 'task': {},
                                                 'pipeline': pid, 'status': 'done', 'session': None, 'retries': 0,
                                                 'not_before': 0}
        self.state['seen_requests'].append(name)
        self.enqueue('peer', {'source': str(self.session_dir(sid)), 'source_role': 'submission', 'element': None, 'work': None,
                              'question': None, 'submission': dict(submission)}, pid, pid + ':peer')

    def selection(self, role, job=None):
        """Choose an available model for this job, or return None if all are blocked.

        A model refusal affects only the job that encountered it. Prefer models
        that have never refused this job, in the configured order. If none are
        available, try the model whose last refusal was longest ago. This lets
        the job continue without waiting for a different provider to reset.

        Retries and handovers keep the job ID. Its sessions run in sequence,
        so their start times also order the refusals.
        """
        now = time.time()
        listed = self.settings['roles'].get(role, self.settings['models'])
        last = {}
        # Refusal history matters only when the job has a choice of models.
        for s in (self.state['sessions'].values() if job and len(listed) > 1 else ()):
            if s.get('job') == job['id'] and (s.get('refusal') or {}).get('reason') == 'model_refusal':
                last[s['model']] = max(last.get(s['model'], 0), s['started_at'])
        # Stable sorting preserves the configured preference order for ties.
        for item in sorted(listed, key=lambda item: (item['model'] in last, last.get(item['model'], 0))):
            if not model_blocked(self.state['blocks'], provider_for_model(item['model']), item['model'], now):
                return item
        return None

    def make_pack(self, sid, job):
        from context import assemble
        if job['role'] == 'organizer' and not job['task'].get('batch_frozen'):
            # The published changes that no organizer has answered for, which made this one due (populate). They
            # are the account of what set the organizer off, and nothing in its work: it studies the research as
            # a whole, these changes on the same footing as every other. Once its output is published they count
            # as answered for, and the log prints what it wrote above them (publish, knowledge.organization_event).
            # Fixed at the first launch, so a replacement organizer answers for the same changes.
            job['task']['batch'] = [c for c in self.model['changes'] if c not in self.model['organized']]
            job['task']['batch_frozen'] = True
        task = job['task']
        if job['role'] == 'review' and 'concern_targets' not in task:
            replacements = set(task.get('replacements', ())) if task['kind'] == 'candidate' else None
            assigned = {}
            for cid, concern in self.model['concerns'].items():
                if replacements is None and cid not in task['concerns']:
                    continue
                names = [name for key, name, statement in concern_targets(concern)
                         if concern['by_target'][key] != 'cleared'
                         and (replacements is None or name in replacements and not statement)]
                if names:
                    assigned[cid] = list(dict.fromkeys(names))
            task['concern_targets'] = assigned
        return assemble(self.skill, self.instance, self.session_dir(sid), job['role'],
                        job['task'], job['pipeline'], self.model['sequence'], self.settings)

    def dispatch(self, key):
        def require_reserve():
            # A retry can save the state while leaving the reserve empty.
            # Return to the recovery loop before starting any more work.
            if self.reserve is not None and self.reserve.buffer is None:
                raise MemoryError

        require_reserve()
        job = self.state['jobs'][key]
        # A job whose last session handed its task over continues work that is under way (hand_over): its
        # description of its work or its question is on the board already. What holds back, assigns or counts a
        # new attempt or exploration passes it by; the hold of an intake does not, and dispatch_pending asks it first (held).
        continuing = bool(job['task'].get('continues'))
        if job['role'] == 'attempt' and not continuing and not self.attempt_dispatch_ready():
            return False
        selected = self.selection(job['role'], job)
        if selected is None:
            return False
        sid = uid('s')
        session = self.session_dir(sid)
        session.mkdir()
        for name in ('output', 'work', 'inbox'):
            (session / name).mkdir()
        if continuing and job['role'] in PRODUCERS:
            # The board reads a producer's description of its work and its question from the declaration of the
            # session that its pipeline names as producer (coordination.board), and that is this session from
            # here on. A peer's description stays with the pipeline through previous_peers. The declaration is
            # written through to the disk, as the one of an explorer is below: the state saved below names this
            # session as the producer, and from then on the runner and every coordination command parse this
            # file. After a loss of power it must not stand there without its content.
            held = Path(job['task']['continues'][-1]) / 'declaration.json'
            if held.exists():
                write_json(session / 'declaration.json', read_json(held))
        if job['role'] == 'explore' and not continuing:
            # The root question is never left free while an explorer launches: the runner assigns
            # it, under the coordination lock, so no explorer choosing at the same moment takes it.
            try:
                with claims_lock(self.instance):
                    # A runner can stop after saving an assignment but before recording
                    # the new session. Replace all such provisional assignments in the
                    # same save as this launch. A successor keeps its task's question.
                    for waiting in self.state['jobs'].values():
                        if (waiting['role'] == 'explore' and waiting['status'] == 'pending'
                                and not waiting['task'].get('continues')):
                            waiting['task'].pop('question', None)
                    free = self.question_view(launching=True)['free']
                    # The research as this explorer is launched into it, kept with the job until the explorer
                    # ends: should it take none of these questions, they are the ones it can have left
                    # (finish_no_research).
                    job['questions_met'] = {'sequence': self.model['sequence'], 'free': free}
                    if ROOT_QUESTION in free:
                        job['task']['question'] = ROOT_QUESTION
                        now = time.time()
                        write_json(session / 'declaration.json',
                                   {'question': {'id': ROOT_QUESTION, 'at': now, 'by': 'runner'}, 'at': now})
                    # Other sessions' question commands read the saved state, so the assignment is saved
                    # before the lock is released.
                    self.save()
            except RuntimeError:
                # Sessions' coordination commands held the lock past its wait. The launch is left to a
                # later pass rather than ending the runner, and its empty session folder goes with it,
                # removed as the runner removes every other folder (remove_tree): Windows refuses a folder
                # that another program holds for a moment, and that refusal would end the runner as well.
                remove_tree(session)
                return False
        if job['role'] == 'peer' and job['pipeline']:
            # The parent peer waits for all submissions and their follow-ups (awaited_submissions).
            # intake_chain lists siblings before descendants. Each source's submission.json names its
            # parent pipeline in task. A null change means this pipeline published nothing.
            pipelines = self.state['pipelines']
            submitted = [{'pipeline': pid, 'source': str(self.session_dir(pipelines[pid]['producer'])),
                          'by': pipelines[pid]['submission']['by'], 'role': pipelines[pid]['submission']['role'],
                          'change': pipelines[pid]['record']}
                         for pid in intake_chain(pipelines, job['pipeline'])[1:]]
            if submitted:
                job['task']['submitted'] = submitted
        self.make_pack(sid, job)
        provider = provider_for_model(selected['model'])
        # A worker of either CLI runs the hook that hands it messages while a turn runs (launch.py).
        open_messages(session)
        s = {'id': sid, 'role': job['role'], 'job': key, 'status': 'starting',
             'model': selected['model'], 'effort': selected['effort'], 'provider': provider,
             'started_at': time.time(), 'host': None, 'cli': None, 'record': None}
        self.state['sessions'][sid] = s
        job.update(status='running', session=sid)
        if job['pipeline']:
            pipeline = self.state['pipelines'][job['pipeline']]
            if job['role'] in PRODUCERS:
                # The board shows a formalizer's element from its pipeline (coordination.board), so nothing is
                # declared for it here.
                pipeline['producer'] = sid
            else:
                pipeline[job['role']] = sid
        if job['role'] in ('attempt', 'explore') and not continuing:
            # One spacing for both roles: the next attempt or exploration waits for launch_interval.
            self.state['last_launch'] = time.time()
        if job['role'] == 'attempt' and not continuing:
            # Every explore_every-th attempt launch requests an exploration.
            self.state['attempt_launches'] += 1
            if self.state['attempt_launches'] % self.settings['explore_every'] == 0:
                self.state['explore_requested'] = True
            gate = self.state['attempt_dispatch_gate']
            if gate and gate['mode'] == 'reassess':
                gate['probe_session'] = sid
        elif job['role'] == 'attempt':
            gate = self.state['attempt_dispatch_gate']
            if gate and gate['probe_session'] and self.state['sessions'][gate['probe_session']]['job'] == key:
                gate['probe_session'] = sid
        elif job['role'] == 'explore' and not continuing:
            self.state['explore_requested'] = False
        self.save()
        require_reserve()
        try:
            command = worker_command(self.settings['cli'][provider], selected['model'], selected['effort'], session,
                                     self.settings['mcp_servers'])
            launch = {'runner': self.identity, 'command': {'argv': command.argv, 'cwd': str(command.cwd)}}
            # Every role is supervised by its host across turns: after a turn has ended the session is asked
            # whether it has finished, and it ends on its own decision (ending.py). The role in the policy tells
            # the host which text a resumed turn is given, and whether the output goes to the transport check
            # before a decision to end counts.
            launch['end_check'] = {'maximum': self.settings['max_end_resumptions'],
                                   'resume_guidance': str(self.skill / 'resume'),
                                   'instance': str(self.instance), 'role': job['role'],
                                   'provider': provider, 'model': selected['model'], 'effort': selected['effort'],
                                   'executable': self.settings['cli'][provider],
                                   'mcp_servers': self.settings['mcp_servers'],
                                   'retry_seconds': self.settings['retry_seconds']}
            write_json(session / 'launch.json', launch)
            with (session / 'host.log').open('wb') as log:
                host = subprocess.Popen([sys.executable, '-B', str(SCRIPT), '_session', str(session)],
                                        stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=session,
                                        **popen_options(detached=True))
            self.hosts[sid] = host
            s.update(host=process_identity(host.pid), status='running')
            self.save()
            require_reserve()
            (session / 'GO').write_bytes(b'go\n')
        except (OSError, ValueError) as exc:
            if out_of_memory(exc):
                raise  # the runner gives the pass up (run); collect ends a session that has no GO
            if isinstance(exc, ValueError) and out_of_memory(exc.__cause__):
                raise exc.__cause__ from None
            s['launch_error'] = str(exc)
            (session / 'CANCEL').touch()
            self.save()
        return True

    def backoff(self, attempts):
        """Compute a delay for a failed job or an availability block.

        Start at retry_seconds and double the delay up to retry_max_seconds.
        Invalid output can delay the job itself. With availability=True, retry
        limits the job's own delay to one second so another eligible model can
        take it while the original model or provider remains blocked."""
        return min(self.settings['retry_max_seconds'], self.settings['retry_seconds'] * 2 ** min(attempts - 1, 20))

    def retry(self, job, session, reason, *, availability=True, cut_off=False):
        job['retries'] += 1
        delay = self.backoff(job['retries'])
        now = time.time()
        job.update(status='pending', session=None,
                   not_before=now + (min(delay, 1) if availability else delay), last_error=reason)
        block_key = 'model:' + session['model']
        # A typed refusal already recorded its own scope and backoff history.
        # Invalid output is a job failure, not evidence that its model is unavailable.
        if availability and not session.get('refusal') and self.state['blocks'].get(
                'provider:' + session['provider'], {}).get('until', 0) <= now:
            until = now + delay
            if self.state['blocks'].get(block_key, {}).get('until', 0) < until:
                self.state['blocks'][block_key] = {'until': until, 'reason': reason, 'source': 'retry'}
        session.update(status='failed', reason=reason)
        if job['role'] == 'explore' and not job['task'].get('continues'):
            # The failed session and its declaration stay in the history. A fresh
            # launch will choose again, so neither source of occupancy survives.
            self.state['pipelines'][job['pipeline']]['producer'] = None
            job['task'].pop('question', None)
            job.pop('questions_met', None)
        if job['role'] not in PRODUCERS:
            # A replacement needs the partial work from this stage. A new candidate
            # gets a separate review job. Producers with retained work pass their
            # folders through continues instead (hand_over).
            #
            # Include output diagnostics that the replacement can act on. For an
            # interruption, tell it that work stopped and keep the technical cause
            # in the job and session records for the operator.
            job['task']['previous_error'] = ('the earlier session was cut off before it finished' if cut_off
                                             else reason)
            previous = job['task'].setdefault('previous_partial_sessions', [])
            path = str(self.session_dir(session['id']))
            if path not in previous:
                previous.append(path)
        if job['role'] == 'peer':
            # A failed peer's description of the work stays with its pipeline until review ends (coordination.board).
            self.state['pipelines'][job['pipeline']]['previous_peers'].append(session['id'])
        self.save()

    def hand_over(self, job, session, reason=None, *, availability=False):
        """Continue an unfinished task in a fresh conversation with the same role.

        Keep the pipeline, its description and any question. Append the folder
        to continues so the next session can find its predecessors' files in order.
        Continuations take priority in dispatch_pending.

        A handover or a full context window resets the failure count and delay.
        An interrupted producer with retained work can also need a successor.
        In that case reason describes the failure. Save the folder with the
        retry so even a restart preserves it. After a provider or model block,
        the job's own delay is at most one second. Dispatch still needs a slot
        and an available model. Other failures, including model refusals, use
        the job's normal retry delay."""
        earlier = job['task'].setdefault('continues', [])
        path = str(self.session_dir(session['id']))
        if path not in earlier:
            earlier.append(path)
        if reason is not None:
            self.retry(job, session, reason, availability=availability)
            return
        if job['role'] == 'peer':
            # As after a peer that failed (retry): its description stays with its pipeline until review ends.
            previous = self.state['pipelines'][job['pipeline']]['previous_peers']
            if session['id'] not in previous:
                previous.append(session['id'])
        session['status'] = 'ended'
        job.update(status='pending', session=None, not_before=0, retries=0)
        # The error that a failure of an earlier session left on the job (retry) goes with the count: `status`
        # shows a pending job with its error, and this job waits for no failure. The session that failed keeps
        # the error as its `reason`.
        job.pop('last_error', None)
        self.save()

    def finish(self, sid, s):
        job = self.state['jobs'][s['job']]
        if job['status'] == 'done':
            return
        session = self.session_dir(sid)
        ending = session / 'end-check.json'
        if not ending.exists() and (session / 'launch.json').exists():
            policy = read_json(session / 'launch.json')['end_check']
            authorize(session, {'maximum': policy['maximum'], 'resumptions': 0, 'request': None},
                      'runner', 'interrupted',
                      'The session host normally writes end-check.json before the first turn. '
                      'The file is missing. Check the launch record and host.log to see how far startup got.')
        if ending.exists():
            s['end_check'] = read_json(ending)
            if s['end_check']['authorization'] is None:
                # Host loss is an interruption, never the worker deciding to end.
                authorize(session, s['end_check'], 'runner', 'interrupted',
                          'The host exited without recording a decision in end-check.json. '
                          'The runner is treating this as an interruption.')
        if not s.get('retained'):
            # capture publishes its receipt last. A failure writing termination.json or
            # saving state must not overwrite a completed capture from a different profile.
            receipt = session / 'retention.json'
            retention = read_json(receipt) if receipt.is_file() else capture(session, s['provider'])
            last_turn = turn_directory(session, s.get('end_check', {}).get('resumptions', 0))
            signal = refusal(last_turn, s['provider'], s['model'],
                             s.get('invocation_started_at', s['started_at']), self.settings['retry_seconds'])
            # A stop by a safeguard concerns the session it stopped, and neither its model nor its provider:
            # it sets no block, so no other job waits for it. The session keeps the signal as its `refusal`,
            # by which the job passes that model over (selection), and the job waits its own delay (retry).
            blocking = bool(signal) and signal['reason'] != 'model_refusal'
            if blocking:
                previous = self.state['blocks'].get(signal['key'], {})
                # The count rises when this invocation began after the wait of the earlier refusal had passed.
                # A session already in flight when that block was set is refused by the same outage: as its
                # success would not show recovery (below), its refusal is not a further failure after a wait.
                waited = s.get('invocation_started_at', s['started_at']) >= previous.get('until', 0)
                signal['attempts'] = max(previous.get('attempts', 0) + (1 if waited else 0), 1)
                if signal['source'] in ('fallback', 'backoff'):
                    signal['until'] = time.time() + self.backoff(signal['attempts'])
            write_json(session / 'termination.json', {'cause': 'refusal' if signal else 'launch_error' if s.get('launch_error') else 'process_exit',
                                                      'exit_code': s.get('exit_code'), 'refusal': signal,
                                                      'at': time.time()})
            if signal:
                if blocking and previous.get('until', 0) <= signal['until']:
                    self.state['blocks'][signal['key']] = signal
                s['refusal'] = signal
            s['retention'] = retention
            s['retained'] = True
            self.save()
        if (s.get('exit_code') == 0 and not s.get('refusal') and not s.get('launch_error')
                and (s['retention']['cli_activity'] or s['retention']['native_activity'])):
            # A successful request launched after the wait establishes recovery.
            # An older in-flight success must not erase a later refusal's block.
            recovered = [key for key in ('provider:' + s['provider'], 'model:' + s['model'])
                         if key in self.state['blocks']
                    and s.get('invocation_started_at', s['started_at']) >= self.state['blocks'][key]['until']]
            for key in recovered:
                del self.state['blocks'][key]
            if recovered:
                self.save()
        # Whether a refusal that sets a block, on a provider or on a model, ended the session: the block
        # times the job's next session, where a stop by a safeguard leaves the job to its own delay (retry).
        refused = bool(s.get('refusal')) and s['refusal']['reason'] != 'model_refusal'
        if s['role'] in PRODUCERS:
            # capture wrote retention.json. Let any submit that checked before
            # that write finish recording its request before we hand off the task.
            try:
                with claims_lock(self.instance):
                    pass
            except RuntimeError:
                return  # Retry on the next collection with the session still active.
        if (s.get('end_check', {}).get('authorization') or {}).get('basis') in (HANDED_OVER, CONTEXT_LIMIT):
            # The session's conversation was nearly full, or full, and its task is not done (ending.py). The
            # task goes on in a new session of the role, and nothing goes to a peer or to review yet.
            self.hand_over(job, s)
            return
        if s['role'] in PRODUCERS:
            if (s.get('exit_code') == 0 and not s.get('refusal') and not s.get('launch_error')
                    and s.get('end_check', {}).get('authorization', {}).get('basis')
                    not in ('interrupted', 'resume_unavailable')):
                try:
                    outcome = no_research_outcome(session, s['role'])
                except (OSError, ValueError) as exc:
                    # An invalid opt-out cannot discard retained research.
                    s['no_research_error'] = str(exc)
                    outcome = None
                if outcome is not None:
                    self.finish_no_research(sid, s, job, outcome)
                    return
            material = (s['retention']['cli_activity'] or s['retention']['native_activity']
                        or any((session / name).is_dir() and any((session / name).rglob('*')) for name in ('output', 'work')))
            if not material:
                # A failed launch or a CLI that ended without work counts against its model, so the retry
                # can take the role's next one. A cancellation, such as kill-session, says nothing about the
                # model. Neither does the loss of the host, which leaves no exit code: no CLI is known to have
                # ended, and a host that ended before its first turn launched none. Nor does a stop by a
                # safeguard, which concerns the session it stopped: its job waits the delay of a failure.
                counted = s.get('launch_error') or (s.get('exit_code') is not None
                                                    and not (session / 'CANCEL').exists())
                self.retry(job, s, s.get('launch_error') or 'session ended without retained research material',
                           availability=bool(counted) and (refused or not s.get('refusal')))
                return
            authorization = s.get('end_check', {}).get('authorization') or {}
            if (authorization.get('basis') in ('interrupted', 'resume_unavailable')
                    and not (session / 'CANCEL').exists()
                    and not finished_before_reconsideration(session, s.get('end_check', {}))):
                # The session was cut off after it left work, without a decision of its own: by a refusal, a
                # failed invocation, the loss of its host or a conversation that could not be resumed. Only its
                # own judgment ends its task, so the task goes on in a new session of the role from its files,
                # as after a hand-over, and nothing goes to a peer. A cancellation is the operator's decision,
                # and the work of a session that kill-session ended goes to a peer below. So does the work of a
                # session that reached max_end_resumptions, the operator's bound on its turns, and of one that
                # had finished before it was cut off (finished_before_reconsideration).
                self.hand_over(job, s, (s.get('refusal') or {}).get('reason') or
                               f"{authorization['explanation']} (exit_code={s.get('exit_code')!r})",
                               availability=refused)
                return
            # Finish the reads of the producer's declaration before marking the producer complete, as for the
            # candidate of a peer below: a failed read must remain collectable after the fatal-error save.
            pipeline = self.state['pipelines'][job['pipeline']]
            task = {'source': str(session), 'source_role': s['role'], 'element': pipeline['element'],
                    'work': self.task_work(pipeline), 'question': self.producer_question(sid)}
            s['status'] = 'ended'
            job['status'] = 'done'
            # An explorer that undertook research left no question in the sense of finish_no_research.
            job.pop('questions_met', None)
            pipeline['stage'] = 'peer'
            # enqueue saves the state, these marks with it: the key is new, because the job of a pipeline's
            # producer is marked done once, here.
            self.enqueue('peer', task, pipeline['id'], pipeline['id'] + ':peer')
            return
        # A resumed CLI that announced a different or invalid identity could have
        # changed the files without the original assignment and conversation.
        identity_error = s.get('end_check', {}).get('resumption_identity_error')
        if identity_error:
            self.retry(job, s, identity_error, availability=refused)
            return
        # A cancellation recorded by the host, even after a clean CLI exit between turns,
        # leaves this stage unfinished; a replacement receives the partial material.
        authorization = s.get('end_check', {}).get('authorization') or {}
        interrupted = authorization.get('basis') == 'interrupted'
        # Any other end authorization by the host ends the session normally, even when its last turn stopped
        # at the output-token cap with a nonzero exit: the own decision of a peer, a review or an organizer,
        # and for all three the resumption limit or an unavailable resumption. The output then goes to the
        # transport check. The host made that check before it let a decision to end count (ending.own_ending),
        # and it is made again here, on the research as it stands now. The session's own decision ends it in
        # this way also where the provider or the model refused the request after it (ending.supervise): the
        # refusal has set its block above, or none where a safeguard stopped the turn, and it does not turn
        # the session into one that was stopped.
        ended = bool(authorization) and not interrupted
        failed = s.get('exit_code') != 0 and not ended
        stopped = bool(failed or s.get('launch_error') or interrupted or (s.get('refusal') and not ended))
        # A peer's resumed turn is one in which it judges its ending again: an earlier turn of it had ended, and
        # the host has recorded the request of the resumed turn, whose `round` is the number of that turn. When
        # the host records that such a turn failed, by a refusal, a failed invocation or a CLI that did not start,
        # or when the host is lost after it recorded that request, while it waits to start the turn or while the
        # turn runs, the candidate that the earlier turn prepared is not discarded. The output goes to the
        # transport check, as after a resumption that could not be made, and the stage is unfinished only when the
        # check refuses it. A cancellation by the operator stays an interruption. So does the loss of a host that
        # has recorded no such request: the first turn was cut off, or the host was lost before it recorded how
        # that turn ended. A review or an organizer that is cut off in a resumed turn is replaced as well: what a
        # peer leaves is judged by its review, and what a review or an organizer leaves is published as it stands.
        asked = (s.get('end_check', {}).get('request') or {}).get('round', 0) > 0
        kept = stopped and s['role'] == 'peer' and asked and not (session / 'CANCEL').exists()
        # The check reads the research, and takes the model this runner holds (held_research): a second model,
        # built for the check, would stand in memory beside it and take the seconds of a replay each time a
        # peer, a review or an organizer is collected.
        errors = check_session(session, self.held_research()) if kept or not stopped else []
        if stopped and (errors or not kept):
            # The job's error, which `status` shows to the operator: the error of the launch, the name of the
            # refusal, or what the host or the runner recorded of the interruption, with the exit code, as for a
            # producing session above. That record alone tells the loss of a host from a turn that failed. A
            # session without one has no launch.json: the runner ended, or gave its pass up, between saving the
            # session and writing that file (dispatch).
            code = f" (exit_code={s.get('exit_code')!r})"
            reason = (s.get('launch_error') or (s.get('refusal') or {}).get('reason') or
                      (authorization['explanation'] if interrupted
                       else f"the {s['role']} session ended without successful completion") + code)
            self.retry(job, s, reason,
                       availability=bool(refused or s.get('launch_error')), cut_off=True)
            return
        if errors:
            if (s['role'] == 'review' and job['task']['kind'] == 'candidate'
                    and errors == [CANDIDATE_CHANGED]):
                self.recover_candidate(job, s, errors[0])
                return
            # Invalid output is a job failure; refusals and launch errors returned above.
            self.retry(job, s, '; '.join(errors), availability=False)
            return
        if s['role'] == 'peer':
            candidate = session / 'candidate'
            if not candidate.exists():
                staging = session / 'candidate.part'
                if staging.exists():
                    remove_tree(staging)
                # Through to the disk (copy_to_disk): the save below goes through to the disk and assigns a review
                # to this folder, with a hash for each of its files. After a loss of power a file of the copy must
                # not stand there without its content: the review launched on it would be spent before its check
                # found the candidate changed.
                shutil.copytree(session / 'output', staging, copy_function=copy_to_disk)
                rename_directory(staging, candidate)
            # Finish all candidate reads before marking the peer complete. A
            # failed read must remain collectable after the fatal-error save.
            hashes = tree_hashes(candidate)
            replacements = read_json(candidate / PREPARED)['replaced']
            s['status'] = 'ended'
            job['status'] = 'done'
            pipeline = self.state['pipelines'][job['pipeline']]
            pipeline['stage'] = 'review'
            # enqueue saves the state, these marks with it: the key is new with the peer's session.
            # `repair_round` tells the review which repair the candidate is, 0 for work that is no repair
            # (coordination.repair_round): it decides whether what the review wants repaired goes to a peer without
            # an explanation (repair_submission).
            self.enqueue('review', {'kind': 'candidate', 'candidate': str(candidate),
                                    'candidate_hashes': hashes, 'replacements': replacements,
                                    'source': str(self.session_dir(pipeline['producer'])),
                                    'peer': str(session),
                                    'repair_round': repair_round(self.state['pipelines'], pipeline['id'])},
                         pipeline['id'], pipeline['id'] + ':review:' + sid)
            return
        if s['role'] == 'review' and job['task']['kind'] == 'candidate':
            assessment = read_json(session / 'output/assessment.json')
            if not assessment['publish']:
                # Before the save that closes the pipeline: a runner that ends in between keeps them once more.
                self.keep_reports('excluded', sid, job, assessment)
                self.queue_repairs(sid, job)
                s.update(status='integrated', rejected=True)
                self.close(job, 'done')
                self.state['pipelines'][job['pipeline']]['stage'] = 'done'
                self.archive_due = True
                self.save()
                return
            kind = 'change'
        elif s['role'] == 'review':
            kind = 'review'
        else:
            kind = 'organization'
        # A review's checked assessment stays on disk while it waits. Its findings name the
        # versions the reviewer examined. Never substitute the versions current when the job leaves
        # the queue. Replay compares those targets with the proofs actually installed (apply_findings).
        # One publication at a time changes the canon; a build can take minutes, so later ones wait in order.
        self.state['publish_queue'].append({'session': sid, 'job': job['id'], 'kind': kind})
        s['status'] = 'publishing'
        self.save()
        self.publish()

    def keep_reports(self, origin, sid, job, assessment=None, candidate=True):
        """Keep what a candidate that is not published, and its review, reported of the index, in
        runner/index-reports.jsonl.

        A report says that a description did not lead a session to an element, and an organizer repairs the
        description. The reports of a published change are published with it (publish). A frozen candidate has
        two other ends, and at neither is anything of it published. `origin` says which: `excluded`, when its
        review decided to publish nothing (finish), and `publication_failed`, when its review accepted it and
        it could not be published on the canon as it then was, so that its work goes to a new peer and the
        review is cancelled (publication_failed), or goes whole to a peer that reconciles it with the canon
        (reconcile). A session that worked out what the canon already held is a
        session whose candidate review may exclude: its report is the one the organizers most need. So the
        reports of the candidate (descriptions/reports.json) and of the assessment (`index_reports`) are
        written here, one line for each, with the time, the sequence of the latest publication, whose report
        it is, the session of the review and the origin. `index --due` lists them with those of the published
        changes until the description named is written or confirmed against a later revision
        (canon_index.kept_reports, canon_index.open_reports). The file is the runner's own, as the ledger of
        the searches is; nothing in the state names it, and a candidate without a report leaves it unwritten.

        `sid` is the session of the review and `job` its job, whose task names the candidate. `assessment` is
        the review's assessment where the caller has read it, and it is read here otherwise.

        When a frozen candidate has changed (recover_candidate), nothing is published on that assessment.
        With `candidate` false, only the assessment's index reports are kept. The origin is
        `publication_failed` if the assessment says to publish and `excluded` otherwise.

        The lines are written before the state that closes the review is saved. A runner that ends between
        the two writes them again when it comes to the same place again, and the reader gives the same report
        of one review once.

        Nothing the runner does next depends on this note. Whatever goes wrong here, a file that cannot be
        read or written, is left in status for the operator, and the runner goes on as it always did. A lack
        of memory alone goes up to the runner's loop, as from every other step (run): the pass is given up
        and made again once memory has returned, and the lines are written then."""
        try:
            if assessment is None:
                assessment = read_json(self.session_dir(sid) / 'output/assessment.json')
            if origin is None:
                origin = 'publication_failed' if assessment.get('publish') else 'excluded'
            reported = canon_index.candidate_reports(job['task']['candidate']) if candidate else []
            found = ([('peer', report) for report in reported]
                     + [('review', report) for report in canon_index.check_reports(
                         assessment.get('index_reports', []), '"index_reports" in assessment.json')])
            if found:
                now = time.time()
                lines = [json.dumps({'at': now, 'sequence': self.model['sequence'], 'by': by, 'review': sid,
                                     'origin': origin, 'description': report['description'],
                                     'element': report['element'], 'purpose': report['purpose']},
                                    ensure_ascii=False) + '\n'
                         for by, report in found]
                # One call to a file opened for appending. Where the volume fills inside it, the lines that
                # fitted stand, the last of them cut, and the error is left in the state below. Where an
                # earlier write was cut inside a line, the write begins with a line end, so that the first of
                # these lines does not stand on the cut one (append_lines).
                append_lines(self.instance / 'runner' / 'index-reports.jsonl', ''.join(lines).encode('utf-8'))
        except Exception as exc:  # an optional note stops nothing
            if out_of_memory(exc):
                raise
            self.state['last_error'] = {'at': time.time(),
                                        'error': f'The runner could not save all index reports for '
                                                 f'review {sid} and its candidate. {exc}'}

    def task_work(self, pipeline):
        """Return the latest work description for the peer assignment, or None if no one has posted one.
        `session` identifies the folder that supplied the text. An attempt can inherit that text unchanged."""
        work = pipeline_work(self.instance, pipeline, self.model)
        return work and {key: work[key] for key in ('objective', 'investigation', 'elements', 'session')}

    def producer_question(self, sid):
        """The question an explorer occupies, or None for other producers."""
        held = question_entry(self.instance, sid, self.model)
        return held['id'] if held else None

    def repair_submission(self, sid, job):
        """Describe the repair request for a peer, or return None if there is none.

        A review requests a repair by leaving output/repairs/. The first repair
        needs no exception. A further repair requires an explanation of the
        serious outstanding defect in assessment.repair_exception. Check for
        that explanation again here and pass it to the peer.

        The task field names the pipeline reviewed, or None for a comprehensive
        review. If the peer must also reconcile a conflict, queue_reconciliation
        includes both assignments in this repair."""
        folder = self.session_dir(sid) / 'output/repairs'
        if not folder.is_dir():
            return None
        submission = {'by': sid, 'role': 'review', 'task': job['pipeline'], 'reason': None}
        if repair_round(self.state['pipelines'], job['pipeline']):
            exception = read_json(self.session_dir(sid) / 'output/assessment.json').get('repair_exception')
            if not (isinstance(exception, str) and exception.strip()):
                return None
            submission['repair_exception'] = exception
        return submission

    def queue_repairs(self, sid, job):
        """Give what a review wants repaired to a peer as a submission of that review (repair_submission,
        take_submission).

        Called before the state records the end of the review. A runner that ends between the two comes here
        again with the same review, and `seen_requests` then says whether its folder was taken. The decision is
        made again from the same files and the same pipelines, so it is the same."""
        name = sid + ':repairs'
        if name in self.state['seen_requests']:
            return
        submission = self.repair_submission(sid, job)
        if submission is not None:
            folder = self.session_dir(sid) / 'output/repairs'
            self.take_submission(name, self.submission_source(name, folder, submission), submission)

    def advance_intake(self):
        """Give the parts of the intakes to peers, one at a time and in their order, and end the hold once the last
        part is done.

        The operator gives a development that is to enter the canon as an ordered list of parts (main, `intake`),
        and the runner collects it into `intakes` of its state (ingest_inputs). Each part is given to a peer as an
        operator submission (take_submission), so its pipeline, its peer, its review, its publication and its
        provenance are those of one that `submit` made. A part is given only once the part before it is done, and
        the parts of an intake collected later follow the last part of the one before. A part is done once the
        part's pipeline and every repair that descends from it are done (intake_chain), that is, once the last of
        their reviews has finished and passed nothing on for repair, whether it published or not. The time is kept
        as the part's `done_at`, and that of the intake's last part as the intake's `ended_at`, from which status
        shows when the hold ended. While an intake has not ended, no new session of an attempt, exploration or
        formalizer is launched (intake_hold, held, populate, schedule).

        An intake that the operator has withdrawn (main, `intake --withdraw`; ingest_inputs) gives no part that has
        not gone to a peer. The part under way stays open through its repairs as any part does, and the intake ends
        once the parts given before the withdrawal are done, or when its turn comes where none was given.

        The part's pipeline is recorded under the part in the save that adds the pipeline (take_submission), so a
        runner that starts again does not give the part twice. One that ends before that save makes the copy
        again, and the copy made before stays unnamed under sessions/, as with `submit`. A copy that fails ends the
        runner, as one of repairs does (queue_repairs): the copy of the part was checked when the request was
        collected, so what fails is the runner's own operation, and the runner that is started next makes it
        again. The state is saved where something changed, and at no other pass."""
        changed = False
        now = time.time()  # one reading, so that an intake's `ended_at` is the `done_at` of its last part
        for intake in self.state.get('intakes', ()):
            if intake['ended_at'] is not None:
                continue
            for number, part in enumerate(intake['parts'], 1):
                if part['done_at'] is not None:
                    continue
                if part['pipeline'] is None:
                    if intake.get('withdrawn'):
                        break  # every part before this one is done, and this one and those after it were withdrawn
                    name = f"{intake['request']}:{number}"
                    submission = {'by': 'operator', 'role': None, 'task': None, 'reason': intake['reason']}
                    sid = self.submission_source(name, part['folder'], submission)
                    part['pipeline'] = uid('p')
                    self.take_submission(name, sid, submission, part['pipeline'])  # saves, with what changed above
                    return
                pipelines = self.state['pipelines']
                current = part['pipeline']
                if (pipelines[current]['stage'] != 'done'
                        or any(pipelines[pid]['stage'] != 'done' for pid in intake_chain(pipelines, current)[1:])):
                    if changed:
                        self.save()
                    return
                part['done_at'] = now
                changed = True
            intake['ended_at'] = now
            changed = True
        if changed:
            self.save()

    def draining(self):
        """Whether the operator has asked the run to drain (main, `drain`): control/DRAIN is there until `resume`."""
        return (self.instance / 'control/DRAIN').exists()

    def held(self, job):
        """What holds a waiting job back apart from a free slot, a model, the spacing of launches and the conditions
        under which a new attempt or exploration finds work (dispatch_pending), or None. A running session is not
        touched by any of these: its host goes on with its turns, which launches nothing.

        - `intake`: an open intake holds all producer jobs, including continuations. A task keeps
          its work description or question until the job launches.
        - `drain`: a drain holds fresh producer jobs. A task handed over or interrupted after work
          began (`continues`) can still run to completion.
        - `submission`: the job is the peer of a producing task's work, and a submission of that task has not come to
          its end (awaited_submissions)."""
        fresh = not job['task'].get('continues')
        if job['role'] in PRODUCERS:
            if intake_hold(self.state):
                return 'intake'
            if fresh and self.draining():
                return 'drain'
        elif awaited_submissions(self.state, job):
            return 'submission'
        return None

    def close(self, job, status):
        """Mark a job as done or cancelled; the hashes of the candidate a review job assessed leave its task.

        The runner reads them from the task where it applies the candidate and where it restores one that
        changed (advance_build, recover_candidate), both while the job is alive, and a job that is tried again
        keeps them. The check of a review's output reads the copy in the session's input.json. The state holds
        every job the instance has had and is written whole at each step, so a closed job does not go on
        carrying a hash for every file of its candidate. A job of another kind has none."""
        job['status'] = status
        job['task'].pop('candidate_hashes', None)

    def recover_candidate(self, job, session, reason):
        """Keep the damaged evidence; restore verified bytes or have a fresh peer develop a candidate.

        Either way the assessment of the review that judged the candidate has no effect: nothing of the
        candidate is published on it. What it reports of the index is therefore kept for the organizers first
        (keep_reports). Where the bytes are restored, the next review of the restored copy is given the folder
        of this one under `previous_partial_sessions`, as a review that takes over unfinished work is (retry);
        the new peer of a fresh candidate is not given it. A review that the runner collects with a changed
        candidate may have ended without an assessment (finish); there is then nothing to keep."""
        if (self.session_dir(session['id']) / 'output/assessment.json').is_file():
            self.keep_reports(None, session['id'], job, candidate=False)
        task = job['task']
        peer = Path(task['peer'])
        original = peer / 'output'
        expected = task['candidate_hashes']
        try:
            regular_tree(original)
            recoverable = tree_hashes(original) == expected
        except (OSError, ValueError):
            recoverable = False
        if recoverable:
            restored = peer / ('candidate-recovered-' + session['id'])
            if not restored.exists():
                staging = restored.with_name(restored.name + '.part')
                if staging.exists():
                    remove_tree(staging)
                # Through to the disk (copy_to_disk): the save of the retry below goes through to the disk and
                # assigns the review this folder. After a loss of power its files must not stand there without
                # their content.
                shutil.copytree(original, staging, copy_function=copy_to_disk)
                if tree_hashes(staging) != expected:
                    raise ValueError('peer output changed during candidate recovery')
                rename_directory(staging, restored)
            regular_tree(restored)
            if tree_hashes(restored) != expected:
                raise ValueError('recovered candidate does not match the assigned hashes')
            task['candidate'] = str(restored)
            self.retry(job, session, reason, availability=False)
            return
        self.replace_peer(job, session, reason)

    def replace_peer(self, job, session, reason, review=False):
        """A new peer gets the original research, the earlier peer work and the reason, and makes a new candidate.

        The cancelled review remains in history; the new peer's own review receives a distinct job. With `review`,
        the review had completed its assessment of the candidate (publication_failed), and the new peer is given
        its folder as `previous_review`: its findings and what it wants repaired bear on the new candidate, which
        a review of its own judges."""
        task = job['task']
        peer = Path(task['peer'])
        pipeline = self.state['pipelines'][job['pipeline']]
        # The producer's declaration is read before anything is changed. If the read fails, the runner ends and
        # saves its state (run), and in that state the session whose work is handed over is still collected.
        work = self.task_work(pipeline)
        question = self.producer_question(pipeline['producer'])
        # The review ends here and its job launches no further session, so the session and the job are marked
        # directly and not through retry, which saves the job as pending. A runner that ended after that save,
        # or a pass given up there for lack of memory (run), would launch another review of this candidate.
        # The marks reach the disk with the new peer's job, in the save that enqueue makes below.
        session.update(status='failed', reason=reason)
        job.update(session=None, last_error=reason)
        self.close(job, 'cancelled')
        if peer.name not in pipeline['previous_peers']:
            pipeline['previous_peers'].append(peer.name)
        pipeline['stage'] = 'peer'
        task = {'source': task['source'], 'source_role': pipeline['role'],
                'element': pipeline['element'], 'work': work, 'question': question,
                'previous_error': reason,
                'previous_partial_sessions': [str(self.session_dir(x)) for x in pipeline['previous_peers']]}
        if review:
            task['previous_review'] = str(self.session_dir(session['id']))
        if 'submission' in pipeline:
            # The new peer of a submission is told, as the first was, who submitted the work and why
            # (take_submission).
            task['submission'] = dict(pipeline['submission'])
        self.enqueue('peer', task, pipeline['id'], pipeline['id'] + ':peer-recovery:' + session['id'])

    def prepare_publication(self, sid, job, kind):
        rid = uid({'change': 'c', 'review': 'v', 'organization': 'o'}[kind])
        folder = {'change': 'changes/', 'review': 'reviews/', 'organization': 'organizations/'}[kind] + rid
        event = {'id': rid, 'kind': kind, 'sequence': self.model['sequence'] + 1, 'folder': folder,
                 'session': sid, 'at': time.time()}
        if kind == 'change':
            pipeline = self.state['pipelines'][job['pipeline']]
            event.update(producer_role=pipeline['role'], pipeline=pipeline['id'], element=pipeline['element'],
                         question=self.producer_question(pipeline['producer']))
        # The work leaves the queue in the save that records its publication. Until then it waits there: the read
        # of the producer's declaration above can fail, on which the runner ends and saves its state (run).
        self.state['publish_queue'] = [queued for queued in self.state['publish_queue'] if queued.get('session') != sid]
        self.state['publication'] = {'event': event, 'job': job['id'], 'session': sid, 'stage': 'apply'}
        self.state['sessions'][sid].update(status='publishing', record=rid)
        self.save()

    def prepare_questions(self, item):
        """An operator publication of questions, which has no session or job behind it.

        Its content is saved with the publication's identity, so a restart writes the same files.

        The request was checked when it was collected (ingest_inputs). It may have waited in the queue
        since then, and a publication made meanwhile can have taken one of its IDs, as another request
        collected just before it does when both name the same ID. So it is checked once more here, against
        the research as it now stands. A request refused here is left in status for the operator, as one
        refused at collection is, and the queue goes on with its next item."""
        try:
            operator_questions({'reason': item['reason'], 'questions': item['questions']}, self.model)
        except ValueError as exc:
            self.state['publish_queue'] = [queued for queued in self.state['publish_queue'] if queued is not item]
            self.state['last_error'] = {'at': time.time(),
                                        'error': f"questions request {item['request']} refused: {exc}"}
            self.save()
            return
        eid = uid('q')
        event = {'id': eid, 'kind': 'questions', 'sequence': self.model['sequence'] + 1,
                 'folder': 'questions/' + eid, 'at': item['at'], 'source': 'operator'}
        self.state['publish_queue'] = [queued for queued in self.state['publish_queue'] if queued is not item]
        self.state['publication'] = {'event': event, 'job': None, 'session': None, 'stage': 'commit',
                                     'questions': {'source': 'operator', 'reason': item['reason'],
                                                   'questions': item['questions'], 'at': item['at']}}
        self.save()

    def prepare_descriptions(self, item):
        """An operator publication of descriptions of modules and folders, which has no session or job behind it.

        The texts stay in the copy that the describe command made under control/requests/, and the
        publication is saved with the path of that copy, so a restart writes the same files. They are
        checked once more here, as questions are (prepare_questions). A request refused here is left in
        status for the operator, and the queue goes on with its next item.

        The event is an organization of the canon that answers for no change and adds no element, with
        `source: operator` and its folder under knowledge/descriptions/. A replay applies it as it applies
        an organizer's output without a change: nothing in the research changes but the sequence."""
        try:
            check_descriptions(self.instance, operator_descriptions(item['folder']), item['revision'],
                               self.model['sequence'])
        except ValueError as exc:
            self.state['publish_queue'] = [queued for queued in self.state['publish_queue'] if queued is not item]
            self.state['last_error'] = {'at': time.time(),
                                        'error': f"descriptions request {item['request']} refused: {exc}"}
            self.save()
            return
        eid = uid('d')
        event = {'id': eid, 'kind': 'organization', 'sequence': self.model['sequence'] + 1,
                 'folder': 'descriptions/' + eid, 'at': item['at'], 'source': 'operator'}
        self.state['publish_queue'] = [queued for queued in self.state['publish_queue'] if queued is not item]
        self.state['publication'] = {'event': event, 'job': None, 'session': None, 'stage': 'commit',
                                     'descriptions': {'source': 'operator', 'reason': item['reason'],
                                                      'folder': item['folder'], 'revision': item['revision'],
                                                      'at': item['at']}}
        self.save()

    def record_declined(self, publication, candidate, assessment):
        """Record declined proof replacements as approaches to the original statement.

        If the peer already supplied an entry for that statement, use it. Otherwise
        group all the declined replacements for the statement in one file per
        change. Skip a file already written before a restart.

        Put each reason under Where it stops. The reviewer never saw this generated
        entry, so it has no review section of its own. Link to the frozen candidate
        through the review assignment in case the runner used a recovered copy.
        """
        canon = Canon(self.instance)
        event = publication['event']
        job = self.state['jobs'][publication['job']]
        pipeline = self.state['pipelines'][job['pipeline']]
        sessions = ', '.join(sid for sid in (pipeline['producer'], pipeline['peer']) if sid)
        declined = {}
        for verdict in assessment['elements']:
            if verdict.get('replaces') is not False:
                continue
            name = verdict['element']
            folder = name_path(statement_now(self.model, name))
            declined.setdefault(folder, []).append(verdict)
        change = None
        for folder, verdicts in declined.items():
            carried = candidate / 'approaches' / folder
            target = canon.approaches / folder / ('declined-' + event['id'] + '.md')
            if (carried.is_dir() and any(carried.glob('*.md'))) or target.exists():
                continue
            if change is None:
                change = load_change(candidate)
                paths = {item['declaration']: item.get('file') for item in change['replace']}
            idea = ['A reviewer can decline a replacement even when the proposed proof is correct. '
                    'Read the reviewer’s reasons under “Where it stops”.\n\n'
                    '### The peer’s account of the whole proposal',
                    change['title'].strip(), change['description'].strip(),
                    '### What the reviewer examined',
                    f"In the instance folder, open `sessions/{publication['session']}/input.json`. "
                    'Follow `task.candidate` to the frozen copy the reviewer read.']
            # The short element view shows only the beginning of “Where it stops”.
            # Put the reviewer's reason before any instructions for tracing the decision.
            reasons = []
            for verdict in verdicts:
                name = verdict['element']
                record = candidate / 'records' / (name_path(name) + '.md')
                proof = parse_record(record.read_text(encoding='utf-8-sig'))['sections'].get('Proof') if record.is_file() else ''
                idea.append(f"To read the proposed Lean declaration for `{name}`, open `{paths[name]}` in the frozen copy."
                            if paths[name] else
                            f"The proposal named no Lean file for `{name}` and so kept the Lean declaration "
                            'as the canon had it.')
                if proof:
                    idea += [f'The peer’s record gives this argument for `{name}`.', proof]
                reasons.append(f"Reviewer’s comment on the proposed replacement of `{name}`\n\n"
                               + '\n'.join('> ' + line if line else '>' for line in verdict['reason'].strip().splitlines()))
            reasons.append("This change left the existing proof in place for each declined replacement. "
                           f"Read the verdict on each proposed proof in `knowledge/changes/{event['id']}/assessment.json`. "
                           f"Use `log {event['id']}` to see what the runner published. A later change may have "
                           "replaced a proof, so check `view <element>` for the current version.")
            title = 'Replacement declined' if len(verdicts) == 1 else 'Replacements declined'
            target.parent.mkdir(parents=True, exist_ok=True)
            write_text(target, f"---\ntitle: {title} in change {event['id']}\n"
                               f"sessions: {sessions}\n---\n\n"
                               "## Idea\n\n" + beneath_sections('\n\n'.join(idea)) +
                               "\n\n## Where it stops\n\n" + '\n\n'.join(reasons) + '\n')

    def join_question_texts(self, publication):
        """When an organizer merges questions, the surviving question keeps one understanding text.

        The absorbed question's text becomes the surviving one's when that has none. Otherwise it
        goes to the surviving question's history, where the question's view shows it on request."""
        canon = Canon(self.instance)
        data = read_json(self.session_dir(publication['session']) / 'output/organization.json')
        questions = {'question_aliases': self.model['question_aliases'].copy()}
        for merge in data.get('merge_questions', []):
            previous, into = merge_question(questions, merge)
            source = canon.questions / (previous + '.md')
            target = canon.questions / (into + '.md')
            if not source.is_file() or source == target:
                continue
            if target.is_file():
                target = (canon.history / 'questions' / into
                          / f"{publication['event']['sequence']:06d}-merged-{source.stem}.md")
            target.parent.mkdir(parents=True, exist_ok=True)
            replace_file(source, target)

    def publication_candidate(self, publication):
        """The folder a publication applies to the canon: a peer's frozen candidate, or an organizer's output."""
        job = self.state['jobs'][publication['job']]
        if publication['event']['kind'] == 'change':
            return Path(job['task']['candidate'])
        return self.session_dir(publication['session']) / 'output'

    def effective_change(self, publication):
        """The candidate's change without the replacements that review declined and without what the publication
        holds back (`withheld`, separate_candidate), and its records.

        Review says for each proof a candidate would replace whether the new proof takes the place of
        the old one. A declined replacement leaves the declaration and its record as the canon has them, and so
        does a replacement that is held back."""
        candidate = self.publication_candidate(publication)
        change, records, _ = load_candidate(candidate)
        declined = set()
        if publication['event']['kind'] == 'change':
            assessment = read_json(self.session_dir(publication['session']) / 'output/assessment.json')
            replaced = {item['declaration'] for item in change['replace']}
            declined = {v['element'] for v in assessment['elements']
                        if v.get('replaces') is False and v['element'] in replaced}
        change['replace'] = [item for item in change['replace'] if item['declaration'] not in declined]
        change = withhold(change, publication.get('withheld') or {})
        skipped = {name_path(name) for name in declined}
        return change, {relative[:-3]: records[relative[:-3]] for relative in change['records']
                        if relative[:-3] not in skipped}

    def publication_failed(self, publication, reason):
        """A candidate that cannot be applied or does not build on the canon as it now is, or that the check of what
        it changed refuses.

        A candidate whose parts conflict with publications made since it was prepared is not one of these: what
        conflicts is held back and reconciled, and the rest is published (separate_candidate, reconcile). What
        comes here is a compile that Lean rejected, a change that the check of the candidate refuses on the canon
        as it now is (canon.check_applied), or a report for which the runner found no matching declaration
        and new statement hash (advance_build). A build that failed would break the canon for every session, and
        the peer could not know what was published after its session ended. A replacement peer therefore
        receives the original work, the earlier peer's work, the reason and the folder of the review that
        accepted the candidate, and its candidate receives a new review. An organizer's change is made again by a
        replacement organizer. What the candidate and its review reported of the index is kept for the organizers
        (keep_reports): the review is cancelled."""
        job = self.state['jobs'][publication['job']]
        session = self.state['sessions'][publication['session']]
        if publication['event']['kind'] == 'change':
            # Before the save below, as at an exclusion (finish). An organizer's change carries no report.
            self.keep_reports('publication_failed', publication['session'], job)
        # As where a changed candidate is found (advance_build), the session is left as running until its work has
        # been handed over. If the handover fails, the runner ends and saves this state (run); a session left as
        # publishing would then belong to no publication and never be collected.
        session.update(status='running', record=None)
        self.state['publication'] = None
        # That state is saved before the stage is removed. A removal can stop part-way, when the runner is ended
        # or Windows refuses a file that another process holds. A publication still saved would then have a stage
        # without its index and with part of its modules; the next runner would check the candidate against the
        # canon's own index, where a refused replacement shows no difference, and install what is left of the stage.
        self.save()
        stage = self.instance / 'runner' / ('stage-' + publication['event']['id'])
        if stage.exists():
            remove_tree(stage)
        if publication['event']['kind'] == 'change':
            self.replace_peer(job, session, 'the candidate could not be published on the current canon: ' + reason,
                              review=True)
        else:
            self.retry(job, session, 'the change could not be published on the current canon: ' + reason,
                       availability=False)
        return False

    def candidate_matches(self, publication):
        """Check the files assigned to review before using the candidate again."""
        event = publication['event']
        job = self.state['jobs'][publication['job']]
        candidate = self.publication_candidate(publication)
        expected = job['task']['candidate_hashes']
        # Another session may have run a script here since check_session cleaned up after review.
        # Keep caches present at assignment and compare anything we could not remove (canon.DERIVED).
        try:
            remove_derived(candidate, expected)
        except OSError:
            pass
        if tree_hashes(candidate) == expected:
            return True

        if (self.instance / 'knowledge' / event['folder']).exists():
            # The event may already be recorded and the canon partly installed. Resume this same publication.
            raise RuntimeError(
                f"Publication {event['id']} stopped because {candidate} changed after review. "
                f"Preserve the changed files. Compare the peer's output with candidate_hashes in job "
                f"{job['id']} and restore the assigned files in {candidate} before restarting.")

        self.state['publication'] = None
        session = self.state['sessions'][publication['session']]
        # If recovery fails, run saves this state. The next runner can collect a running session
        # and detect the change again in finish. A publishing session would wait forever.
        session.update(status='running', record=None)
        self.recover_candidate(job, session, CANDIDATE_CHANGED)
        # A retry or restart may have left either copy. Recovery has now saved the state without them.
        for prefix in ('stage-', 'event-'):
            stage = self.instance / 'runner' / (prefix + event['id'])
            if stage.exists():
                remove_tree(stage)
        return False

    def advance_build(self, publication):
        """Check the candidate against the current canon. Build Lean changes on a copy through the broker.

        Returns True when the publication is ready to be committed and False while it waits for the
        build or after it failed. Each stage is saved, so a restarted runner continues the same build. A
        build in which a compile did not run to its end is made again from the candidate, BUILD_AGAIN times
        at the most, before its failure is charged to the candidate (canon.ended_early)."""
        event = publication['event']
        if publication['stage'] == 'reconcile':
            return self.reconcile(publication, publication['withheld'])
        organizer = event['kind'] == 'organization'
        candidate = self.publication_candidate(publication)
        canon = Canon(self.instance)
        stage = self.instance / 'runner' / ('stage-' + event['id'])
        if organizer and not (candidate / 'change.json').exists():
            publication.update(stage='commit', applied=None)
            self.save()
            return True
        if publication['stage'] != 'apply' and publication.get('extraction') != EXTRACTION:
            # A runner with another extraction staged this publication, and the index it staged holds rows of
            # another form. The candidate is staged again; the modules come from the broker's cache.
            publication['stage'] = 'apply'
        waiting = publication.get('comparison') if publication['stage'] == 'check' else (
            publication.get('build') if publication['stage'] == 'build' else None)
        if waiting and self.build_seen == waiting:
            # Asked on every pass while the build runs. The broker writes a build's result file when the build
            # ends and at no other time. Until that file is there, nothing has changed since this runner read
            # the build's record below, and the broker's state and the index, each read whole, stay unread.
            from lean_broker import Paths, result_file
            if not result_file(Paths(self.instance), waiting).exists():
                return False
        if publication['stage'] == 'apply':
            # Asked on every pass until a broker comes. Until then a publication that needs a build would read the
            # index, and make the copy that the build is made from, in vain. One without a build goes on.
            from lean_broker import NoBroker, Paths, broker_alive, stopped_by_operator
            paths = Paths(self.instance)
            if self.no_broker == event['id'] and not broker_alive(paths):
                return False
            if (any((candidate / name).is_dir() for name in ('lean', 'replace', 'rewrite'))
                    and stopped_by_operator(paths)):
                return False
        index = canon.load_index()
        applying = publication['stage'] == 'apply'
        if applying:
            publication.pop('comparison', None)
            if not organizer and not self.candidate_matches(publication):
                return False
            try:
                receipt = read_json(candidate / PREPARED)
                # What of a peer's candidate conflicts with publications made since it was prepared, and what goes
                # with it, is held back, and the rest is published (separate_candidate).
                withheld = None if organizer else self.separate_candidate(publication, receipt, index)
            except (CanonError, OSError, ValueError) as exc:
                if out_of_memory(exc):
                    raise
                return self.publication_failed(publication, str(exc))
            if withheld and withheld['whole']:
                return self.reconcile(publication, withheld)
            if stage.exists():
                remove_tree(stage)
            try:
                change, records = self.effective_change(publication)
                delete = read_json(candidate / 'organization.json').get('delete', []) if organizer else []
            except (CanonError, OSError, ValueError) as exc:
                if out_of_memory(exc):
                    raise
                return self.publication_failed(publication, str(exc))
            if needs_lean_tree(candidate, change, delete):
                # A failure copying the canon belongs to the runner. Keep read-only flags off the copy for fsync.
                shutil.copytree(canon.lean, stage / 'lean', copy_function=shutil.copyfile)
            try:
                if organizer:
                    # An organizer's change is made again whole on the current canon (publication_failed).
                    if receipt.get('descriptions', {}).get('revision') is not None:
                        check_descriptions(self.instance, canon_index.candidate_descriptions(candidate),
                                           receipt['descriptions']['revision'], self.model['sequence'])
                    conflicts = publication_conflicts(canon, change, records, receipt, index,
                                                      lambda qid: canonical_question(self.model, qid))
                    if conflicts:
                        raise CanonError(conflicts[0]['reason'] + '\nPrepare the change again using the current canon.')
                    # The change can bring bibliography entries, and a publication made since it was prepared
                    # can have given one of their keys to another work.
                    supporting_files(canon, candidate, change)
                changed = apply_lean(stage / 'lean', candidate, change, index, receipt.get('bases'),
                                     self.model['library'])
                removed = []
                if organizer:
                    # Repeat the organizer's check on the current library. A publication or finding can
                    # change which proof stands higher or leave only one route to settlement. Even if
                    # each transfer still works alone, it can rely on a proof another transfer removes.
                    retirement_check(self.model, *change['retire'])
                    written, removed = apply_rearrangement(stage / 'lean', candidate, delete)
                    changed = sorted(set(changed) | set(written))
                # The refusal that `prepare` makes, made again on the canon as it now is: the runner takes it
                # from no receipt.
                check_definition_modules(self.instance, stage / 'lean', [*changed, *removed])
            except (CanonError, OSError, ValueError) as exc:
                if out_of_memory(exc):
                    raise  # says nothing about the candidate; the runner gives the pass up (run)
                return self.publication_failed(publication, str(exc))
            if changed or removed:
                # The stage is sent to the disk before the state names its build. From then on a runner that starts
                # after a loss of power takes the index from these files (update_index) and puts them into the canon
                # (install_canon), and a file that the system still held in memory would stand there without its
                # content. A failure here is the runner's own and not the candidate's, so it stands outside the
                # refusals above.
                for path in (stage / 'lean').rglob('*'):
                    if path.is_file():
                        with path.open('rb+') as stream:
                            os.fsync(stream.fileno())
            # A module that imports a changed one is compiled in a new environment, so its index is taken again
            # too: an unchanged statement can come out different when its module's imports bring more into scope.
            extracted = with_importers(stage / 'lean', self.model['library'], changed) if changed else []
            publication.update(changed=changed, extracted=extracted, removed=removed, extraction=EXTRACTION)
            if changed or removed:
                try:
                    # No estimate of its own: the build is reserved by what the broker has measured of compiles
                    # with these imports, as a session's `prepare` of the same candidate was, and by the
                    # accepted setting for imports the broker has not measured (lean_broker.default_estimate).
                    build = start_build(self.instance, stage / 'lean', self.model['library'], 'runner',
                                        None, extracted, required_pairs(records), index=index,
                                        unmeasured=self.settings['lean']['calibration_expect_mb'])
                except NoBroker as exc:  # the publication waits for one, above
                    self.no_broker = event['id']
                    self.state['last_error'] = {'at': time.time(), 'error': str(exc)}
                    self.save()
                    return False
                publication.update(stage='build', build=build)
            else:
                publication['stage'] = 'check'
            self.save()
        if publication['stage'] == 'build':
            outcome = build_outcome(self.instance, publication['build'])
            self.build_seen = publication['build']
            if outcome is None:
                return False
            if not outcome['ok']:
                again = publication.get('built_again', 0)
                if ended_early(outcome['errors']) and again < BUILD_AGAIN:
                    # A compile that did not run to its end says nothing about the candidate: the system ended
                    # Lean, the machine went down under it, or the broker closed the module without a compile
                    # (canon.ended_early). The review that accepted the candidate stands. The candidate is staged
                    # and built again, as after a change of the extraction above, and the modules that had
                    # compiled come from the broker's cache. What the last of these builds gives is charged to
                    # the candidate like any other failure, because a source can end its own compile each time
                    # as well. `built_again` counts these builds in the saved publication, so that a runner
                    # which starts in between goes on counting; a publication saved without the key has not
                    # been built again.
                    publication.update(stage='apply', built_again=again + 1)
                    self.save()
                    return False
                # The exit code stands in the reason: it alone tells a compile that the system ended from one
                # that Lean rejected (reference/lean.md), and the next peer or organizer reads the reason.
                return self.publication_failed(publication, '; '.join(
                    f"{e['module'] or 'build'}: {e['status']}"
                    + (f" (exit code {e['exit_code']})" if e.get('exit_code') is not None else '')
                    + f" {e.get('reason') or ''}\n{e['output']}"
                    for e in outcome['errors']))
            # Without indentation (write_json_compact): the index grows with the library, and only the runner reads
            # this copy of it.
            write_json_compact(stage / 'index.json', update_index(
                drop_modules(index, publication['removed']), outcome['rows'], outcome['pairs'],
                stage / 'lean', event['sequence'], publication['extracted']))
            publication['stage'] = 'check'
            self.save()
        if publication['stage'] == 'check':
            if publication.get('comparison'):
                self.build_seen = publication['comparison']
                outcome = build_outcome(self.instance, self.build_seen)
                if outcome is None:
                    return False
            if not organizer and (not applying or publication.get('build')) and not self.candidate_matches(publication):
                return False
            change, records = self.effective_change(publication)
            new = read_json(stage / 'index.json') if (stage / 'index.json').exists() else {**index, 'revision': event['sequence']}
            # An organizer's change is compared with the text of the canon as it is now, which this publication
            # replaces: a module that the organizer copied before a later publication changed it would otherwise
            # put the older text back (canon.organizer_text_errors).
            checked = check_applied(index, new, change, records,
                                    lambda name: read_record(canon, name),
                                    self.settings['lean']['allowed_axioms'], organizer=organizer, model=self.model,
                                    sources=(canon.lean, stage / 'lean') if (stage / 'index.json').exists() else None,
                                    root=self.model['root_declaration'])
            errors = checked['errors']
            prepared = receipt if applying else read_json(candidate / PREPARED)
            # Match reports by declaration and new statement hash. An unmatched report goes back
            # with the candidate (publication_failed).
            held = [prepared]
            verified = self.session_dir(publication['session']) / 'work/verify/outcome.json'
            if not organizer and verified.is_file():
                # Only a readable result for the same tree as the receipt contributes reports.
                try:
                    verification = read_json(verified)
                except (OSError, ValueError):
                    verification = {}
                if isinstance(verification, dict) and verification.get('tree') == prepared.get('tree'):
                    held.append(verification)
            read = {(report['declaration'], report['statement_hash_after'])
                    for source in held for report in source.get('statement_reports', [])}
            where = 'prepared.json' if organizer else (
                'prepared.json or the last completed verify result for this candidate')
            errors += ['The check at the publication reports a changed statement hash. '
                       f'The runner found no match for this declaration and new hash in {where}. '
                       + statement_report_words(report)
                       for report in checked['statement_reports']
                       if (report['declaration'], report['statement_hash_after']) not in read]
            conflict = False
            differing = []
            if not organizer and errors:
                # Another publication may have introduced the same name in a different module.
                conflict = any(new['entries'][name]['module'] != entry['module']
                               for name, entry in index['entries'].items() if name in new['entries'])
            elif not organizer and (checked['added'] or checked['replaced']):
                # Imports can change what Lean makes of the same candidate files. Each declaration that differs
                # is named with what the receipt holds of it and what the index of this build holds, so that the
                # peer who reconciles the candidate starts from the difference and need not find it again.
                for name in checked['added'] + checked['replaced']:
                    before = prepared['entries'].get(name)
                    after = new['entries'][name]
                    now = {**{key: after[key] for key in ('kind', 'statement_hash', 'lean_proof', 'uses')},
                           'premises': proof_premises(after, new['entries'])}
                    changed = {key: {'prepared': before[key] if before else None, 'now': value}
                               for key, value in now.items() if before is None or before[key] != value}
                    if changed:
                        conflict = True
                        differing.append({
                            'declaration': name, 'changed': changed,
                            'reason': f'{name} no longer matches prepared.json. ' + (
                                '; '.join(f"{key} — {json.dumps(pair['prepared'], ensure_ascii=False)} in "
                                          f"prepared.json, {json.dumps(pair['now'], ensure_ascii=False)} now"
                                          for key, pair in changed.items())
                                if before else 'prepared.json has no entry for it')
                            + '. Compare the declaration, its statement and proof dependencies under the '
                              'current imports.'})
                errors += [item['reason'] for item in differing]
            if conflict:
                # The candidate's modules were built together. Reconcile them together.
                earlier = publication.get('withheld') or {}
                return self.reconcile(publication, {
                    'replace': [], 'texts': [], 'resolutions': [], 'whole': True,
                    'pipeline': earlier.get('pipeline') or uid('p'),
                    'conflicts': [*earlier.get('conflicts', []),
                                  *(differing or ({'reason': error} for error in errors))]})
            if errors:
                return self.publication_failed(publication, '; '.join(errors))
            # A concurrent publication can bring in the same proposition under another name.
            # Run the advisory comparison only after validating the effective, still frozen proposal.
            if checked['added'] or checked['replaced']:
                before = new.get('matches')
                pairs = match_plan(new, checked['added'], records)
                if pairs and not publication.get('comparison'):
                    from lean_broker import NoBroker
                    try:
                        publication['comparison'] = start_build(
                            self.instance, stage / 'lean', self.model['library'], 'runner', None, [], pairs,
                            targets=[], index=new, unmeasured=self.settings['lean']['calibration_expect_mb'])
                    except NoBroker:
                        return False
                    self.save()
                    return False
                if pairs:
                    confirm_matches(new, pairs, outcome)
                if pairs or new['matches'] != before:
                    write_json_compact(stage / 'index.json', new)
            # The index records the axioms Lean reported. Compilation alone cannot establish that
            # kernel checking was enabled for every declaration. See operator/results.md.
            applied = {key: checked[key] for key in ('added', 'replaced', 'records', 'retired')}
            withheld = publication.get('withheld')
            if withheld:
                # Read by a replay with the rest of the change (knowledge.change_event): what the change leaves out,
                # and the pipeline that reconciles it (queue_reconciliation).
                applied['withheld'] = {key: withheld[key] for key in ('pipeline', 'replace', 'texts', 'resolutions',
                                                                      'conflicts', 'questions') if key in withheld}
            publication.update(applied=applied, stage='commit')
            self.save()
        return True

    def separate_candidate(self, publication, receipt, index):
        """Record and return the parts that need reconciliation with the current canon.

        A concurrent publication can replace a text or proof the peer also changed. Hold that part
        and the items linked to it by canon.separate. Those rules cannot detect every dependency
        in prose. Check the remaining proof replacements together against the current library.
        If they would lose settlement, hold all the replacements.

        Without a conflict the reviewed change can proceed, even if its only contribution is the
        explanation in the log. With a conflict, defer the whole candidate if a new module name
        is taken, if an evidence file or a bibliography entry conflicts (canon.supporting_files), or if
        no independent material remains (canon.carries_anything). Otherwise publish the remainder
        under the existing verdicts.

        Keep the reconciliation pipeline ID across retries so applied.json points to the pipeline
        that receives the deferred work, the available versions and the review.
        """
        earlier = publication.pop('withheld', None) or {}
        canon = Canon(self.instance)
        change, records = self.effective_change(publication)
        question = lambda qid: canonical_question(self.model, qid)
        statement = lambda name: self.model['elements'].get(name, {}).get('statement_of')
        conflicts = publication_conflicts(canon, change, records, receipt, index, question)
        withheld = separate(change, conflicts, index, statement, question)
        remaining = [item['declaration'] for item in withhold(change, withheld)['replace']]
        if remaining:
            try:
                self.check_replacements(publication, receipt, records, remaining)
            except ValueError as exc:
                conflicts += [{'declaration': name, 'reason': str(exc)} for name in remaining]
                withheld = separate(change, conflicts, index, statement, question)
        taken = [{'module': relative, 'reason': f'the module {relative} already exists in the canon. '
                                                'Another publication added it after the peer prepared this candidate.'}
                 for relative in change['modules'] if (canon.lean / relative).exists()]
        # An operator may have published a question under a peer's proposed ID.
        if change['questions']:
            assessment = read_json(self.session_dir(publication['session']) / 'output/assessment.json')
            admitted = {row['proposal'] for row in assessment['questions'] if row['verdict'] == 'admitted'}
            reserved = taken_question_ids(self.model)
            occupied = sorted(qid for qid in admitted if qid.casefold() in reserved)
            if occupied:
                withheld['questions'] = occupied
                conflicts.extend({'question': qid, 'reason': (
                    f'Proposed question {qid} now names an existing question or alias. Compare the proposal '
                    'in the frozen candidate with the published question. If a separate question is needed, '
                    'propose it under your own peer session ID with a new label.')}
                    for qid in occupied)
        try:
            supporting_files(canon, self.publication_candidate(publication), change)
        except CanonError as exc:
            # Citations and evidence references can occur anywhere in the proposal.
            taken.append({'reason': str(exc)})
        conflicts += taken
        if not conflicts:
            return None
        withheld.update(conflicts=conflicts, pipeline=earlier.get('pipeline') or uid('p'),
                        whole=bool(taken) or not carries_anything(withhold(change, withheld)))
        publication['withheld'] = withheld
        return withheld

    def check_replacements(self, publication, receipt, records, replaced):
        """Refuse, with a ValueError, proofs of a candidate that no longer keep a settled statement settled.

        What the peer's output and the review's assessment were checked for (check.change_check,
        check.assessment_check), asked again of the research as it now is, for the proofs `replaced` that review
        put in place. While the candidate waited for its review and for its turn here, a statement can have come
        to be settled through the proof the candidate replaces alone, and a statement the new proof names can have
        stopped being settled; the statement would then no longer stay settled under the new proof. And the review
        was asked to confirm and accept such a proof, with the theorems of the candidate it rests on, only where
        the statement was settled through the old proof alone when the review ended."""
        faults = relationship_errors(self.model, records, receipt['added'], replaced)
        if faults:
            raise ValueError('; '.join(faults))
        rows = read_json(self.session_dir(publication['session']) / 'output/assessment.json')['elements']
        for name in replaced:
            stays_settled(self.model, receipt, name, replaced)
            withheld = unaccepted(self.model, receipt, rows, name, replaced)
            if withheld:
                statement = self.model['elements'][name]['statement_of']
                required = carried_by(self.model, name, replaced)
                guarantee = 'formal settlement' if 'formal' in required else 'settlement'
                raise ValueError(
                    f'Replacing {", ".join(replaced)} would remove every proof currently providing '
                    f'{guarantee} of {statement}. Installation requires confirmation and acceptance of the '
                    f'new proof of {name}. The same requirement applies to each theorem the candidate adds '
                    'if the proof relies on it directly or through other new theorems. '
                    f'Check the verdicts and reasons in assessment.json for {", ".join(withheld)}. '
                    'Each of these proofs lacks confirmation, acceptance or both.')
        # The new proofs taken together, under the verdicts of the review (check.unsettled_after). A publication
        # made meanwhile can have given a statement that the new proofs name a proof which rests on a statement
        # whose proof this candidate replaces.
        lost = unsettled_after(self.model, receipt, records, replaced, rows)
        if lost:
            raise ValueError(
                f"{', '.join(lost)} would no longer be settled if the runner installed the replacements for "
                f"{', '.join(replaced)} together. Given the current canon and the reviewer’s verdicts, "
                'no accepted proof from settled premises would remain for the affected statements. '
                'Check how the proofs depend on one another.')

    def reconcile(self, publication, withheld):
        """Give a reviewed candidate of which nothing can be published to reconciliation (separate_candidate).

        Review recommended publication, but no part can be published separately on the current canon.
        So the review is not cancelled, and no peer of the same pipeline makes the candidate again from the
        producer's work alone, as after a candidate that does not build (publication_failed). A peer of a pipeline
        of its own is given the candidate, the review and the versions that conflict (queue_reconciliation). The
        review's pipeline ends with nothing published, its session as `integrated` with `withheld`, as a review
        that excluded its candidate ends (finish). What the candidate and the review reported of the index is kept
        for the organizers (keep_reports).

        Save the decision with the reconciliation job. A restart can then finish closing
        the parent without trying to publish its candidate again. Return False to stop
        this publication (advance_build)."""
        job = self.state['jobs'][publication['job']]
        sid = publication['session']
        if publication['stage'] != 'reconcile':
            self.keep_reports('publication_failed', sid, job)
            publication.update(stage='reconcile', withheld=withheld)
        if not any(sid + suffix in self.state['seen_requests'] for suffix in (':repairs', ':reconciliation')):
            self.queue_reconciliation(sid, job, withheld, None)
        self.state['sessions'][sid].update(status='integrated', record=None, withheld=True)
        self.close(job, 'done')
        self.state['pipelines'][job['pipeline']]['stage'] = 'done'
        self.state['publication'] = None
        self.archive_due = True
        self.save()
        stage = self.instance / 'runner' / ('stage-' + publication['event']['id'])
        if stage.exists():
            remove_tree(stage)
        return False

    def queue_followups(self, sid, job, withheld, cid):
        """What follows the publication of a review's work: a reconciliation where the publication held a part back
        (queue_reconciliation), which takes in what the review wants repaired, and otherwise what the review wants
        repaired alone (queue_repairs)."""
        if withheld:
            self.queue_reconciliation(sid, job, withheld, cid)
        else:
            self.queue_repairs(sid, job)

    def queue_reconciliation(self, sid, job, withheld, cid):
        """Assign deferred work and any requested repairs to a single peer.

        cid identifies the partial publication, or is None for a complete
        deferral. Use the pipeline ID reserved in withheld. Link it to the
        original pipeline through submission.task so intake_chain can follow
        the work through later repairs and reconciliations.

        Reconciliation alone uses no repair round. Preserve the repair flag
        if the original work was itself a repair. When the reviewer requests
        a new repair, use the review submission and append a link to the
        reconciliation report. Store its folder name in submission.reconciliation
        in case the repairs already include a folder named reconciliation.

        Record the submission before closing the review. After a restart,
        seen_requests prevents a second assignment."""
        repairs = self.session_dir(sid) / 'output/repairs'
        requested = self.repair_submission(sid, job)
        combined = requested is not None
        name = sid + (':repairs' if combined else ':reconciliation')
        if name in self.state['seen_requests']:
            return
        parent = self.state['pipelines'][job['pipeline']]
        above = parent.get('submission') or {}
        folder = 'reconciliation' if not (repairs / 'reconciliation').exists() else 'reconciliation-' + sid
        outcome = f'published part of the candidate as change {cid}' if cid else 'published none of the candidate'
        if combined:
            submission = {**requested, 'change': cid, 'reconciliation': folder}
        else:
            submission = {'by': sid, 'role': 'reconciliation', 'task': parent['id'], 'change': cid,
                          'reconciliation': folder,
                          'repair': above.get('role') == 'review' or above.get('repair') is True,
                          'reason': f'Reconcile the deferred work from pipeline {parent["id"]} with the current canon. '
                                    f'The runner {outcome}. In task.source, open output/report.md for the assignment '
                                    f'and output/{folder}/conflicts.json for the versions available to compare.'}

        # An exploration hands its question to the next peer only if its contribution has yet to appear.
        # For q0 the contribution is in the change description, published with any separable part.
        question = (self.producer_question(parent['producer']) if parent['role'] == 'explore'
                    else above.get('held_question'))
        if question:
            question = canonical_question(self.model, question)
            if not cid or any(path.startswith('questions/') and canonical_question(
                    self.model, PurePosixPath(path).stem) == question for path in withheld['texts']):
                submission['held_question'] = question

        def fill(output):
            if combined:
                shutil.copytree(repairs, output, copy_function=copy_to_disk)
            else:
                output.mkdir()
            text = self.write_reconciliation(output / folder, folder, job, sid, withheld, cid)
            if combined:
                repaired = (output / 'report.md').read_text(encoding='utf-8-sig').rstrip()
                write_text(output / 'report.md', (
                    f'{repaired}\n\n## Reconciliation requested by the runner\n\n'
                    'Address the repairs above and the publication conflict in one candidate. '
                    f'Open `{folder}/report.md` in this output folder to see what the runner deferred '
                    'and where to find the original files.\n'))
                write_text(output / folder / 'report.md', text)
            else:
                write_text(output / 'report.md', text)

        self.take_submission(name, self.submission_source(name, None, submission, fill), submission,
                             withheld['pipeline'])

    def write_reconciliation(self, target, folder, job, review, withheld, cid):
        """Write into the folder `target` what a peer needs to reconcile what a publication held back, and return
        the text of its report. `folder` is the name of `target` within the submission's output/, by which the
        report names the files. `job` is the review's job, `review` its session, and `cid` the change in which the
        rest was published, or None.

        For each deferred text, `proposed/` holds the proposal and `base/` holds the canon text it was
        written against. Both use the candidate path so that proposals for questions later merged
        retain separate bases. `current/` holds the present text at its path in the canon.
        For each proof held back, `proposed/` holds the candidate's declaration at its path in the
        candidate, or nothing where the replacement named no file and so proposed to keep the declaration,
        and `base/lean/` and `current/lean/` hold the declaration as the canon
        held it when the candidate was prepared and as it holds it now, under the path of its name. The base is
        found in the instance's Git history (text_in_history, declaration_in_history), and conflicts.json names the
        commit of each. A base that the history does not give back is named as not found. conflicts.json holds all
        of it with the conflicts and their reasons. The candidate, the review, the peer and the producer are named
        by their folders, which stay where they are."""
        canon = Canon(self.instance)
        candidate = Path(job['task']['candidate'])
        receipt = read_json(candidate / PREPARED)
        change = load_change(candidate)
        index = canon.load_index()
        target.mkdir(parents=True)

        def kept(kind, relative, data):
            path = target / kind / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('wb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            return f'{folder}/{kind}/{relative}'

        texts = []
        for text in withheld['texts']:
            kind, _, relative = text.partition('/')
            place = (f'questions/{canonical_question(self.model, PurePosixPath(relative).stem)}.md'
                     if kind == 'questions' else text)
            row = {'candidate': text, 'canon': place,
                   'proposed': kept('proposed', text, (candidate / text).read_bytes()),
                   'base': None, 'base_commit': None, 'current': None}
            base = receipt['text_bases'].get(text)
            if text not in receipt['text_bases'] or base is None:
                row['base_state'] = 'empty'
            else:
                found = text_in_history(self.instance, 'canon/' + place, base)
                if not found and kind == 'questions':
                    # The account may have gone straight into history when the questions merged.
                    for alias in question_aliases(self.model, PurePosixPath(place).stem):
                        found = text_in_history(self.instance, f'canon/questions/{alias}.md', base)
                        if found:
                            break
                row['base_state'] = 'found' if found else 'not found'
                if found:
                    row.update(base_commit=found[0], base=kept('base', text, found[1]))
            if (canon.root / place).is_file():
                row['current'] = kept('current', place, (canon.root / place).read_bytes())
            texts.append(row)
        proofs = []
        for item in change['replace']:
            name = item['declaration']
            if name not in withheld['replace']:
                continue
            row = {'declaration': name,
                   'proposed': kept('proposed', item['file'], (candidate / item['file']).read_bytes()) if 'file' in item else None,
                   'imports': item['imports'], 'base': None, 'base_commit': None, 'current': None}
            relative = f'lean/{name_path(name)}.lean'
            found = declaration_in_history(self.instance, name, receipt['bases'].get(name), receipt['revision'])
            row['base_state'] = 'found' if found else 'not found'
            if found:
                row.update(base_commit=found[0], base=kept('base', relative, found[1].encode('utf-8')))
            entry = index['entries'].get(name)
            if entry and (canon.lean / entry['file']).is_file():
                source = (canon.lean / entry['file']).read_text(encoding='utf-8').replace('\r\n', '\n')
                row['current'] = kept('current', relative, declaration_text(source, entry['span']).encode('utf-8'))
            proofs.append(row)
        resolutions = [item for item in change['resolutions'] if item['id'] in withheld['resolutions']]
        review_folder, pipeline = self.session_dir(review), self.state['pipelines'][job['pipeline']]
        write_json(target / 'conflicts.json', {
            'change': cid, 'whole': withheld['whole'], 'conflicts': withheld['conflicts'], 'texts': texts,
            'proofs': proofs, 'resolutions': resolutions, 'candidate': str(candidate), 'review': str(review_folder),
            'peer': job['task']['peer'], 'source': job['task']['source'], 'pipeline': pipeline['id']})

        def version(row, key):
            if row[key]:
                return f'`{row[key]}`' + (f' (commit `{row["base_commit"]}`)' if key == 'base' else '')
            if key == 'current':
                if 'declaration' in row:
                    return f'the runner could not retrieve a declaration named `{row["declaration"]}` from the canon'
                return f'no file at `canon/{row["canon"]}`'
            if row['base_state'] == 'empty':
                return 'the preparation receipt lists no earlier version of this text'
            if 'declaration' in row:
                return (f'the runner could not recover this version. Look up `{row["declaration"]}` in earlier '
                        'versions of `canon/index.json` in the instance’s Git history to find its file under `canon/lean/`.')
            return 'the runner could not recover this version. Check the path and any earlier names in Git.'

        lines = [f'# Reconcile the candidate from pipeline `{pipeline["id"]}`', '']
        if cid:
            lines += [f'The runner published part of the candidate as change `{cid}`. Prepare a new candidate '
                      'for the work the runner deferred.\n\n'
                      f'In the instance, read `knowledge/changes/{cid}/applied.json` for the declarations and '
                      'records the runner installed and the items it deferred. Check published accounts and '
                      'resolutions against the evidence that entered the canon. Refer to published elements '
                      'by their current names.\n\n'
                      'A description or question account may say this change supplied a proof the runner deferred. '
                      'Check any claims that rely on the deferred work. If you find a discrepancy, explain it '
                      'in your change description and alert the researchers it affects.', '']
        else:
            lines += ['The runner published none of this candidate. A single conflict can prevent publication '
                      'of work that needs no correction. Compare the entire candidate with the current canon, '
                      'starting from the frozen copy. In your new candidate, include everything that still '
                      'adds to the canon, even if this report lists no individual items.', '']
        lines += [f'Reviewer `{review}` recommended publication. Check the verdicts and reasons for each '
                  'element before relying on a proof. The reviewer may have declined a replacement, withheld '
                  'acceptance or left a proof unconfirmed. Your new candidate will receive a full independent review.', '',
                  '## Why the runner deferred this work', '']
        lines += ['- ' + conflict['reason'].rstrip('.') + '.' for conflict in withheld['conflicts']]
        lines += ['', '## Sources', '',
                  f'- Frozen candidate, including `change.json` and `prepared.json` — `{candidate}`',
                  f'- Original assessment — `{review_folder / "output/assessment.json"}`. The `feedback` field '
                  'names a file in the same folder.',
                  f'- Original peer’s session — `{job["task"]["peer"]}`',
                  f'- Source work — `{job["task"]["source"]}`',
                  f'- Conflict details — `{folder}/conflicts.json`', '',
                  f'For paths beginning with `{folder}/`, start in the `output/` folder under `task.source`, '
                  'even when this report is in a subfolder.\n\n'
                  'For each deferred item, compare the proposal with the version recorded at preparation '
                  'and the version in the canon when the runner wrote this report. The runner saved copies '
                  f'where it could. Even with a copy under `{folder}/current/`, check the live canon for later changes. '
                  'Use the change log and the history of each affected element or question to trace what changed.', '']
        if texts or proofs or resolutions:
            lines += ['## Deferred items', '',
                      'The runner can defer related items together. A conflict over a record can also hold '
                      'back a replacement proof. A conflict over a question account can delay its resolution.', '']
        if proofs:
            lines += ['The files listed for each proposed replacement contain Lean declarations. '
                      'The written argument can change even when the Lean text stays the same. Compare the '
                      'records too, including `## Proof`, `proves` and `refutes`. If the record is missing from '
                      'this list, consult the frozen candidate, the published record and the element’s history '
                      'to find the argument the peer used. Say which versions you could verify.', '']
        for row in texts:
            lines += [f'### Text for `{row["canon"]}`', '',
                      f'- Proposed in `{row["candidate"]}` — `{row["proposed"]}`',
                      f'- When the peer prepared the candidate — {version(row, "base")}',
                      f'- When the runner prepared this report — {version(row, "current")}', '']
        for row in proofs:
            lines += [f'### Proposed replacement of `{row["declaration"]}`', '',
                      f'- Proposed declaration — `{row["proposed"]}`' if row['proposed'] else
                      '- Proposed declaration — none. The candidate named no Lean file and so kept the Lean '
                      'declaration it was prepared against',
                      f'- When the peer prepared the candidate — {version(row, "base")}',
                      f'- When the runner prepared this report — {version(row, "current")}']
            if row['imports']:
                lines.append('- Proposed imports — ' + ', '.join(f'`{name}`' for name in row['imports']))
            lines.append('')
        for item in resolutions:
            lines += [f'The runner deferred proposed resolution `{item["id"]}` with the account of question '
                      f'`{item["question"]}`. Follow any merges to the surviving question. If several proposed '
                      'accounts now concern that question, combine what still applies in one account. '
                      'Read the question as it stands now. Propose a resolution alongside the revised '
                      'account only if it answers that question.', '']
        lines += ['## Prepare the new candidate', '',
                  'Preserve what each contribution established and correct any defects you confirm in the '
                  'deferred work. Before omitting a duplicate result, check whether it offers a different proof '
                  'worth keeping. In the change description, explain what the runner deferred, what you kept '
                  'from each version and what the canon already covers.', '']
        return '\n'.join(lines)

    def keep_replaced_proofs(self, publication, index):
        """Leave in the history the Lean text of every proof this publication takes out of the source.

        `index` is the staged index as publish read it, or None for a publication that staged none.

        It runs before the new sources are installed. A repeat after a crash finds the entry already
        written, sources that no longer match the old index, or sources and an index that are already
        those of the stage, and writes nothing then."""
        event, applied = publication['event'], publication['applied']
        canon = Canon(self.instance)
        stage = self.instance / 'runner' / ('stage-' + event['id'])
        names = applied['replaced'] + [item['into'] for item in applied['retired']]
        # A publication that takes no proof out of the source leaves nothing here. The canon's index is read
        # whole, and it grows with the library, so it is read only for a publication that takes one out.
        if index is None or not names or not (stage / 'lean').exists():
            return
        old, new = canon.load_index()['entries'], index['entries']
        for name in names:
            if name not in old or name not in new:
                continue
            if (canon.history / name_path(name) / f"{event['sequence']:06d}-proof.md").exists():
                continue
            source = canon.lean / old[name]['file']
            if not source.is_file():
                continue
            before = declaration_text(source.read_text(encoding='utf-8').replace('\r\n', '\n'), old[name]['span'])
            after = declaration_text((stage / 'lean' / new[name]['file']).read_text(encoding='utf-8').replace('\r\n', '\n'),
                                     new[name]['span'])
            if sha256_text(before) == old[name]['source_sha'] and before != after:
                history_entry(canon, name, 'proof', event['sequence'], event['id'], before, after,
                              'lean/' + new[name]['file'])

    def install_canon(self, publication, index):
        """Put the built module root and its index in place of the canon's. Each step can be repeated after a crash.

        `index` is the staged index as publish read it, or None for a publication that changed no Lean source
        and staged none. The stage is left in place: publish removes it once the publication is saved as installed.

        Only a publication that changed or removed a module flushes the staged files before saving
        its build. Install modules only in that case. A text-only publication needs no copy, and
        any unflushed files left after a power loss may be empty."""
        event = publication['event']
        canon = Canon(self.instance)
        stage = self.instance / 'runner' / ('stage-' + event['id'])
        if (stage / 'lean').exists() and (publication['changed'] or publication['removed']):
            (stage / 'lean' / (EXTRACT_MODULE + '.lean')).unlink(missing_ok=True)
            sync_tree(stage / 'lean', canon.lean)
        if index is not None:
            write_json(canon.index, index)

    def publish(self):
        """Carry the current publication forward, and start the next one in the queue when none is underway."""
        if not self.state['publication'] and self.state['publish_queue']:
            # The item leaves the queue in the save that records its publication (prepare_questions,
            # prepare_descriptions, prepare_publication), so it still waits there in the state the runner saves
            # when preparing it fails.
            item = self.state['publish_queue'][0]
            if item['kind'] == 'questions':
                self.prepare_questions(item)
            elif item['kind'] == 'descriptions':
                self.prepare_descriptions(item)
            else:
                self.prepare_publication(item['session'], self.state['jobs'][item['job']], item['kind'])
        publication = self.state['publication']
        if not publication:
            return
        event = publication['event']
        kind = event['kind']
        sid = publication['session']
        job = self.state['jobs'][publication['job']] if publication['job'] else None
        if publication['stage'] == 'commit':
            if kind == 'change' and not publication.get('installed') and not self.candidate_matches(publication):
                return
        elif kind in ('change', 'organization') and not self.advance_build(publication):
            return
        canon = Canon(self.instance)
        destination = self.instance / 'knowledge' / event['folder']
        applied = publication.get('applied')
        # The descriptions of an operator publication (prepare_descriptions), whose event is an organization
        # without a session; nothing for every other publication.
        described = publication.get('descriptions')
        if kind == 'organization' and not described and not publication.get('installed'):
            # Before the event is written: the merges are read against the questions as they stood before this
            # publication (self.model), and a runner that starts after the event was written has them merged.
            self.join_question_texts(publication)
        if not destination.exists():
            stage = self.instance / 'runner' / ('event-' + event['id'])
            if stage.exists():
                remove_tree(stage)
            if kind == 'change':
                shutil.copytree(self.session_dir(sid) / 'output', stage, copy_function=copy_to_disk)
                withheld = publication.get('withheld')
                if withheld:
                    # The change as it is published: without the replacements and the resolutions it held back, which
                    # a replay would otherwise take for published (knowledge.change_event), and with review's
                    # commentary on the texts it published alone.
                    published = read_json(self.publication_candidate(publication) / 'change.json')
                    published.update(
                        replace=[item for item in published.get('replace', [])
                                 if item.get('declaration') not in withheld['replace']],
                        resolutions=[item for item in published.get('resolutions', [])
                                     if item.get('id') not in withheld['resolutions']])
                    if withheld.get('questions'):
                        published['questions'] = [item for item in published['questions']
                                                  if item['id'] not in withheld['questions']]
                    write_json(stage / 'change.json', published)
                    assessment = read_json(stage / 'assessment.json')
                    if isinstance(assessment.get('entry_reviews'), dict):
                        assessment['entry_reviews'] = {path: comment for path, comment in assessment['entry_reviews'].items()
                                                       if path not in withheld['texts']}
                        write_json(stage / 'assessment.json', assessment)
                else:
                    copy_to_disk(self.publication_candidate(publication) / 'change.json', stage / 'change.json')
                # What the peer reported of the index, from the candidate's descriptions/reports.json: a replay
                # reads it here (knowledge.change_event). The name belongs to that file in a published change, so
                # whatever the review's output has under it, a file or a folder, is taken out of the stage
                # first: it does not stand where a candidate without reports left none, and a folder of that
                # name does not make the copy of the candidate's file fail.
                reports = self.publication_candidate(publication) / canon_index.REPORTS
                place = stage / 'index_reports.json'
                if place.is_dir():
                    remove_tree(place)
                else:
                    place.unlink(missing_ok=True)
                if reports.is_file():
                    copy_to_disk(reports, place)
                write_json(stage / 'applied.json', applied)
                pipeline = self.state['pipelines'][job['pipeline']]
                provenance = {'producer_session': pipeline['producer'], 'peer_session': pipeline['peer'],
                              'review_session': sid, 'pipeline': pipeline['id']}
                if 'submission' in pipeline:
                    # Who gave the work a peer, of which task and why (take_submission): the producer of such a
                    # pipeline is the folder of the submission, in which no session ran.
                    provenance['submission'] = pipeline['submission']
                write_json(stage / 'provenance.json', provenance)
                verified = self.session_dir(sid) / 'work/verify/outcome.json'
                if verified.is_file():
                    copy_to_disk(verified, stage / 'verify.json')
            elif kind == 'questions':
                stage.mkdir()
                write_json(stage / 'questions.json', publication['questions'])
            elif described:
                stage.mkdir()
                # The canon's index does not change while this publication runs, so a repeat names the same.
                written, skipped = in_index(canon.load_index(), operator_descriptions(described['folder']))
                # `revision` is the revision of the canon the texts were written against (the describe command).
                write_json(stage / 'descriptions.json', {
                    'source': described['source'], 'reason': described['reason'], 'revision': described['revision'],
                    'modules': written['modules'], 'folders': written['folders'], 'skipped': skipped,
                    'at': described['at']})
                tests = Path(described['folder']) / 'descriptions/tests.json'
                if tests.is_file():
                    copy_to_disk(tests, stage / 'tests.json')
                # What a replay reads of an organization (knowledge.organization_event, knowledge.in_canon).
                write_json(stage / 'organization.json', {'batch': [], 'merge_questions': []})
                write_json(stage / 'applied.json', {'added': [], 'replaced': [], 'records': [], 'retired': []})
            elif kind == 'organization':
                stage.mkdir()
                output = self.session_dir(sid) / 'output'
                if (output / 'change.json').is_file():
                    copy_to_disk(output / 'change.json', stage / 'change.json')
                # The changes this organizer answers for are the runner's account and not the organizer's to give
                # (make_pack): they are written into what a replay reads (knowledge.organization_event).
                organization = read_json(output / 'organization.json')
                organization['batch'] = list(job['task'].get('batch', []))
                write_json(stage / 'organization.json', organization)
                write_json(stage / 'applied.json', applied or {'added': [], 'replaced': [], 'records': [], 'retired': []})
            else:
                shutil.copytree(self.session_dir(sid) / 'output', stage, copy_function=copy_to_disk)
            # knowledge/questions/ appears with an instance's first operator publication of questions.
            destination.parent.mkdir(exist_ok=True)
            rename_directory(stage, destination)
        # The event is written before the canon is put in place, and a replay counts the event of a change to
        # the library only once the index carries its sequence (knowledge.replay). Every command a session
        # runs replays, at whatever moment of a publication it is called. It then has the canon without this
        # change or with it, and in the second case each proof the change brought has the verdict of its
        # review. An index in place before its event would show such a reader complete proofs without a
        # verdict, and a proof without a verdict stands as accepted (knowledge.standing_of).
        event_path = self.instance / 'knowledge/events' / (event['id'] + '.json')
        if not event_path.exists():
            write_json(event_path, event)
            # The event and its folder go into the one file from which the commands read the published events
            # (knowledge.carried_events). A runner that ends between the two lines leaves the event out of
            # that file, and the next runner adds it at its start (run).
            self.carry_events([event_path.name])
        # The canon's index as this pass leaves it in place, where the pass holds it: the replays below take it
        # and do not read the file once more. None where the pass has not read it.
        current = None
        if not publication.get('installed'):
            if applied is not None:
                candidate = self.publication_candidate(publication)
                # Without the texts and resolutions the publication held back. The replacements it held back stay
                # in the list: as for one that review declined, the canon keeps the evidence of the declaration
                # (canon.apply_written), and so it does for a record that is held back.
                withheld = publication.get('withheld') or {}
                whole = load_change(candidate)
                change = {**withhold(whole, {**withheld, 'replace': []}), 'replace': whole['replace']}
                staged_index = self.instance / 'runner' / ('stage-' + event['id']) / 'index.json'
                index = read_json(staged_index) if staged_index.exists() else None
                self.keep_replaced_proofs(publication, index)
                assessment = (read_json(self.session_dir(sid) / 'output/assessment.json') if kind == 'change' else None)
                # The index this publication leaves: the staged one, or the canon's own when no Lean source changed.
                after = current = index if index is not None else canon.load_index()
                carried = apply_written(canon, candidate, change, applied, event['sequence'], event['id'],
                                        assessment.get('entry_reviews') if assessment else None,
                                        lambda qid: canonical_question(self.model, qid), after)
                if assessment:
                    self.record_declined(publication, candidate, assessment)
                for item in applied['retired']:
                    # The alternative's record goes with its declaration; the statement's own record stays.
                    old = record_file(canon, item['alternative'])
                    if old.is_file():
                        target = canon.history / name_path(item['alternative']) / f"{event['sequence']:06d}-retired.md"
                        target.parent.mkdir(parents=True, exist_ok=True)
                        replace_file(old, target)
                # A replay reads the index and the summary of the records, and no record itself (knowledge.new_model).
                # So the written part is in place first, and the summary is gathered from it while the index in
                # place is still the one from before this change: from the summary in place and the records that
                # this publication wrote, the only ones that can differ from it (knowledge.record_summary).
                # When the structural revision changes, make the corresponding summary available
                # before installing the index. A restart between the two replacements must still
                # show the written proofs that belong to the new revision (knowledge.new_model).
                # The summary of the descriptions is gathered at the same point and takes its place before the
                # index. It says when each module came (`since`), and where it has not said so yet it takes that
                # from the research as it stood before this publication, which self.model is for as long as the
                # index in place is the earlier one. Written first, the summary is the same when this step is
                # done again, wherever the runner ended (canon_index.gather). A reader that comes between has
                # the summary of this publication and the index from before it. The listings take the modules
                # from the index, so the line of a module that the index does not have yet is not shown, and a
                # module whose line went to the history with this publication shows as one that has none yet.
                summary_file = canon.root / 'records.json'
                summary = record_summary(self.instance, after,
                                         read_json(summary_file) if summary_file.exists() else None,
                                         applied['records'])
                self.write_descriptions(canon_index.gather(self.instance, after, event['sequence'], carried,
                                                           self.model['module_since']))
                if index is not None:
                    pending_summary = self.instance / 'runner' / f"records-{index['revision']}.json"
                    write_json(pending_summary, summary)
                self.install_canon(publication, index)
                if index is not None:
                    replace_file(pending_summary, summary_file)
                else:
                    write_json(summary_file, summary)
            elif described:
                # No Lean source and no element changes, so nothing is built and the index stays. The texts are
                # read from the copy the command made, each is written with its history, and the summary is
                # gathered from the files. A repeat finds each text in place and gathers the same summary.
                index = canon.load_index()
                carried = canon_index.apply_descriptions(canon, operator_descriptions(described['folder']),
                                                         canon_index.test_results(described['folder']),
                                                         index, event['sequence'], event['id'], described['revision'])
                self.write_descriptions(canon_index.gather(self.instance, index, event['sequence'], carried,
                                                           self.model['module_since']))
            publication['installed'] = True
            self.save()
        # The stage is removed only here, after the save that marks the canon as installed. A removal can stop
        # part-way, when the runner is ended or Windows refuses a file that another process holds. A runner that
        # installed again from what such a removal left would take the missing modules out of the canon (sync_tree).
        staged = self.instance / 'runner' / ('stage-' + event['id'])
        if staged.exists():
            remove_tree(staged)
        self.read_research(current)
        self.attempt_dispatch_ready()
        render(self.instance, self.model, board(self.instance, self.state, self.model), state=self.state)
        if not git(self.instance, 'log', '-1', '--format=%H', '--', 'knowledge/' + event['folder']):
            # The commit takes in whatever stands under the two folders. A runner that ended inside a write left
            # there the file it was writing beside its destination, and that file is no part of the research.
            # Nor is what Python left beside a script (canon.DERIVED): a script of the canon's evidence or of a
            # published review's output that was run where it stands leaves it there, and so does the output of
            # a review that comes into knowledge/ whole. A package takes its knowledge archive from the commit
            # (package.knowledge_archive), and that file names the path of its source on this machine.
            # Published folders arrive by rename. Evidence and Lean files arrive
            # through .installing files. Neither uses _write_chunks at its destination.
            remove_unfinished_writes(self.instance / 'knowledge',
                                     exclude=('changes', 'reviews', 'organizations', 'questions', 'descriptions'))
            remove_unfinished_writes(canon.root, exclude=('evidence', 'lean'))
            for tree in ('knowledge', 'canon'):
                remove_derived(self.instance / tree)
            # Git writes the index under .git/index.lock and, while that file stands, refuses every command that
            # writes the index. A Git command that was ended inside its work, as when the machine goes down, leaves
            # the file behind. Only the runner writes the index of this repository, one runner at a time (run) and
            # one Git command at a time, so a lock that stands here belongs to no command that still runs.
            (self.instance / '.git/index.lock').unlink(missing_ok=True)
            # With -f: Git leaves out of `add` what an ignore rule names, and such a rule can stand in a .gitignore
            # that came with a candidate's evidence or in the Git configuration of whoever runs the instance.
            git(self.instance, 'add', '-A', '-f', '--', 'knowledge', 'canon')
            git(self.instance, 'commit', '-m', 'Publish ' + event['id'], '--', 'knowledge', 'canon')
        if event['kind'] in ('change', 'review'):
            self.queue_followups(sid, job, publication.get('withheld'), event['id'])
        if sid:
            self.state['sessions'][sid]['status'] = 'integrated'
        if job:
            self.close(job, 'done')
            job['record'] = event['id']
            if job['pipeline']:
                self.state['pipelines'][job['pipeline']].update(stage='done', record=event['id'])
        if event['kind'] == 'review':
            self.state['processed_concerns'] = sorted(set(self.state['processed_concerns']) | set(job['task']['concerns']))
            self.state['processed_conflicts'] = sorted(set(self.state['processed_conflicts']) | set(job['task']['conflicts']))
        if not described:
            # A publication of descriptions alone changes no element, so no session is told that the canon changed.
            self.notify(event)
        self.state['publication'] = None
        self.state['complete'] = root_solved(self.model)
        self.archive_due = True
        self.save()

    def carry_events(self, names=None):
        """Append to runner/events.jsonl the events of the event files `names`, or, without `names`, every
        published event that the file lacks (knowledge.carry_events).

        Nothing the runner does next depends on that file: it is a copy of what stands under knowledge/, and
        a command reads from its folder each event that the file does not hold (knowledge.carried_events).
        So where the file cannot be written, the error is left in status for the operator and the runner
        goes on, as with the reports it keeps of a candidate (keep_reports). The events that are missing
        from the file are added when a runner next starts (run). The state is saved with the error, because
        status reads the saved state: after the call at a runner's start a pass saves the state only once
        something in it has changed, and the pass that follows a lack of memory begins from the saved
        state (run)."""
        try:
            carry_events(self.instance, names)
        except OSError as exc:
            self.state['last_error'] = {'at': time.time(), 'error': f'runner/events.jsonl was not written: {exc}'}
            self.save()

    def write_descriptions(self, summary):
        """Put the gathered summary of the descriptions in place, where it differs from the one that is there.

        An instance without any description has no such file, and none is made for it: a summary without
        a description is what the missing file reads as (canon_index.read_summary), and what it would say
        of when the modules came is made again, from the research, by the first publication that leaves a
        description (canon_index.gather)."""
        path = Canon(self.instance).root / 'descriptions.json'
        described = any(summary[key] for key in canon_index.KINDS.values())
        if (described or path.exists()) and summary != canon_index.read_summary(self.instance):
            write_json(path, summary)

    def notify(self, event):
        eid = event['id']
        notice = {
            'change': f'The runner published a change. Use `log {eid}` in `commands.canon` to see additions, '
                      'proof replacements and deferrals. Check the current evidence for claims you rely on.',
            'review': f'The runner published a comprehensive review. See `knowledge/reviews/{eid}/assessment.json` '
                      'in the instance. For findings that affect your work, check which actions took effect. '
                      'For a change of verdict, check which proof version the reviewer examined.',
            'organization': f'The organizer’s decision is in `knowledge/organizations/{eid}/organization.json` '
                            'in the instance. Check for changes to the names, proofs or questions you use.',
            'questions': f'The operator published questions. See `knowledge/questions/{eid}/questions.json` '
                         'in the instance. For a question relevant to your work, use `question <id>` in '
                         '`commands.canon` to read the current wording and any account.',
        }[event['kind']]
        for sid, session in self.active():
            directory = self.session_dir(sid) / 'inbox'
            directory.mkdir(exist_ok=True)
            write_json(directory / (eid + '.json'), {'event': eid, 'kind': event['kind'],
                                                     'revision': event['sequence'], 'text': notice})

    def collect(self):
        if self.state['publication'] or self.state['publish_queue']:
            self.publish()
        for sid, s in list(self.active()):
            if s['status'] not in ('starting', 'running'):
                # Its work is done. As publishing it waits in the publication queue, and publish() carries it
                # from here. Any other status it took during this pass, after the list of this loop was made:
                # collecting an earlier session carried the queue forward (finish), and the publication of this
                # one ended there, published or refused. Collected now, a refused review would be queued again.
                continue
            session = self.session_dir(sid)
            # Read again only when the file has changed (read_json_cached): this runs on every pass.
            current = read_json_cached(session / 'end-check.json')
            if current is not None and s.get('end_check') != current:
                s['end_check'] = current
                self.save()
            if not s.get('end_check') and not (session / 'GO').exists():
                # The gate of this session was never opened: its host has left no record of it. dispatch starts
                # the host, saves its identity and only then writes GO, and the host waits at the gate until GO
                # or CANCEL is there, or until the runner that started it has ended (runtime_support.wait_for_go).
                # The cancellation ends a host that still waits there, as after a pass that the runner gave up
                # for lack of memory once it had started the host and before it wrote GO (run). A host that has
                # passed the gate does not read GO again, and it writes its record of the session before the
                # first turn (ending.supervise), which the lines above take into the state as `end_check`. A
                # session that removes GO from its own folder after that is at work, and it is not cancelled.
                (session / 'CANCEL').touch()
            # A live host can still replace the receipt with the next turn's process.
            host_live = alive(s.get('host'))
            data = read_json_cached(session / 'process.json')
            if data is not None and s.get('cli') != data['process']:
                s['cli'] = data['process']
                self.save()
            if host_live or alive(s.get('cli')):
                continue
            # The host has exited, so this poll reaps it. finish() takes the session off the active
            # list, after which no later pass would poll its host again.
            child = self.hosts.pop(sid, None)
            if child is not None:
                child.poll()
            exit_file = session / 'exit.json'
            if exit_file.exists():
                s.update(read_json(exit_file))
            # Both processes have exited. Once finish saves retention and
            # usage together, retrying the handoff needs no new stream scan.
            if not s.get('retained') or 'usage' not in s:
                s['usage'] = usage(session, s['provider'], s['model'], self.settings['prices'])
            self.finish(sid, s)

    def ensure_broker(self):
        """Start the Lean broker when none is alive, at most every ten seconds, without waiting for it."""
        from lean_broker import Paths, broker_alive, launch_broker
        if self.broker is not None and self.broker.poll() is not None:
            self.broker = None
        paths = Paths(self.instance)
        if broker_alive(paths) or time.monotonic() - self.broker_attempt < 10:
            return
        self.broker_attempt = time.monotonic()
        self.broker = launch_broker(paths)

    # -- the settled root against the root as it was posed ------------------------------------------------

    def check_root(self):
        """Once the root is formally settled, compare its statement with the root the first commit fixed.

        Publication checks hold the statement hash of the root and of what its statement rests on,
        the text of definitions and the original definition modules (canon.check_applied,
        canon.check_definition_modules). Compare both indexes again here (canon.statement_differences).
        Compare the files as well, since the index can omit private helpers. Even a comment can account
        for a file difference. These comparisons compile nothing and cannot establish semantic equivalence.

        Keep the last comparison even if settlement lapses. Reuse it for the same settling proof
        and structural revision. On a new comparison, request comprehensive review only if the
        differences are nonempty and differ from the previous list.
        """
        settlement = root_settlement(self.model)
        if settlement is None:
            return
        root = self.model['root']
        proof = sorted(settlement['proofs'], key=lambda name: (name != root, name))[0]
        record = self.state.get('root_check')
        if record and record['proof'] == proof and record['revision'] == self.model['revision']:
            return
        commit = first_commit(self.instance)
        first = json.loads(git(self.instance, 'show', commit + ':canon/index.json'))
        differences = statement_differences(first, Canon(self.instance).load_index(), self.model['root_declaration'])
        # Git compares the files, so that a conversion of line endings between the repository and the working
        # files is no difference. With renames detected, a module moved to another path would be listed under
        # its new path alone.
        files = {'canon/lean/' + module_file(module): module for module in definition_modules(self.instance)}
        if files:
            listed = git(self.instance, 'diff', '--name-only', '--no-renames', '-z', commit, '--', *files)
            differences += [f'the file for definition module {files[path]} differs from the first commit'
                            for path in sorted(listed.split('\0')) if path]
        checked = {'proof': proof, 'revision': self.model['revision'], 'compared_with_commit': commit,
                   'status': 'changed' if differences else 'unchanged', 'differences': differences, 'at': time.time()}
        if differences and not (record and record['differences'] == differences):
            # A restart before the state save must reuse the request from this comparison.
            comparison = json.dumps([record, commit, proof, checked['revision'], differences], sort_keys=True)
            key = uuid.uuid5(uuid.NAMESPACE_URL, 'do-math:root-check:' + comparison).hex
            request = self.instance / 'control/requests' / ('request' + key + '.json')
            if not request.exists():
                write_json(request, {'kind': 'review', 'elements': [proof], 'concerns': [],
                                     'reason': f'Check whether `{proof}` proves the root as stated in the first commit '
                                               f'(`{commit}`) or proves its negation. At library revision '
                                               f'{checked["revision"]}, the runner counted this proof as a formal '
                                               'solution. Comparing the root and its dependencies with that commit '
                                               'revealed the differences below. A file can change without changing '
                                               'the mathematics. Compare the sources and explain how each difference '
                                               'affects the statement or proof, if at all.\n\n'
                                               + '\n'.join('- ' + item for item in differences)})
            checked['review_request'] = str(request)
        self.state['root_check'] = checked
        self.save()

    def conflicts(self):
        """Map each conflict key to the declarations and proof versions on each side.

        A finding can revise a verdict without changing the proof's original publication ID.
        Reviewing the same proofs again need not produce a new key (knowledge.apply_findings).
        """
        elements = self.model['elements']
        conflicts = {}
        for name in self.model['contested']:
            positive, negative = self.model['conflict_proofs'][name]
            ids = sorted(str((elements[p]['verdict'] or {}).get('change')) for p in set(positive) | set(negative))
            conflicts[name + ':' + ','.join(ids)] = {
                'statement': {p: proof_version(self.model, p) for p in positive},
                'negation': {p: proof_version(self.model, p) for p in negative}}
        return conflicts

    def populate(self):
        model = self.model
        pending = [j for j in self.state['jobs'].values() if j['status'] in ('pending', 'running')]
        if not any(j['role'] == 'review' and j['task']['kind'] == 'comprehensive' for j in pending):
            concerns = [key for key, value in model['concerns'].items()
                        if value['status'] != 'cleared' and key not in self.state['processed_concerns']]
            conflicts = {key: proofs for key, proofs in self.conflicts().items()
                         if key not in self.state['processed_conflicts']}
            if concerns or conflicts:
                purpose = ('Investigate the concerns or conflicts listed in this assignment. Identify the proof '
                           'versions involved, check whether each problem persists and trace its effects on '
                           'other arguments.')
                if conflicts:
                    purpose += (' Each conflict names a statement followed by the publication IDs of the '
                                'opposing proofs. None means the proof has no recorded publication ID. '
                                'The IDs are sorted and can repeat. Their order does not identify the sides. '
                                'Look up each conflict in `task.conflict_proofs` for the names and versions on '
                                'each side when the runner requested this review. Use `view <element> --full` '
                                'to check each proof and its current verdict. A later review can change a '
                                'verdict without changing the ID in this list.')
                self.enqueue('review', {'kind': 'comprehensive', 'concerns': concerns, 'conflicts': list(conflicts),
                                        'conflict_proofs': conflicts, 'purpose': purpose})
        # One formalizer at a time holds a statement whole, whichever of its proofs it was given, so a formalizer
        # still at work keeps the statement when the proof to formalize becomes another declaration of it, and when
        # an organizer retires the declaration it was given into another (knowledge.statement_now).
        active = {statement_now(model, p['element']) for p in self.state['pipelines'].values()
                  if p['role'] == 'formalizer' and p['stage'] != 'done'}
        # While an intake holds formalizers back (intake_hold), none is made: those due when it ends are made then,
        # from the canon as the intake leaves it. Nor is one made while the run drains: a formalizer is new research,
        # and those due when the operator resumes are made then.
        for name in () if intake_hold(self.state) or self.draining() else model['formalizable']:
            if statement_now(model, name) not in active:
                # The changes of the formalizers that were given this proof, also under the name of a declaration
                # that an organizer has since retired into this one (knowledge.organization_event). What such a
                # formalizer submitted while its task went on, and what a review wanted repaired in any of these
                # changes, was published from a pipeline of its own, which was made later and names the pipeline
                # it came from under `submission` (take_submission). The changes published from those pipelines
                # are among them.
                given = {name, *model['retired'].get(name, [])}
                tasks, previous = set(), []
                for pid, p in self.state['pipelines'].items():
                    if ((p['role'] == 'formalizer' and p['element'] in given)
                            or (p.get('submission') or {}).get('task') in tasks):
                        tasks.add(pid)
                        if p['record']:
                            previous.append(p['record'])
                self.producer('formalizer', {'element': name, 'previous_changes': previous})
        # Only make_pack selects batch IDs, always from published changes. Build the list at launch.
        due = len(model['changes']) - len(model['organized'])
        if due >= self.settings['organizer_every_records'] and not any(j['role'] == 'organizer' for j in pending):
            # make_pack fixes the batch from the published changes when the organizer launches.
            self.enqueue('organizer', {})

    def current_availability(self):
        return availability_view(self.model, board(self.instance, self.state, self.model),
                                 self.state['attempt_availability_epoch'])

    def finish_no_research(self, sid, session, job, outcome):
        """Terminal for this session even when its separate availability report is stale.

        An explorer that took no question closes the same way, and the questions it can have left are
        recorded below; only attempts report that no worthwhile nonduplicative work remains."""
        observed = None
        if session['role'] == 'attempt':
            try:
                observed = reported_availability(self.session_dir(sid), outcome)
            except (OSError, ValueError) as exc:
                session['availability_report'] = {'status': 'invalid', 'error': str(exc)}
        if observed is not None:
            current = self.current_availability()
            # The report judges the view that its snapshot names, and the session is collected later. The
            # report is stale where something has happened in between that ends the wait such a report asks
            # for: the operator asked for a reconsideration (ingest_inputs), work opened, or an attempt that had
            # described no work described its first and so found work where the report found none
            # (attempt_dispatch_ready). The last is asked here against the snapshot: once the report is
            # accepted, the wait is ended against the view of the pass before, which begins as `current`
            # and already holds that description.
            if (observed['epoch'] != current['epoch']
                    or opening_since(observed, current)
                    or self.attempt_registered_since(observed, current)):
                session['availability_report'] = {'status': 'stale'}
            else:
                self.state['attempt_dispatch_gate'] = {
                    'mode': 'suppressed', 'reported_by': sid,
                    'snapshot': outcome['availability']['snapshot'],
                    'baseline': current, 'probe_session': None,
                    'reason': NO_NONDUPLICATIVE_WORK}
                session['availability_report'] = {'status': 'accepted'}
        met, left = job.get('questions_met'), None
        if met:
            # An explorer ends here when it found no free question, and also when it left every free one
            # (roles/explore.md). It does not say which, and a question it left stays free. The questions
            # that were free both when it was launched and now are the ones it can have left. The next
            # explorer would be asked the same of the same questions, so none is launched while exactly
            # these are free and nothing has been published since this one was launched (question_slot).
            # The sequence is that of the launch: a publication made while the explorer ran can have come
            # after it read the questions.
            # The free questions are read before the session is marked as ended, as the declaration of a
            # producer is read before the producer is marked complete (finish): a failed read ends the
            # runner, and in the state it then saves (run) the session is still to be collected.
            left = {'session': sid, 'sequence': met['sequence'],
                    'free': sorted(set(met['free']) & set(self.question_view()['free']))}
        session.update(status='ended', disposition='no_research')
        job['status'] = 'done'
        self.state['pipelines'][job['pipeline']].update(stage='done', disposition='no_research')
        if met:
            del job['questions_met']
            self.state['questions_left'] = left
        self.archive_due = True
        self.save()

    def attempt_registered_since(self, baseline, current):
        """Whether an attempt whose task had no description of its work has described it since `baseline` was
        taken.

        A report that no worthwhile nonduplicative work remains is one attempt's judgment. An attempt whose task
        had no description when the reporting attempt looked, and that describes its work afterwards, found work
        where the report found none. Where it does so before the report is collected, the report is stale:
        `baseline` is then the view that the report names (finish_no_research). Where it does so after the
        report was accepted, the suppression ends as it does when the attempt of a reassessment describes its
        work: `baseline` is then the view of the pass before (attempt_dispatch_ready), and since no new attempt
        is launched while attempts are suppressed (dispatch), the task of that attempt was begun before the
        report.

        The current `by` must identify the producer's folder, and the baseline must have no `by` for this
        pipeline. A handover alone can change the producer's ID while preserving an earlier description.
        A peer's description concerns work already under way."""
        return any(pipeline['role'] == 'attempt' and pipeline['producer']
                   and (current['work'].get(pid) or {}).get('by') == pipeline['producer']
                   and not (baseline['work'].get(pid) or {}).get('by')
                   for pid, pipeline in self.state['pipelines'].items())

    def reassessment_pending(self, sid):
        """A reassessment can still be under way between two sessions of the same job."""
        session = self.state['sessions'].get(sid)
        if not session:
            return False
        job = self.state['jobs'][session['job']]
        return (session['status'] in ACTIVE_STATUSES
                or (job['status'] == 'pending' and bool(job['task'].get('continues'))))

    def attempt_dispatch_ready(self):
        gate = self.state['attempt_dispatch_gate']
        if gate is None:
            return True
        before = gate.copy()  # The baseline is replaced below, never edited in place.
        current = self.current_availability()
        if gate['mode'] == 'suppressed':
            if self.attempt_registered_since(gate['baseline'], current):
                # The state in which a reassessment leaves the gate once its attempt has registered, below.
                self.state['attempt_dispatch_gate'] = None
                self.save()
                return True
            reason = opening_since(gate['baseline'], current)
            if reason:
                gate.update(mode='reassess', reason=reason, probe_session=None)
        # The baseline follows the view from pass to pass. A settled element that leaves the work that remains
        # is then new when it is reopened, which is a new opportunity, and a description is new against the view
        # of the pass before (attempt_registered_since). Publication revisions alone, and descriptions other than
        # the first of an attempt's task, do not release suppression.
        gate['baseline'] = current
        sid = gate['probe_session']
        if gate['mode'] == 'reassess' and sid:
            if work_entry(self.instance, sid):
                self.state['attempt_dispatch_gate'] = None
                self.save()
                return True
            if not self.reassessment_pending(sid):
                gate['probe_session'] = None
        if before != gate:
            self.save()
        return gate['mode'] == 'reassess' and gate['probe_session'] is None

    def launch_due(self):
        """Attempt and exploration launches share one spacing, so each new attempt or explorer can
        describe its work or take its question before the next one reads the board."""
        last = self.state.get('last_launch')
        return last is None or time.time() - last >= self.settings['launch_interval']

    def waits_for_its_kind(self, job):
        """Whether a comprehensive review or organizer waits for another of its kind that is running.

        Those launch one at a time: dispatch_pending() holds the waiting one back until the running one
        has finished."""
        if job['role'] == 'organizer' or (job['role'] == 'review' and job['task']['kind'] == 'comprehensive'):
            return any(other['status'] == 'running' and other['role'] == job['role']
                       and other['task'].get('kind') == job['task'].get('kind')
                       for other in self.state['jobs'].values())
        return False

    def room(self, jobs=None):
        """Count free slots after active sessions and jobs waiting out a retry delay."""
        return self.settings['max_sessions'] - len(self.active()) - self.delayed(jobs)

    def delayed(self, jobs=None):
        """Count jobs held back only by a retry delay, among `jobs` or all jobs if omitted.

        A session that is cut off, or whose output fails its check, leaves its job waiting until `not_before`
        (retry). Until then the slot of that session stays the job's against the work that would be offered a
        slot after it: the job is counted with the active sessions where the runner asks whether a slot is
        free for a waiting job that comes after it in the order of dispatch_pending, which gives the jobs up
        to that one as `jobs`, and for a new attempt or exploration, which comes after every waiting job
        (schedule). Were the job passed by, the slot would go to that work in the same pass, and the job, its
        delay over, would wait for a running session to end. A job that comes before it in that order is not
        held back: it would be offered the slot first when the delay is over as well, so holding it back
        would leave the slot empty through the delay and give the waiting job nothing. A job is counted only
        while a model of its role's list can be launched for it and no other of its kind is running
        (selection, waits_for_its_kind): a block can last until a provider's reset and the other job as long
        as its session, far beyond a delay, so such a job leaves its slot to other work. What holds back or
        cancels a new attempt, exploration or formalizer is asked of a counted job once its time has come
        (dispatch_pending), so the count keeps a slot for such a job no longer than its delay. A job that something
        else holds back (held) is not counted either: an intake, a drain or a submission that a peer
        waits for can each last far beyond a delay."""
        now = time.time()
        return sum(1 for job in (self.state['jobs'].values() if jobs is None else jobs)
                   if job['status'] == 'pending' and job['not_before'] > now
                   and not self.held(job)
                   and not self.waits_for_its_kind(job) and self.selection(job['role'], job) is not None)

    def room_for_new_producer(self, jobs=None):
        """Whether more slots remain than peers and reviews wait. Only then does a new attempt, exploration or
        formalizer start.

        A peer or review counts whatever it waits for, and counts once: the slot that it may keep through a retry delay
        (delayed) is left out of the remaining slots here. Other jobs, a task that goes on in a further session
        included, are not asked this: a peer can wait for a submission whose own peer and review need a slot.
        `jobs` are the jobs up to a waiting producer in the order of dispatch_pending, which puts every peer
        and review before a new producer, or all jobs if omitted."""
        jobs = list(self.state['jobs'].values() if jobs is None else jobs)
        waiting = sum(1 for job in jobs if job['status'] == 'pending' and job['role'] in ('peer', 'review'))
        return self.room([job for job in jobs if job['role'] not in ('peer', 'review')]) > waiting

    def question_view(self, launching=False):
        """Free, occupied and choosing questions as the runner counts them.

        A pending exploration starting from scratch has no researcher choosing yet.
        An interrupted dispatch may have saved a provisional assignment before the
        session was registered. Ignore these rows when launching so that two waiting
        explorations cannot each count the other against the last free question.

        An exploration whose task was handed over (hand_over) waits to launch as well, and its question is
        held: the session that takes the task on continues with it. Its pipeline stays among the rows."""
        rows = board(self.instance, self.state, self.model)
        if launching:
            pending = {j['pipeline'] for j in self.state['jobs'].values()
                       if j['role'] == 'explore' and j['status'] == 'pending'
                       and not j['task'].get('continues')}
            rows = [row for row in rows if row['pipeline'] not in pending]
        return question_availability(self.instance, self.state, self.model, rows)

    def question_slot(self, launching=False):
        """Whether one more explorer could still find a question of its own.

        Explorers whose pipelines hold no question yet are choosing among the free questions. With
        launching, a pending exploration is being launched, and every pending exploration's
        pipeline is left out of the count, except one whose task was handed over and waits for the
        session that continues it (question_view): each waiting job is decided on its own
        pass, against the questions the launches before it leave free, and the one launched becomes
        a producing row that the next pass counts. Without a job to dispatch, waiting jobs count, so
        that schedule() does not create another exploration for a question a waiting one will take.

        There is no such question while the free questions are the ones that the last explorer to end
        without research can have left (finish_no_research) and nothing has been published since that
        explorer was launched: the next explorer would be asked the same of the same questions. A
        publication ends that, and so does any change of the free questions, when another becomes free
        or one of them is taken or leased. The record is part of the saved state, so a runner that is
        started again holds explorers back in the same way."""
        view = self.question_view(launching=launching)
        left = self.state.get('questions_left')
        if left and left['sequence'] == self.model['sequence'] and set(left['free']) == set(view['free']):
            return False
        return len(view['free']) > len(view['choosing'])

    def dispatch_pending(self, *, stopped=False):
        """Launch the waiting jobs that can launch now, in the order in which a free slot is offered.

        A job whose task was handed over (hand_over) comes before every other, whatever its role. The
        sessions that hand a task on are one stage, as one long session would be, and one long session would
        not have given up its slot. While such a job waits, its task's description stays on the board and its
        question stays held, and a wait behind the work of the other roles would have no bound, since that work keeps
        arriving. A chain of sessions has at most one such job, so these jobs do not pile up ahead of review.
        After them, and among them, the roles come in the order of PRIORITY, and the jobs of one role in the
        order in which they were created. A task keeps `continues` once a session has taken it on, so its
        job stands in the same place when that session fails and the job waits again (retry).

        The order says who is offered a slot first. A job that cannot launch now for want of a model or
        behind another of its kind reserves nothing: it is passed by, and the slot goes to the next job that
        can. A job that only waits out the delay of a failure keeps a slot from the jobs after it in this
        order (delayed), and each waiting peer or review keeps one from new producers (room_for_new_producer)."""
        changed = False
        ordered = sorted((job for job in self.state['jobs'].values() if job['status'] == 'pending'),
                         key=lambda j: (not j['task'].get('continues'), PRIORITY[j['role']]))
        free = None
        for place, job in enumerate(ordered):
            # A job whose last session handed its task over continues work that is under way (hand_over).
            # What cancels or holds back a new attempt, exploration or formalizer does not apply to it, apart from
            # the hold of an intake (held).
            fresh = not job['task'].get('continues')
            if self.state['complete'] and fresh and job['role'] in ('attempt', 'explore'):
                job['status'] = 'cancelled'
                if job['pipeline']:
                    self.state['pipelines'][job['pipeline']]['stage'] = 'done'
                changed = True
                continue
            if job['role'] == 'formalizer' and fresh and job['task']['element'] not in self.model['formalizable']:
                job['status'] = 'cancelled'
                self.state['pipelines'][job['pipeline']]['stage'] = 'done'
                changed = True
                continue
            # Keep cancelling obsolete jobs even when no launch is possible.
            if stopped or (self.instance / 'control/STOP').exists():
                continue
            # No sessions are collected during this pass. Retry delays can
            # expire, so count them separately at each position in the queue.
            if free is None:
                free = self.room(())
            if free <= 0 or self.delayed(ordered[:place + 1]) >= free:
                continue
            if fresh and job['role'] in PRODUCERS and not self.room_for_new_producer(ordered[:place + 1]):
                continue
            # An intake, a drain or a submission that a peer waits for holds the job back (held). Nothing below
            # is asked of it, so the hold neither spends the launch interval nor uses up a request for an
            # exploration.
            if self.held(job):
                continue
            if job['role'] == 'explore' and fresh and (not self.launch_due() or not self.question_slot(launching=True)):
                continue
            if job['role'] == 'attempt' and fresh:
                if not self.attempt_dispatch_ready():
                    continue
                if not self.model['remaining']:
                    continue
                if not self.launch_due():
                    continue
                if self.state['explore_requested'] and self.selection('explore') and self.question_slot():
                    # An exploration that can launch now outranks the attempt; schedule() creates it
                    # after this pass. A request without a free question does not hold the attempt.
                    continue
            if self.waits_for_its_kind(job):
                continue
            if job['not_before'] <= time.time() and self.dispatch(job['id']):
                free -= 1
        if changed:
            self.save()

    def schedule(self):
        self.populate()
        self.dispatch_pending()
        # A hold leaves the exploration request, launch interval and counts unchanged.
        if self.state['complete'] or intake_hold(self.state) or self.draining():
            return
        self.schedule_research()

    def schedule_research(self):
        """Start new attempts and explorations while there is room for them (room_for_new_producer)."""
        while self.room_for_new_producer():
            if (self.instance / 'control/STOP').exists() or self.draining():
                break
            # Whether another attempt would duplicate work under way is the judgment of the attempts, which
            # report it (finish_no_research); the runner asks only whether work remains for the root.
            available = bool(self.model['remaining'])
            self.attempt_dispatch_ready()
            suppressed = (self.state['attempt_dispatch_gate'] or {}).get('mode') == 'suppressed'
            if not available or suppressed:
                # Capacity that no attempt can use goes to understanding. The request is renewed
                # after every exploration launched here, so free questions fill one by one.
                if not self.state['explore_requested']:
                    self.state['explore_requested'] = True
                    self.save()
            if (self.state['explore_requested'] and self.launch_due()
                    and self.selection('explore') and self.question_slot()):
                # The request is consumed by the launch; while no explorer can be launched for want of a
                # question (question_slot) it stays in force, and attempts are not held for it. Before the
                # launch interval has passed the request waits; the attempt below waits for the same interval.
                key = self.producer('explore')
                if not self.dispatch(key):
                    # The queued exploration launches from dispatch_pending() on a later pass.
                    break
                continue
            # The waiting jobs were offered the free slots first (dispatch_pending). One that still waits for a
            # model or for another of its kind holds no attempt back, and one that waits out its retry delay
            # keeps its slot, which the condition of this loop counts as in use (delayed).
            if (not available or not self.launch_due()
                    or not self.attempt_dispatch_ready() or not self.selection('attempt')):
                break
            key = self.producer('attempt')
            self.dispatch(key)

    def refresh(self):
        rows = board(self.instance, self.state, self.model)
        investigations = [(j['id'], j['status']) for j in self.state['jobs'].values()
                          if j['role'] == 'review' and j['task']['kind'] == 'comprehensive']
        signature = (rows, self.model['sequence'], investigations)
        if signature != self.last_board:
            # A change of the board leaves the research as it is. The views that hold the research alone were
            # written when this runner last made its model (publish), or are written here on its first pass.
            render(self.instance, self.model, rows, research=self.last_board is None, state=self.state)
            self.last_board = signature

    def ingest_inputs(self):
        waiting = unseen_requests(self.instance, self.state, self.unknown_requests)
        # Use file times to approximate submission order, breaking ties by name. The name of a
        # request is random, and requests wait together when they were made while no runner was alive. In
        # the order of the names, the correction of a description could be published before the text it
        # corrects, which would then stand in the canon, and of two requests that place a question under
        # one ID either could be the one that is refused.
        # A withdrawal can sort before its intake, for example when both have the same timestamp.
        # Defer just those withdrawals until their intakes have been collected or refused. The runner
        # advances no intake until it has processed this batch, including after a restart.
        pending = {path.name for path in waiting}
        waiting.sort(key=lambda p: (p.stat().st_mtime_ns, p.name))
        for path in waiting:
            pending.discard(path.name)
            request = read_json(path)
            if request['kind'] == 'withdrawal' and request['intake'] in pending:
                waiting.append(path)
                continue
            if request['kind'] == 'descriptions':
                try:
                    operator_descriptions(request['folder'])
                except ValueError as exc:
                    # As for questions below: the refusal is left in status for the operator.
                    self.state['last_error'] = {'at': time.time(),
                                                'error': f'descriptions request {path.name} refused: {exc}'}
                    self.state['seen_requests'].append(path.name)
                    self.save()
                    continue
                # The descriptions take their turn in the publication queue, as questions do, and the request
                # counts as collected in the same save. The texts stay in the copy the command made. `revision` is
                # the revision of the canon the texts were written against, as the command recorded it.
                self.state['publish_queue'].append({'kind': 'descriptions', 'request': path.name,
                                                    'reason': request['reason'], 'folder': request['folder'],
                                                    'revision': request['revision'], 'at': time.time()})
                self.state['seen_requests'].append(path.name)
                self.save()
                self.publish()
                continue
            if request['kind'] == 'questions':
                try:
                    reason, questions = operator_questions(
                        {key: value for key, value in request.items() if key != 'kind'}, self.model)
                except ValueError as exc:
                    # A question published since the command checked the file can take an ID.
                    # The refusal is left in status for the operator, and the runner continues.
                    self.state['last_error'] = {'at': time.time(),
                                                'error': f'questions request {path.name} refused: {exc}'}
                    self.state['seen_requests'].append(path.name)
                    self.save()
                    continue
                # Another publication can be underway, waiting for its build. The questions take their
                # turn in the same queue, and the request counts as collected in the same save, so it is
                # never published twice. It is checked again when that turn comes (prepare_questions), and
                # a refusal made then names the request by the file name queued with it.
                self.state['publish_queue'].append({'kind': 'questions', 'request': path.name, 'reason': reason,
                                                    'questions': questions, 'at': time.time()})
                self.state['seen_requests'].append(path.name)
                self.save()
                self.publish()
                continue
            if request['kind'] == 'submission':
                try:
                    submission = {key: request[key] for key in ('by', 'role', 'task', 'reason')}
                    # The copy that the command made, checked as the command checked the folder it was given.
                    submission_folder(request['folder'])
                    sid = self.submission_source(path.name, request['folder'], submission)
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    if out_of_memory(exc):
                        raise
                    # As for descriptions and questions: the refusal is left in status for the operator, and the
                    # runner goes on. A request without a field, a folder that is no path, a file of the copy that
                    # cannot be read and a copy that cannot be made are refused alike: raised, each would end the
                    # runner, and the next one at its start, since the request is not yet counted as collected.
                    # The error of a copy that failed names every file that failed; the state keeps its beginning.
                    self.state['last_error'] = {'at': time.time(),
                                                'error': f'submission request {path.name} refused: {str(exc)[:2000]}'}
                    self.state['seen_requests'].append(path.name)
                    self.save()
                    continue
                # Outside the refusal: an error of the save that records the pipeline is the runner's own.
                self.take_submission(path.name, sid, submission)  # records the request as seen in its save
                continue
            if request['kind'] == 'intake':
                try:
                    # The copies that the command made, each checked as the command checked the folder it was given.
                    # They are given to peers later, one at a time (advance_intake).
                    parts = [{'folder': str(submission_folder(folder)), 'pipeline': None, 'done_at': None}
                             for folder in request['folders']]
                    reason = request['reason']
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    if out_of_memory(exc):
                        raise
                    # As for a submission: the refusal is left in status for the operator, and the runner goes on.
                    self.state['last_error'] = {'at': time.time(),
                                                'error': f'intake request {path.name} refused: {str(exc)[:2000]}'}
                    self.state['seen_requests'].append(path.name)
                    self.save()
                    continue
                # Appended last: its parts follow those of every intake collected before it (advance_intake).
                self.state.setdefault('intakes', []).append({'request': path.name, 'reason': reason, 'parts': parts,
                                                             'at': time.time(), 'ended_at': None})
                self.state['seen_requests'].append(path.name)
                self.save()
                continue
            # Save operator jobs together with their request names at the end of this iteration.
            if request['kind'] == 'review':
                task = {'kind': 'comprehensive', 'concerns': request['concerns'], 'conflicts': [],
                        'requested_elements': request['elements'], 'purpose': request['reason']}
                self.enqueue('review', task, key='operator:' + path.stem, save=False)
            elif request['kind'] == 'organize':
                self.enqueue('organizer', {}, key='operator:' + path.stem, save=False)
            elif request['kind'] == 'withdrawal':
                # The parts of the intake that have not gone to a peer are not given (advance_intake). The mark changes
                # nothing of an intake that has ended, and an intake that was refused is not there to be marked. The
                # intake request, if in this batch, has already been processed.
                for intake in self.state.get('intakes', ()):
                    if intake['request'] == request['intake']:
                        intake['withdrawn'] = True
            elif request['kind'] == 'reconsider-attempts':
                epoch = self.state['attempt_availability_epoch'] + 1
                probe = (self.state['attempt_dispatch_gate'] or {}).get('probe_session')
                if not self.reassessment_pending(probe):
                    probe = None
                baseline = availability_view(self.model, board(self.instance, self.state, self.model), epoch)
                self.state['attempt_availability_epoch'] = epoch
                self.state['attempt_dispatch_gate'] = {
                    'mode': 'reassess', 'reported_by': None, 'snapshot': None,
                    'baseline': baseline, 'probe_session': probe,
                    'reason': 'operator_request'}
            elif request['kind'] == 'unblock':
                # The operator says that the account of the provider has usage again, for instance because
                # another account was logged in. That ends the blocks that a refusal sets for the account: the
                # provider's or a model's after a usage limit of the account or of that model alone, and a
                # model's after the provider asked for usage credits for it (retention.refusal). A block with
                # another reason stays, because the account did not set it. The runner does not check what the
                # operator says: where the provider still refuses, the next session sets the block again, counted
                # as a first refusal. The session hosts read the blocks from the saved state
                # (ending.wait_to_resume), so the save below releases them as well.
                for key in [key for key, block in self.state['blocks'].items()
                            if block['reason'] in ('usage_limit', 'model_requires_usage_credits')
                            and key.partition(':')[2].partition('/')[0] == request['provider']]:
                    del self.state['blocks'][key]
            else:
                # The command that left it came with an update of the installation made after this runner started.
                # The request is not counted as collected, so the runner that is started next, on the updated code,
                # takes it up.
                self.unknown_requests.add(path.name)
                self.state['last_error'] = {'at': time.time(),
                                            'error': f'This runner does not recognize request type {request["kind"]!r}. '
                                                     f'{path.name} remains pending. Check the installed version before '
                                                     'restarting with a compatible runner. Avoid submitting a duplicate.'}
                self.save()
                continue
            self.state['seen_requests'].append(path.name)
            self.save()

    def archive(self):
        if self.archiver is not None and self.archiver.poll() is not None:
            self.archiver = None
        if self.archive_due and self.archiver is None:
            self.archive_due = False
            with (self.instance / 'runner/archive.log').open('ab') as log:
                self.archiver = subprocess.Popen([sys.executable, '-B', str(SCRIPT), '_archive', str(self.instance)],
                                                cwd=self.instance, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                                **popen_options(detached=True))

    def reload_settings(self):
        """Apply settings.json when it changes; keep the last valid settings if an edit is rejected.

        Which statements are formal is computed when the research is read, from the `lean.allowed_axioms` of the
        settings in force then (read_research), and the runner holds one model from one publication to the
        next. So where an accepted edit has changed that list, the research is read again here. Otherwise the
        runner would go on deciding by the earlier list whether the root is solved and which proofs go to a
        formalizer (tick, populate, dispatch_pending) until something is published, while `status` and every
        command of a session read the research under the new list."""
        try:
            stamp = file_stamp(self.instance / 'settings.json')
            if stamp == self.settings_stamp and not self.state.get('settings_error'):
                return
            self.settings = load_settings(self.instance)
            self.settings_stamp = stamp
        except (OSError, ValueError, KeyError, TypeError) as exc:
            # As in the Lean broker, a file caught mid-write may not change its stamp again,
            # so a rejected edit is read again on every tick until it is accepted.
            if (self.state.get('settings_error') or {}).get('error') != str(exc):
                self.state['settings_error'] = {'at': time.time(), 'error': str(exc)}
                self.save()
            return
        if self.state.get('settings_error'):
            self.state['settings_error'] = None
            self.save()
        if self.settings['lean']['allowed_axioms'] != self.model['allowed_axioms']:
            self.read_research()
            # The views that hold the research alone are written again from the new model at the next refresh.
            self.last_board = None

    def tick(self):
        self.collect()
        self.archive()
        self.reload_settings()
        complete = root_solved(self.model)
        if self.state['complete'] != complete:
            self.state['complete'] = complete
            self.save()
        # Before the requests are read, so that the review a difference asked for is taken up in this pass.
        self.check_root()
        self.ingest_inputs()
        # After the requests, so that the first part of an intake collected in this pass goes to its peer in this pass,
        # and a withdrawal collected in it takes its parts out before the next part would be given.
        self.advance_intake()
        self.attempt_dispatch_ready()
        self.refresh()
        if (self.instance / 'control/STOP').exists():
            # The stop holds back dispatch and nothing else. The work that is due is queued under it as well, as
            # the follow-ups of a session that ends under it are (finish). Without that, a runner whose root is
            # formally settled finds no job left below, takes itself for finished and exits while work is due.
            self.populate()
            self.dispatch_pending(stopped=True)
        else:
            self.schedule()
        # A drain ends the run, as a formally settled root does, once all the work under way has been processed. The
        # jobs that the drain holds back (held) would begin new research, and wait for the operator's resume: they
        # are no work under way. A drain is no settlement, and `complete` stays as the research has it.
        draining = self.draining()
        remaining = any(j['status'] in ('pending', 'running')
                        and not (draining and j['status'] == 'pending' and self.held(j) == 'drain')
                        for j in self.state['jobs'].values())
        # A request of the operator for questions or descriptions has no job and no session. Collected while
        # another publication was under way, it waits in the queue, and the runner goes on until it is published.
        # An intake that has not ended has parts that wait for their turn (advance_intake).
        waiting = bool(self.state['publication'] or self.state['publish_queue'] or intake_hold(self.state))
        finished = ((self.state['complete'] or draining) and not self.active() and not remaining and not waiting)
        if self.state['finished'] != finished:
            self.state['finished'] = finished
            self.save()
        if not self.state['finished']:
            self.ensure_broker()
        # A running archiver uses an earlier state snapshot. Dispatch any later
        # archive request before exiting; the final detached archiver can finish alone.
        return self.state['finished'] and not self.archive_due

    def run(self, token=None):
        with InstanceLock(self.instance / 'runner/lock'):
            # This runner was built before it asked for the lock (main), and until it holds the lock another
            # runner can still publish and save its state. So that the runner works from what the instance holds
            # once no other runner can change it, the state is read again here, and so is the research where it
            # has changed since this runner read it (held_research).
            self.state = self.read_state()
            # The file from which the commands read the published events is brought up with them here
            # (knowledge.carried_events): it lacks the last event where the runner before this one ended
            # between writing an event and appending it (publish).
            # The time of the start record is taken before the file of the events is written. An error of
            # that writing is recorded under last_error with its own time (carry_events), and the operator
            # tells what this runner recorded from what an earlier runner left by comparing that time with
            # the `at` of the start record (reference/operations.md). Taken where the record is written,
            # `at` would be later than such an error.
            started = time.time()
            self.carry_events()
            self.held_research()
            self.reserve = EmergencyMemory()
            self.archive_due = True
            write_json(self.instance / 'runner/process.json', {'process': self.identity, 'token': token, 'at': started})
            print(json.dumps({'started': self.identity, 'token': token, 'instance': str(self.instance)}), flush=True)
            while True:
                try:
                    if self.reserve.buffer is None:
                        # What the 512 MiB have to cover is the pass that starts again. It takes back the reserve
                        # (EmergencyMemory) and reads the state and the research again, and what that reading
                        # adds to the memory the runner holds grows with the research. A threshold that is too
                        # low does not end the runner: the pass fails for lack of memory again, the reserve is
                        # given up again, and the runner comes back to this condition.
                        if available_memory() < 512 * 1024 * 1024:
                            time.sleep(5)
                            continue
                        self.reserve.restore()
                        self.state = self.read_state()
                        self.read_research()
                        self.last_board = None
                    if self.tick():
                        return
                except Exception as exc:
                    if out_of_memory(exc):
                        self.reserve.release()
                    else:
                        # Log before saving: a second storage error must not erase
                        # the original failure's operation and call stack.
                        traceback.print_exc(file=sys.stderr)
                        self.state['last_error'] = {'at': time.time(), 'error': str(exc)}
                        self.save()
                        raise
                time.sleep(0.25)


def start(instance):
    instance = Path(instance).resolve()
    token = uuid.uuid4().hex
    stdout = instance / 'runner' / ('start-' + token + '.stdout.log')
    stderr = instance / 'runner' / ('start-' + token + '.stderr.log')
    with stdout.open('wb') as out, stderr.open('wb') as err:
        child = subprocess.Popen([sys.executable, '-B', str(SCRIPT), 'run', str(instance), '--token', token],
                                 cwd=instance, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                 **popen_options(detached=True))
    # A runner reads the whole research before it writes its start record (Runner.__init__, Runner.run), so
    # the record comes later as the research grows, and no fixed number of seconds is enough for every
    # research. The wait lasts as long as the launched process lives: the record ends it here, and a runner
    # that has exited ends it at once, below.
    while True:
        # Read the receipts after polling so an exit always gets one final check.
        code = child.poll()
        path = instance / 'runner/process.json'
        if path.exists():
            receipt = read_json(path)
            if receipt.get('token') == token and token in stdout.read_text(encoding='utf-8'):
                if ((code is None and alive(receipt['process']))
                        or (code == 0 and read_json(instance / 'runner/state.json')['finished'])):
                    # The runner's own start record names the process to end. On Windows a virtual
                    # environment's python.exe is a redirector, and the runner is its child process.
                    return {'pid': receipt['process']['pid'], 'stdout': str(stdout), 'stderr': str(stderr),
                            'instance': str(instance)}
        if code is not None:
            raise RuntimeError('runner exited before readiness. Check the startup log at ' + str(stderr))
        time.sleep(0.05)


def status(instance):
    instance = Path(instance).resolve()
    state = read_json(instance / 'runner/state.json')
    model = replay(instance)
    from lean_broker import Paths, broker_status
    rows = board(instance, state, model)
    return {'instance': str(instance), 'runner_alive': runner_alive(instance),
            'root_state': model['root_state'], 'finished': state['finished'],
            'library_counts': library_counts(model),
            # The last comparison with the first commit can outlive formal settlement (Runner.check_root).
            'root_check': state.get('root_check'),
            'stopped': (instance / 'control/STOP').exists(),
            # The control file can change after the runner last evaluated finished.
            'draining': (instance / 'control/DRAIN').exists(), **schedule_view(state),
            'intake': intake_view(state), 'board': rows,
            'attempt_dispatch': state['attempt_dispatch_gate'],
            'questions': {**question_availability(instance, state, model, rows),
                          'explore_requested': state['explore_requested']},
            'blocks': state['blocks'], 'lean': broker_status(Paths(instance)),
            'usage': accounting.usage(instance, state), 'state': state}


def archive_finished(instance):
    import lzma
    import tarfile
    try:
        with InstanceLock(Path(instance) / 'runner/archive-lock', 'archiver'):
            repeats = Repeats(instance)
            state = read_json(Path(instance) / 'runner/state.json')
            # One function says which sessions have finished processing, for this archiver and for `cleanup`, which
            # removes the folders of their compiles by the same answer (cleanup.finished_sessions).
            finished = cleanup.finished_sessions(state)
            for sid in state['sessions']:
                if sid in finished:
                    # The work folder, the raw conversation and the conversations of the sub-agents are packed
                    # apart, so that a failure of one does not keep the others in place. Nothing reads a stream
                    # after the runner has collected its session: the readable conversation and the record of what
                    # the session used are written then (Runner.finish, Runner.collect), and a session comes here
                    # only after that. The conversations of the sub-agents are copied into the session
                    # folder in that same collection (retention.capture), and no program reads the copy.
                    for pack in (archive_work, archive_raw, archive_subagents):
                        try:
                            session = Path(instance) / 'sessions' / sid
                            pack(session, repeats) if pack is archive_work else pack(session)
                        except (OSError, ValueError, RuntimeError, tarfile.TarError, lzma.LZMAError, EOFError) as exc:
                            print(json.dumps({'session': sid, 'error': str(exc)}), file=sys.stderr, flush=True)
    except RuntimeError:
        pass
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog='Use %(prog)s COMMAND --help for arguments. If a command returns a request path, it has written '
               'a file for the runner to process. Run status and look for the filename in state.seen_requests. '
               'The runner records refusals there too. Check state.last_error and the outcome of the request '
               'before retrying. See reference/operations.md in the skill folder for procedures and status fields.')
    sub = parser.add_subparsers(dest='command', required=True, metavar='COMMAND')
    commands = {
        'init': 'Create an instance and compile the initial library. Start research separately.',
        'start': 'Start the runner in the background and wait for it to signal that it is ready.',
        'run': 'Run the instance in the foreground.',
        'status': 'Show runner activity, queued work, dispatch limits, research results and reported usage.',
        'stop': 'Pause new sessions and further turns. Current turns and publication can continue.',
        'drain': 'Lift any stop and finish outstanding work without starting fresh research.',
        'resume': 'Clear both stop and drain, allowing fresh research when other controls permit.',
        'input': 'Save standing user instructions for future sessions.',
        'message': 'Queue a message for one running session.',
        'questions': 'Ask the runner to publish questions directly, without a peer or reviewer.',
        'describe': 'Ask the runner to publish index descriptions directly, without a peer or reviewer.',
        'submit': 'Ask a peer to develop one contribution for independent review.',
        'intake': 'Submit work in dependency order or request withdrawal of unassigned parts.',
        'review': 'Request a comprehensive review of published work.',
        'organize': 'Ask an organizer to review the library and update the account of the whole problem (q0).',
        'reconsider-attempts': 'Request a fresh assessment of whether a new attempt would duplicate work under way.',
        'unblock': 'Ask the runner to clear usage and credit blocks for a provider.',
        'kill-session': 'Request cancellation of one session, including any pending resumption.',
        'render': 'Rebuild the research views. Use only when the runner is off.',
        'restart-broker': 'Restart the Lean service for this instance after an environment change.',
        'cleanup': 'Reclaim space from builds, search files and caches, then pack the Git repository.',
    }
    maintenance = ('Before maintenance, run stop. Wait for current turns, queued and active publications, Lean builds '
                   'and individual compilations to finish. A session can stay open if end-check.json shows '
                   'waiting_dispatch and its CLI process has exited. For a live broker, check that '
                   'lean.state_request_answered is true in status. Check recent Lean submissions by ID '
                   'because the saved state can omit new requests. Follow operator/recovery.md before '
                   'allowing new sessions or turns.')
    details = {
        'init': 'Check the problem, source files and settings before you initialize the instance. The root '
                'is fixed for the life of the instance. The first local commit includes all settings, even '
                'environment values. Each session’s launch settings appear in saved files and in the '
                'prompt sent to the provider. If init fails, check for a partial folder before retrying. '
                'See operator/start.md.',
        'run': 'Before the first launch, follow operator/start.md to confirm the proposition with the user '
               'and obtain permission for unattended operation. '
               'Existing controls remain in effect. Check status from another shell.',
        'start': 'Before the first launch, follow operator/start.md to confirm the proposition with the user '
                 'and obtain permission for unattended operation. Existing controls remain in effect. '
                 'Compare the returned PID with the one in runner/process.json and check runner_alive in status. '
                 'A runner with no remaining work may already have exited.',
        'organize': 'You can request an organizer even when no new changes are waiting. In status, look for '
                    'the job in state.jobs. Its key is operator: followed by the request filename without .json.',
        'status': 'Read runner_alive for the process status and root_state for the mathematical result. '
                  'Check stopped and draining for active controls, blocks for limits on dispatch and state.jobs '
                  'for outstanding work. The finished flag records the runner’s last completion check. '
                  'After formal settlement or during a drain, the runner waits for sessions, outstanding '
                  'jobs, publications and intakes to finish. A drain can finish with the problem open and '
                  'jobs that would start fresh research still pending. Check for requests that arrived after '
                  'the last pass. '
                  'For formal_proved or formal_refuted, look for the last comparison with the original '
                  'proposition in root_check. The runner keeps this comparison even if the result changes. '
                  'If present, match root_check.proof to a proof listed by canon_tool.py question INSTANCE q0. '
                  'Match root_check.revision to the revision in canon/index.json, which can differ from the '
                  'publication sequence. Report any missing or stale comparison. '
                  'See operator/results.md for proof evidence and gaps in reported usage.',
        'stop': 'Check that stopped is true in status. A dispatch already in progress can still start a session. '
                'The runner can still collect requests and publish queued work. If draining was already true, '
                'both flags stay set. Use drain to continue winding down or resume to lift both controls.',
        'drain': 'Lifting a stop can let existing sessions begin another turn even if the runner is down. '
                 'Check that draining is true and stopped is false in status. If work remains and the '
                 'runner has exited, use start. Fresh attempts, explorations and formalizations wait. '
                 'A new session can take over an existing task unless an intake or another control prevents it. '
                 'Allow time for review, repairs and publication. Check finished and root_state separately.',
        'resume': 'To finish outstanding work while holding back fresh research, use drain instead. '
                  'Existing sessions can begin another turn as soon as the stop lifts, even if the runner '
                  'is down. After resume, check that stopped and draining are both false in status. '
                  'If the runner has exited, use start to continue.',
        'input': 'Check user_inputs in each new session’s input.json, including sessions that were starting '
                 'when you saved the instruction. Later instructions take precedence on the same subject. '
                 'A resumed conversation keeps its original inputs. Use message to reach current sessions '
                 'that need the instruction and missed it at launch.',
        'message': 'The returned path tells you where the message was queued. A session can end before '
                   'its next tool call. A file in messages/delivered/ means the hook picked up the message. '
                   'If the command returns a "shortened" warning, Claude shows an excerpt and a path to the '
                   'full text on delivery. Check the response or subsequent work for evidence that the '
                   'researcher acted on the message. '
                   'Use input for instructions that should also reach future sessions.',
        'questions': 'Use operator/contributions.md to check IDs and wording. A conflicting ID can cause '
                     'refusal of the whole request. Check knowledge/questions/ and the list of open questions '
                     'in knowledge/frontier.md after publication.',
        'describe': 'When you read the canon to write the descriptions, note the publication sequence shown '
                    'by canon_tool.py index INSTANCE. Pass that number to --revision. A later number can '
                    'clear reports of misleading descriptions from index --due before you see them. '
                    'Test the descriptions first as explained in operator/contributions.md. This command '
                    'carries results from descriptions/tests.json if they match the test saved in the instance. '
                    'tests_carried counts all results in the request, whatever their outcome. If the command '
                    'leaves out an existing test file, tests_left_out explains why. Without a pass, index --due '
                    'lists the published description as untested unless the canon already marks that text as tested. '
                    'No test result stops the request. '
                    'After publication, inspect knowledge/descriptions/ for skipped names and check the '
                    'current index.',
        'submit': 'The command copies the folder for the peer. Later edits to the original do not reach the peer. '
                  'After collection, find all copies of sessions/<id>/submission.json whose request field '
                  'matches the request filename. An interruption can leave a copy without a pipeline. '
                  'Match <id> to producer in state.pipelines. Follow the matching pipeline through review '
                  'and publication as explained in operator/contributions.md.',
        'intake': 'Supply --reason and one --folder per part, in dependency order. The runner waits for each '
                  'part’s review, repairs and reconciliation before assigning the next. '
                  'If this work must come before research, run stop before launch. Otherwise the runner can '
                  'refuse the intake and start research in the same pass. In status, match the original intake '
                  'filename to intake.intakes[].request. Follow operator/start.md to decide when to lift the stop. '
                  'The intake itself leaves active sessions running. While intake.held is true, no new session '
                  'can begin or take over an attempt, exploration or formalization. This hold lasts until all '
                  'intakes end. A part can finish without publication, so check what entered the canon. '
                  'To withdraw unassigned parts, use --withdraw alone. Check state.seen_requests for the '
                  'withdrawal filename, then check which parts of the original intake show withdrawn.',
        'reconsider-attempts': 'During reassessment the runner can launch one fresh attempt at a time. '
                               'Normal scheduling can resume when the researcher posts a description on the board. '
                               'In status, check attempt_dispatch and the work field in the relevant board entry. '
                               'If the runner accepts another report that all worthwhile work would duplicate '
                               'current investigations, fresh attempts pause again. Other controls still apply.',
        'review': 'Supply at least one --element or --concern. You can repeat either option. Use --reason '
                  'to tell the reviewer what to check and where to find the evidence. In status, look for '
                  'the job in state.jobs. Its key is operator: followed by the request filename without .json.',
        'unblock': 'Use this when the account can run sessions again. The runner does not check '
                   'the account. Other blocks and dispatch controls stay in effect.',
        'kill-session': 'Check the session ID and role in status first. If you cancel an attempt, exploration '
                        'or formalization, the runner normally passes any surviving files and conversation '
                        'records to a peer. '
                        'If nothing survives, it can retry the task. It can also replace an interrupted peer, '
                        'reviewer or organizer. A session can finish before cancellation takes effect. '
                        'Once the runner processes the exit, check state.sessions and the corresponding '
                        'entry in state.jobs.',
        'restart-broker': maintenance + ' A shared broker can reconnect this instance without changing its '
                          'process ID. Verify lean.version and lean.environment_key in status and build the '
                          'canon to check compatibility before restoring dispatch.',
        'cleanup': 'Use --dry-run at any time to preview removals and check for unmet conditions. '
                   'Cleanup can remove completed jobs and builds even if you have not read the results. '
                   'Save any results and logs you need outside the instance first. ' + maintenance,
    }
    # The runner starts its own hosts and archiver. Keep those entry points out of the operator menu.
    for name in (*commands, '_session', '_archive'):
        p = sub.add_parser(name, description=commands.get(name), epilog=details.get(name),
                           **({'help': commands[name]} if name in commands else {}))
        if name in ('describe', 'submit'):
            # Keep missing arguments on the existing JSON error path while showing the required pair.
            p.usage = '%(prog)s [-h] instance --folder FOLDER --reason REASON' + (
                ' --revision REVISION' if name == 'describe' else '')
        elif name == 'intake':
            p.usage = ('%(prog)s [-h] instance --folder FOLDER [--folder FOLDER ...] --reason REASON\n'
                       '       %(prog)s instance --withdraw REQUEST')
        elif name == 'review':
            p.usage = '%(prog)s [-h] instance (--element ELEMENT | --concern CONCERN) ... [--reason REASON]'
        p.add_argument('instance', type=Path, help='new folder path' if name == 'init' else 'instance folder')
        if name == 'init':
            p.add_argument('--root', required=True, type=Path, help='UTF-8 file containing the root statement in words')
            p.add_argument('--canon', required=True, type=Path,
                           help='folder containing Challenge.lean and records/ or a research-only lean/ tree')
            p.add_argument('--check-challenge', action='store_true',
                           help='require Challenge.lean. Initialization checks compilation and statement agreement. '
                                'Packaging checks publication limits separately.')
            p.add_argument('--root-declaration', required=True, help='the Lean name of the root statement')
            p.add_argument('--settings', type=Path, help='UTF-8 JSON settings file')
        if name == 'run':
            p.add_argument('--token', help=argparse.SUPPRESS)
        if name in ('input', 'questions', 'message'):
            p.add_argument('--file', required=True, type=Path,
                           help='UTF-8 JSON object with a reason and a questions array. Each question needs id, statement and grounds'
                           if name == 'questions' else 'nonempty UTF-8 text file')
        if name in ('kill-session', 'message'):
            p.add_argument('session', help='session ID from status')
        if name == 'review':
            p.add_argument('--element', action='append', default=[], help='declaration name in the canon')
            p.add_argument('--concern', action='append', default=[],
                           help='concern ID from knowledge/frontier.md in the instance')
            p.add_argument('--reason', default='The operator requested a review of the listed targets.', help='what to investigate')
        if name == 'unblock':
            p.add_argument('--provider', required=True, choices=('codex', 'claude'),
                           help='provider whose usage or credit limit has cleared')
        if name == 'describe':
            p.add_argument('--folder', type=Path,
                           help='folder containing descriptions/modules/ or descriptions/folders/')
            p.add_argument('--reason', help='why you want to publish these descriptions')
            p.add_argument('--revision', type=int, default=None,
                           help='publication sequence shown by index when you read the material')
        if name == 'submit':
            p.add_argument('--folder', type=Path,
                           help='required folder containing report.md and its supporting files')
            p.add_argument('--reason', help='required explanation for the peer')
        if name == 'intake':
            p.add_argument('--folder', type=Path, action='append', default=[],
                           help='folder containing report.md and supporting files for one part, in submission order')
            p.add_argument('--reason', help='explanation sent with every part')
            p.add_argument('--withdraw', metavar='REQUEST',
                           help='original intake request filename, including .json. Parts already marked '
                                'in_progress continue even if the peer has yet to start')
        if name == 'cleanup':
            p.add_argument('--dry-run', action='store_true',
                           help='show counts and unmet conditions without removing anything')
    args = parser.parse_args(argv)
    instance = args.instance.resolve()
    try:
        result = {'instance': str(instance)}
        if args.command == '_session':
            # The detached host takes a session directory under <instance>/sessions/.
            instance_metadata(instance.parent.parent)
            return session_host(instance)
        if args.command != 'init':
            instance_metadata(instance)
        if args.command == '_archive':
            raise_priority()
            return archive_finished(instance)
        if args.command == 'init':
            result['protected_modules'] = initialize(
                instance, args.root, args.canon, args.root_declaration, args.settings, check_challenge=args.check_challenge)
            result['challenge_checked'] = (instance / 'canon/Challenge.lean').is_file()
        elif args.command == 'run':
            runner = Runner(instance)
            try:
                # init makes the instance's first commit as its last step (initialize). The lock on the
                # definition modules and the check of a settled root read from that commit, and the commit of
                # a publication asks Git for the history (canon.definition_modules, Runner.check_root,
                # Runner.publish). When init is ended inside its Git commands, or one of them fails, the folder
                # has instance.json and a repository without a commit. A runner that began there would launch
                # sessions and end at its first publication, and at every start after it. start launches the
                # runner through this command, so a runner started in either way has passed here.
                first_commit(instance)
            except RuntimeError as exc:
                raise ValueError('the first commit of this instance cannot be read. Check the Git error below. '
                                 'If init stopped before making the first commit, follow operator/start.md '
                                 'to check the partial folder and initialize at a new path.\n'
                                 + str(exc)) from None
            runner.run(args.token)
        elif args.command == 'start':
            result = start(instance)
        elif args.command == 'status':
            result = status(instance)
        elif args.command == 'stop':
            (instance / 'control/STOP').touch()
        elif args.command == 'drain':
            # The run finishes the work under way and begins no new research (Runner.held, Runner.schedule,
            # Runner.tick). Processing goes on, so a stop is lifted: the drain is written first, so that no
            # moment between the two writes leaves dispatch free for new research.
            (instance / 'control/DRAIN').touch()
            (instance / 'control/STOP').unlink(missing_ok=True)
        elif args.command == 'resume':
            # Both ends of a run that the operator chose are lifted: the stop and the drain.
            (instance / 'control/STOP').unlink(missing_ok=True)
            (instance / 'control/DRAIN').unlink(missing_ok=True)
        elif args.command == 'input':
            content = args.file.read_text(encoding='utf-8-sig')
            if not content.strip():
                raise ValueError('empty user input')
            path = instance / 'control/inputs' / (f'{time.time_ns()}-' + uuid.uuid4().hex + '.txt')
            write_text(path, content)
            result['input'] = str(path)
        elif args.command == 'render':
            with InstanceLock(instance / 'runner/lock'):
                state, model = read_json(instance / 'runner/state.json'), replay(instance)
                render(instance, model, board(instance, state, model), state=state)
        elif args.command == 'kill-session':
            state = read_json(instance / 'runner/state.json')
            if args.session not in state['sessions']:
                raise ValueError('unknown session')
            directory = instance / 'sessions' / args.session
            receipt = read_json(directory / 'process.json') if (directory / 'process.json').exists() else {'process': None}
            if alive(state['sessions'][args.session].get('host')) or alive(receipt['process']):
                # A persistent cancellation also covers the gap between turns.
                (directory / 'CANCEL').touch()
            if alive(receipt['process']):
                try:
                    terminate_process(receipt['process'])
                except (OSError, RuntimeError):
                    # The CLI can have ended after the look above: its turn ended, or its host, which ends the
                    # CLI as well once it sees CANCEL (ending.run_turn), came first. The cancellation stands, so
                    # only a failure to end a CLI that still lives is an error of this command.
                    if alive(receipt['process']):
                        raise
            elif not alive(state['sessions'][args.session].get('host')):
                raise ValueError('session is no longer running')
            result['terminated'] = args.session
        elif args.command == 'message':
            state = read_json(instance / 'runner/state.json')
            if args.session not in state['sessions']:
                raise ValueError('unknown session')
            directory = instance / 'sessions' / args.session
            if not alive(state['sessions'][args.session].get('host')):
                raise ValueError('session is no longer running')
            content = args.file.read_text(encoding='utf-8-sig')
            if not content.strip():
                raise ValueError('empty message')
            result['message'] = str(send_message(directory, 'operator', content))
            # The Claude CLI hands a session a message whole only up to message_hook.WHOLE characters, the line that
            # names its sender included. A longer message is sent all the same, and messages/delivered/ will hold
            # its whole text if the hook picks it up. Codex is configured to pass through the hook response.
            # Neither configuration establishes that the session read a message.
            size = len(message_hook.HANDED % ('operator', content))
            if size > message_hook.WHOLE and state['sessions'][args.session]['provider'] == 'claude':
                result['shortened'] = (f'Queued {size} characters including the sender line. Claude delivers messages '
                                       f'of up to {message_hook.WHOLE:,} characters in full. If delivered, this message '
                                       'will show only the beginning and a path to the full text. Check what the '
                                       'session read and send any missing instructions in shorter messages.')
        elif args.command in ('review', 'organize', 'reconsider-attempts', 'unblock'):
            request = {'kind': args.command}
            if args.command == 'unblock':
                request['provider'] = args.provider
            if args.command == 'review':
                if not (args.element or args.concern):
                    raise ValueError('name the evidence to review with --element or --concern')
                model = replay(instance)
                unknown = ([e for e in args.element if e not in model['elements']]
                           + [c for c in args.concern if c not in model['concerns']])
                if unknown:
                    raise ValueError('unknown review target: ' + ', '.join(unknown)
                                     + '. For --element, use the declaration name shown in the canon. '
                                       'For --concern, use the concern ID listed in knowledge/frontier.md.')
                request.update(elements=args.element, concerns=args.concern, reason=args.reason)
            path = instance / 'control/requests' / (uid('request') + '.json')
            write_json(path, request)
            result['request'] = str(path)
        elif args.command == 'questions':
            reason, questions = operator_questions(json.loads(args.file.read_text(encoding='utf-8-sig')),
                                                   replay(instance))
            path = instance / 'control/requests' / (uid('request') + '.json')
            write_json(path, {'kind': 'questions', 'reason': reason, 'questions': questions})
            result['request'] = str(path)
        elif args.command == 'describe':
            if args.folder is None or args.reason is None:
                raise ValueError('describe needs --folder and --reason')
            if not args.reason.strip():
                raise ValueError('describe needs a nonempty --reason')
            described = operator_descriptions(args.folder)
            index = Canon(instance).load_index()
            unknown = in_index(index, described)[1]
            if unknown:
                raise ValueError('The index has no matching entry for ' + ', '.join(unknown)
                                 + '. Check both the name and the type of each entry. A module and a folder can '
                                   'share a name. Put module descriptions under descriptions/modules/ and folder '
                                   'descriptions under descriptions/folders/.')
            # The revision of the canon the texts were written against becomes the revision of each description
            # (canon_index.apply_descriptions). The texts were written outside the run, from the canon as it was
            # at some earlier time, and a module that came to a folder since then is one its description has not
            # seen. The revision is the number the command `index` shows: the sequence of the latest publication.
            present = replay(instance, index)['sequence']
            if args.revision is None:
                raise ValueError('Pass --revision with the number shown by index when you read the descriptions')
            revision = args.revision
            if not 0 <= revision <= present:
                raise ValueError('For --revision, use the publication sequence shown by canon_tool.py index '
                                 f'when you read the canon to write these descriptions. Expected a number '
                                 f'from 0 to {present}, got {revision}')
            # The texts are copied, in their stored form, into a folder of the request, so that the publication
            # does not depend on the folder given here staying as it is. The copy is complete before the
            # request names it: the runner collects a request as soon as its file is there.
            rid = uid('request')
            copy = instance / 'control/requests' / (rid + '-descriptions')
            copy.mkdir()
            with operator_request(instance, rid, copy) as path:
                for kind, key in canon_index.KINDS.items():
                    for name, text in described[key].items():
                        target = canon_index.description_file(copy, kind, name)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        write_text(target, text)
                # The results go with the texts where the receipt is that of a test saved in this instance
                # (canon_index.taken_results). A receipt that is not is left out, and the output says why: the
                # publication then has no result for any description and records as untested each one whose text
                # the canon does not already hold as tested (canon_index.gather), which the operator would
                # otherwise learn from the index afterwards. Without the file there is nothing to leave out and
                # nothing to say.
                results, left_out = canon_index.taken_results(args.folder, instance)
                if results:
                    write_json(copy / 'descriptions/tests.json', {'results': results})
                write_json(path, {'kind': 'descriptions', 'reason': args.reason, 'folder': str(copy),
                                  'revision': revision})
            result.update(request=str(path), modules=len(described['modules']), folders=len(described['folders']),
                          revision=revision, tests_carried=len(results))
            if left_out:
                result['tests_left_out'] = (f'descriptions/tests.json was left out: {left_out}. The request '
                                            'carries the descriptions without test results.')
        elif args.command == 'submit':
            # The operator's material, such as things that sessions left in their reports, reaches the canon
            # only through a peer and a review, as a producing session's work does (Runner.take_submission).
            if args.folder is None or args.reason is None:
                raise ValueError('submit needs --folder and --reason')
            if not args.reason.strip():
                raise ValueError('submit needs a nonempty --reason')
            # The copy is complete before the request names it (copy_submission).
            rid, copy, (files,) = copy_submission(instance, {'': submission_folder(args.folder)})
            with operator_request(instance, rid, copy) as path:
                write_json(path, {'kind': 'submission', 'folder': str(copy), 'reason': args.reason, 'by': 'operator',
                                  'role': None, 'task': None})
            result.update(request=str(path), files=files)
        elif args.command == 'intake' and args.withdraw is not None:
            # The user has decided that the parts of an intake that have not gone to a peer are not to enter: the runner
            # gives none of them, and the part under way goes on to its end (Runner.ingest_inputs, advance_intake). The
            # path that `intake` printed names the request as well as its file name does.
            if args.folder or args.reason is not None:
                raise ValueError('To withdraw unassigned parts, use --withdraw with the original request filename. '
                                 'Omit --folder and --reason.')
            name = Path(args.withdraw).name
            given = instance / 'control/requests' / name
            if not given.is_file() or read_json(given).get('kind') != 'intake':
                raise ValueError(f'This instance has no intake request named {name}. Use the original intake '
                                 'request filename, including .json. For an intake the runner accepted, '
                                 'look for intake.intakes[].request in status.')
            # Use the spelling ingest_inputs gets from the directory, including on a
            # case-insensitive volume where the operator's spelling can differ.
            actual = next((entry.name for entry in given.parent.glob('*.json')
                           if entry.name.casefold() == name.casefold() and entry.samefile(given)), None)
            if actual is None:
                raise ValueError(f'Use the original intake request filename from control/requests/: {name}')
            path = instance / 'control/requests' / (uid('request') + '.json')
            write_json(path, {'kind': 'withdrawal', 'intake': actual})
            result['request'] = str(path)
        elif args.command == 'intake':
            # The parts of a development, each of which reaches the canon as an operator submission does, one at a
            # time and in this order, while new research waits (Runner.advance_intake).
            if not args.folder or args.reason is None:
                raise ValueError('intake needs --folder, once for each part, and --reason')
            if not args.reason.strip():
                raise ValueError('intake needs a nonempty --reason')
            for folder in args.folder:
                submission_folder(folder)
            # Each part is copied into a folder of the request named by its number, as submit copies its folder, so
            # that the folders given here are not read again. The copy is complete before the request names it.
            places = {str(number): folder for number, folder in enumerate(args.folder, 1)}
            rid, copy, counts = copy_submission(instance, places, 'intake')
            with operator_request(instance, rid, copy) as path:
                write_json(path, {'kind': 'intake', 'folders': [str(copy / place) for place in places],
                                  'reason': args.reason})
            result.update(request=str(path), parts=counts)
        elif args.command == 'restart-broker':
            from lean_broker import Paths, ensure_broker, stop_broker
            # The conditions are those under which an instance is cleaned, read by one function for both
            # commands (cleanup.unmet_conditions): new dispatch is stopped, and the running CLI turns, the
            # publications and the compiles have finished. A session held behind STOP for its next turn has
            # no running CLI, does not count among the turns, and continues with the replaced broker after
            # resume. A session whose work waits for publication has no CLI either; publication goes on under
            # the stop, and the refusal names the session.
            unmet = cleanup.unmet_conditions(instance)
            if unmet:
                raise ValueError('The Lean broker was not replaced.\n' + '\n'.join(unmet))
            # No session is in a turn or waits for publication, so every session still active is held behind STOP.
            state = read_json(instance / 'runner/state.json')
            result['held_sessions'] = sorted(sid for sid, s in state['sessions'].items()
                                             if s['status'] in ACTIVE_STATUSES)
            paths = Paths(instance)
            try:
                stop_broker(paths)
            except RuntimeError as exc:
                raise RuntimeError(f'{exc}. No replacement broker was started. Check broker activity before '
                                   'running restart-broker again.') from None
            result['broker'] = ensure_broker(paths)
        elif args.command == 'cleanup':
            result.update(cleanup.clean(instance, args.dry_run))
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        if args.command in ('_session', '_archive') and isinstance(exc, KeyError):
            # A session host and the archiver are detached, and host.log and runner/archive.log are all that says
            # why one ended. A missing key inside them is a defect of the program, and its name alone does not say
            # where, so it is raised on and Python writes the call stack there, as for the broker (lean_broker.main).
            raise
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
