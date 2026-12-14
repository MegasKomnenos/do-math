"""Create and operate a do-math research instance."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import time
import traceback
import uuid

from canon import (BUILD_AGAIN, EXTRACT_MODULE, EXTRACTION, Canon, CanonError, apply_lean, apply_rearrangement,
                   apply_written, beneath_sections, build_outcome, candidate_records, carries_anything, check_applied,
                   check_definition_modules, copy_tree, declaration_text,
                   definition_modules, drop_modules, empty_index, ended_early, history_entry, library_modules,
                   load_change, module_file, name_path, parse_record, path_name, publication_conflicts,
                   read_record, record_file, remove_derived, required_pairs,
                   separate, sha256_text, start_build,
                   statement_differences, sync_tree, update_index, wait_build, with_importers, withhold)
from check import (CANDIDATE_CHANGED, IDENTIFIER, PREPARED, check_session, regular_tree, retirement_check, stays_settled,
                   taken_question_ids, tree_hashes, unaccepted, unsettled_after)
import accounting
import cleanup
from cli_adapter import provider_for_model
from launch import open_messages, send_message, worker_command
import message_hook
from coordination import (ACTIVE_STATUSES, board, claims_lock, copy_submission, pipeline_work, question_availability,
                          question_entry, repair_round, submission_folder, work_entry)
from availability import (NO_NONDUPLICATIVE_WORK, availability_view, no_research_outcome, opening_since,
                          reported_availability)
from knowledge import (ROOT_QUESTION, canonical_question, carry_events, frontier_text,
                       goal_ending, instance_metadata, look_from, record_summary, refuting_proofs, render,
                       replay, replay_stamp, root_settlement, root_solved, statement_now)
from retention import capture, model_blocked, refusal, usage
from ending import CONTEXT_LIMIT, HANDED_OVER, authorize, turn_directory
from runtime_support import (EmergencyMemory, InstanceLock, alive, append_lines, archive_raw,
                             archive_subagents, archive_work, available_memory,
                             copy_to_disk, file_stamp, first_commit, git, git_environment, out_of_memory,
                             popen_options, process_identity, read_json, read_json_cached, remove_tree,
                             remove_unfinished_writes, rename_directory, replace_file, runner_alive, session_host,
                             subinstance_slots, terminate_process, write_json, write_json_compact, write_text)
from settings import PRODUCERS, defaults, load_settings, validate
# The functions that use context and lean_broker, here and in canon, import them at that point.
# Both are loaded here as well, so that a process started from this file holds the whole runtime from its
# start. The runner and a session host run for hours, and a module first loaded during that time comes from
# the installed files as they have become: it fails where it names something that the modules loaded at the
# start do not have.
import canon_index
import context
import lean_broker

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
            raise ValueError(f'invalid question id: {qid!r}')
        if qid == ROOT_QUESTION:
            raise ValueError('q0 is the root question, which the runtime creates')
        if qid in seen:
            raise ValueError('duplicate question id: ' + qid)
        if qid in taken:
            raise ValueError('question id already names a question or a question alias: ' + qid)
        for key in ('statement', 'grounds'):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ValueError(f'question {qid} needs a nonempty "{key}"')
        seen.add(qid)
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
        raise ValueError(f'{folder} holds no descriptions/ folder; the lines of modules are written as '
                         'descriptions/modules/<Module path>.md and the descriptions of folders as '
                         'descriptions/folders/<Folder path>.md')
    try:
        described = canon_index.candidate_descriptions(folder)
    except CanonError as exc:
        raise ValueError(str(exc)) from None
    if not (described['modules'] or described['folders']):
        raise ValueError(f'{folder / "descriptions"} holds no description: no file modules/<Module path>.md '
                         'and no file folders/<Folder path>.md')
    return described


def intake_hold(state):
    """Whether an intake holds back new attempts, explorations and formalizers: while an intake that the runner has
    collected has not ended (Runner.advance_intake)."""
    return any(intake['ended_at'] is None for intake in state.get('intakes', ()))


def intake_chain(pipelines, pid):
    """The pipelines of an intake part in breadth-first order: `pid`, the pipeline in which the part was given to a peer,
    and every pipeline that descends from it through what a review wanted repaired.

    A review's repairs go to a peer as a submission of that review, whose `task` is the pipeline the review judged
    (Runner.queue_repairs), and the review of that submission can have a further repair made in its turn where it
    explains the outstanding defect that warrants one (Runner.repair_submission). The part is done once
    each of these pipelines is done: a pipeline does not leave that stage, and the repairs of a review are queued
    before the review's pipeline is marked done (Runner.finish, Runner.publish), so no pipeline is added to them
    then.

    Of the pipeline of a producing task, the chain holds after `pid` the submissions of the task and what descends
    from them, which the peer of the task's whole work waits for (awaited_submissions)."""
    below = {}
    for pipeline in pipelines.values():
        above = (pipeline.get('submission') or {}).get('task')
        if above:
            below.setdefault(above, []).append(pipeline['id'])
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
    for intake in intakes:
        parts = []
        for part in intake['parts']:
            chain = intake_chain(state['pipelines'], part['pipeline']) if part['pipeline'] else []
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


def declaration_in_history(instance, name, sha, revision):
    """(commit, text) of the declaration `name` as the canon held it at the index revision `revision`, where its
    text then had the identity `sha`; None otherwise.

    The receipt of `prepare` names the revision of the index it was made on and the identity of the text of each
    declaration whose proof the candidate replaces (canon_tool.build_candidate). The Lean sources change only with a
    publication that builds, which gives the index its sequence as revision (canon.update_index), so the sources of
    that revision are those of the commit of that publication, or of the first commit for revision 0. As for
    text_in_history, what cannot be read gives None."""
    try:
        commit = None
        if revision == 0:
            commit = first_commit(instance)
        else:
            for path in (Path(instance) / 'knowledge/events').glob('*.json'):
                if read_json(path).get('sequence') == revision:
                    commit = git(instance, 'log', '-1', '--format=%H', '--', f'knowledge/events/{path.name}') or None
                    break
        if commit is None or sha is None:
            return None
        entry = json.loads(git_blob(instance, commit, 'canon/index.json'))['entries'].get(name)
        if not entry or entry['source_sha'] != sha:
            return None
        source = git_blob(instance, commit, 'canon/lean/' + entry['file']).decode('utf-8').replace('\r\n', '\n')
        return commit, declaration_text(source, entry['span'])
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError):
        return None


def job_pool(state, job):
    """The goal of the subinstance in whose slots the sessions of a job run, or None for the slots of the research.

    What a subinstance that does not run has under way, a task that goes on in a further session among it, is
    carried on in the slots of the research: left waiting, it would keep what it holds from every other session."""
    goal = state['pipelines'].get(job['pipeline'], {}).get('subinstance')
    return goal if goal and state['subinstances'][goal]['status'] == 'running' else None


def awaited_submissions(state, job):
    """Return unfinished submissions and their unfinished descendants in breadth-first order.

    A peer handling the whole task waits for all of these pipelines (intake_chain).

    A producing session can submit part of its work while its task goes on (coordination.submit), and that part goes
    to a peer and a review of a pipeline of its own (Runner.take_submission). The peer of the task's whole work builds
    on what that pipeline published and enters what it did not. So the runner launches it only once the submission
    has come to its end, together with what review wanted repaired in it and any reconciliation of it, which name
    the pipeline they come from under `submission.task` in the same way. Until then the peer waits without a slot,
    and the slot goes to the work it waits for. Such a pipeline is added before the pipeline it comes from is done
    (Runner.queue_repairs), so none is missed between the two. Nothing in that chain waits for this peer: a
    submission's own peer waits for no pipeline, since what descends from a pipeline is made only once its review
    has ended.

    Empty for every other job, the peer of a submission among them."""
    if job['role'] != 'peer' or not job['pipeline']:
        return []
    pipelines = state['pipelines']
    return [pid for pid in intake_chain(pipelines, job['pipeline'])[1:] if pipelines[pid]['stage'] != 'done']


def backlog(state, pool=None):
    """The peer and review jobs that wait to be launched in the slots of the research, or of the subinstance `pool`
    (job_pool), in the order of the state. While there is any, no new attempt or exploration is launched in those
    slots (Runner.held, Runner.schedule): new research would add to work that is not yet being processed.

    A job counts whatever it waits for: a free slot, the delay of a failure, a model of its role that a block
    holds back, another comprehensive review, or the outcome of a submission. A deferred parent peer waits
    without reserving a slot. Its prerequisite and any continuations can still be dispatched."""
    return [job['id'] for job in state['jobs'].values()
            if job['status'] == 'pending' and job['role'] in ('peer', 'review') and job_pool(state, job) == pool]


def schedule_view(state):
    """What `status` shows of what holds new research and peers back apart from the slots: for each pool in which new
    attempts and explorations wait because peers or reviews wait to be launched, the pool (`subinstance`, the goal
    of a subinstance, or null for the research) and those jobs (backlog); and each peer that waits for its task's
    submission, with the pipelines it waits for (awaited_submissions)."""
    pools = [None] + [goal for goal, one in state['subinstances'].items() if one['status'] == 'running']
    paused = [{'subinstance': pool, 'waiting': waiting} for pool in pools for waiting in [backlog(state, pool)]
              if waiting]
    deferred = [{'job': job['id'], 'pipeline': job['pipeline'], 'awaits': awaited}
                for job in state['jobs'].values() if job['status'] == 'pending'
                for awaited in [awaited_submissions(state, job)] if awaited]
    return {'research_paused': paused, 'deferred_peers': deferred}


def in_index(index, described):
    """The names of descriptions that are modules and folders of an index, and the names that are neither:
    ({'modules': [...], 'folders': [...]}, [...])."""
    existing = {'modules': set(index['modules']), 'folders': set(canon_index.folders_of(index['modules']))}
    return ({key: sorted(name for name in described[key] if name in existing[key]) for key in existing},
            sorted(name for key in existing for name in described[key] if name not in existing[key]))


def finished_before_reconsideration(session, end_check):
    """Whether a producing session that was cut off had finished before, so that what it left goes to a peer
    as it stands: the last turn that ended was ended by the session itself with the outcome of a normal
    ending, and nothing under its output/ has been written since.

    A session that ends a turn without a decision is asked in a resumed turn to judge its ending again, and
    such a turn is often one in which the session goes on with the research for hours (resume/common.md).
    That a session was cut off in a resumed turn therefore does not say where its work stood. Four things
    together say that it stood where the session had ended it:

    - The host had recorded the request of a further turn, whose `round` is the number of that turn
      (ending.supervise), so the turn before it had ended: the session was cut off in the turn of the
      request, or its host was lost after it recorded the request. A session cut off in its first turn has
      no such request. A request that carries `context` is the one of the host's message that the
      conversation is nearly full, which asks how the session ends and offers a hand-over; once the host has
      sent that message the answer is False, whether or not the message had reached the session.
    - The CLI of the turn before ended with exit code 0. A turn that ended at the output-token cap is
      resumed as well, and a response of the session was discarded in it.
    - output/outcome.json is the outcome of a normal ending, it names a report that is a file under
      output/, and it was written in the turn before. An outcome from an earlier turn says nothing of a
      later turn in which the session went on with the research and which it ended without writing one.
      The outcome of a session that undertook no research is not one (availability.no_research_outcome).
      Nor is an outcome that an earlier session of the task left: a session that continues a task carries
      over the output/ of the session before it (reference/taking-over.md), and the copy carries the time
      at which it was made. So an outcome that says what the outcome in a folder under `continues` says is
      taken for that session's, and not for one that this session wrote.
    - Neither output/ nor any file or folder under it carries a later time than end-request.json, which the
      host writes when it records the request, once the turn before has ended. What a session writes under
      output/ in the resumed turn is work under way, which its report need not hold yet, and such a session
      is cut off like any other. What it wrote only under work/ in that turn, and what it said there, the
      peer reads with the rest of its folder.

    The last of these reads the times that the file system keeps, and not the content of the files. A file
    written over with a copy that keeps the time of its source, as shutil.copy2 makes one, shows no later
    time, and a session that did nothing else under output/ in the resumed turn is then taken to have
    finished.

    On the basis `resume_unavailable`, a conversation that could not be resumed, the answer is False, and
    the task goes on as before. Whatever cannot be read, or is not what the host and a session write there,
    answers False as well, on which the task goes on in a new session (Runner.finish): an error that left
    this function would end the runner."""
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


def initialize(instance, root_file, canon_folder, root_declaration, settings_file=None):
    """Create an instance whose root is fixed in Lean.

    canon_folder holds what the operator wrote with the user: lean/ with the modules that define the
    root's objects and state the root, records/ with a record for every declaration in them, and
    optionally bibliography.bib. The library is compiled here, through the instance's own broker, and
    its structural index extracted; an instance whose root does not compile is not created."""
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
    if not (source / 'lean').is_dir():
        raise ValueError('the canon folder needs lean/ with the modules that state the root')
    tops = sorted({p.relative_to(source / 'lean').parts[0].removesuffix('.lean')
                   for p in (source / 'lean').rglob('*.lean')})
    if not tops:
        raise ValueError('the lean/ of the canon folder holds no .lean file; it needs the modules that state the root')
    if len(tops) != 1:
        raise ValueError('the modules of the canon share one top-level name, the library; found: ' + ', '.join(tops))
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
                         + '; give the installed path, or set "mcp_servers" to {} to run without external tools')
    instance.mkdir(parents=True, exist_ok=False)
    for name in ('knowledge/events', 'knowledge/changes', 'knowledge/reviews', 'knowledge/organizations',
                 'sessions', 'runner', 'control/inputs', 'control/requests', 'canon'):
        (instance / name).mkdir(parents=True)
    canon = Canon(instance)
    # Copied without the read-only flag that a file of the canon folder can carry (shutil.copyfile), as the
    # bibliography is below. Windows refuses to replace or to remove a file with that flag: a publication could
    # not put the root's proof into its module and its record (canon.sync_tree, canon.apply_written), and a
    # command of a session could not remove its copy of the module root to make the next one (canon.copy_tree).
    shutil.copytree(source / 'lean', canon.lean, copy_function=shutil.copyfile)
    if (source / 'records').is_dir():
        shutil.copytree(source / 'records', canon.records, copy_function=shutil.copyfile)
    if (source / 'bibliography.bib').is_file():
        shutil.copyfile(source / 'bibliography.bib', canon.bibliography)
    (instance / 'root.md').write_bytes(root)
    write_json(instance / 'settings.json', config)
    write_text(instance / '.gitignore', '/sessions/\n/runner/\n/control/\n')
    state = {'schema': 2, 'sessions': {}, 'pipelines': {}, 'jobs': {}, 'blocks': {},
             'attempt_launches': 0,
             'attempt_availability_epoch': 0, 'attempt_dispatch_gate': None,
             'explore_requested': False, 'complete': False, 'subinstances': {},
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
            # The exit code stands in the refusal, as in the reason of a publication that failed (advance_build):
            # it alone tells a compile that the system ended from one that Lean rejected (reference/lean.md).
            raise ValueError('the canon does not compile: ' + '; '.join(
                f"{e['module'] or 'build'}: {e['status']}"
                + (f" (exit code {e['exit_code']})" if e.get('exit_code') is not None else '')
                + f" {e.get('reason') or ''} {e['output']}" for e in outcome['errors']))
        index = update_index(empty_index(), outcome['rows'], outcome['pairs'], stage, 0)
        checked = check_applied(empty_index(), index, {'replace': [], 'retire': []}, records, lambda name: False,
                                config['lean']['allowed_axioms'])
    finally:
        # No session exists yet; the runner starts the broker it needs when it runs. The broker is gone
        # before this command returns or refuses, so that a refused instance's folder can be removed at once:
        # a process that is still ending keeps its log file open. A broker writes its receipt some seconds
        # after it was started, and the build above refuses when none is alive at the end of its wait
        # (lean_broker.ensure_broker): the broker it started has no receipt then. So the brokers that this
        # command started are ended as well, by the function with which the finalize pipeline ends its own
        # (lean_broker.end_brokers).
        end_brokers(paths)
    entry = index['entries'].get(root_declaration)
    if entry is None or entry['kind'] != 'theorem' or not entry['prop']:
        checked['errors'].append(f'the root declaration {root_declaration} is not a theorem of the canon')
    elif entry['lean_proof'] != 'sorry' or (records.get(name_path(root_declaration)) or {}).get('sections', {}).get('Proof'):
        # The research is what proves or refutes the root, and the frontier begins at a root without a proof.
        checked['errors'].append(f'the root declaration {root_declaration} already has a proof; the root enters with '
                                 'its Lean proof left as `by sorry` and no "## Proof" in its record')
    if checked['errors']:
        raise ValueError('no instance is created from this canon: ' + '; '.join(checked['errors']))
    remove_tree(instance / 'runner/stage-genesis')
    write_json(canon.index, index)
    write_json(canon.root / 'records.json', record_summary(instance, index))
    write_json(instance / 'instance.json', {'schema': 2, 'root_sha256': hashlib.sha256(root).hexdigest(),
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


class Runner:
    def __init__(self, instance, skill=SKILL):
        self.instance = Path(instance).resolve()
        self.skill = Path(skill).resolve()
        if not (self.instance / '.git').is_dir():
            raise ValueError(f'{self.instance} has no Git repository of its own (no .git folder). init makes the '
                             'repository and the first commit as its last steps, so a folder in which init did not '
                             'run to its end has none: such a folder is not an instance, and init creates the '
                             'instance at a new path')
        metadata = read_json(self.instance / 'instance.json')
        fixed = Canon(self.instance).load_index()['entries'].get(metadata.get('root'), {}).get('statement_hash')
        if (metadata.get('schema') != 2 or fixed != metadata['root_statement_hash']
                or hashlib.sha256((self.instance / 'root.md').read_bytes()).hexdigest() != metadata['root_sha256']):
            raise ValueError('root statement changed; a changed mathematical problem requires a new instance')
        self.settings = load_settings(self.instance)
        self.state_path = self.instance / 'runner/state.json'
        self.state = read_json(self.state_path)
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

    def enqueue(self, role, task, pipeline=None, key=None):
        key = key or uid('j')
        exists = key in self.state['jobs']
        self.state['jobs'].setdefault(key, {'id': key, 'role': role, 'task': task, 'pipeline': pipeline,
                                           'status': 'pending', 'session': None, 'retries': 0, 'not_before': 0})
        if not exists:
            self.save()
        return key

    def producer(self, role, task=None, subinstance=None):
        pid = uid('p')
        self.state['pipelines'][pid] = {'id': pid, 'role': role, 'stage': 'producing', 'producer': None,
                                         'peer': None, 'review': None, 'record': None, 'subinstance': subinstance,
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

        A submission is work that a producing session gave a peer while its task goes on (coordination.submit),
        what a review wants repaired (queue_repairs), or work that the operator gave one (main, `submit`, and each
        part of an intake, advance_intake). The pipeline that a producing task's work reaches a peer by stays with
        the task until the task ends (finish), so a submission has a pipeline of its own, and the task that it comes
        from is not touched.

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
        work, in which role, the pipeline of the task it comes from, and why. `pid` is the ID of the new pipeline
        where the caller has chosen it, so that what it records of the pipeline goes to the disk in the same save."""
        pid = pid or uid('p')
        self.state['pipelines'][pid] = {'id': pid, 'role': 'submission', 'stage': 'peer', 'producer': sid,
                                         'peer': None, 'review': None, 'record': None, 'element': None,
                                         'previous_peers': [], 'submission': submission,
                                         'subinstance': self.state['pipelines'].get(
                                             submission['task'], {}).get('subinstance')}
        self.state['jobs'][pid + ':producer'] = {'id': pid + ':producer', 'role': 'submission', 'task': {},
                                                 'pipeline': pid, 'status': 'done', 'session': None, 'retries': 0,
                                                 'not_before': 0}
        self.state['seen_requests'].append(name)
        self.enqueue('peer', {'source': str(self.session_dir(sid)), 'source_role': 'submission', 'element': None, 'work': None,
                              'question': None, 'submission': dict(submission)}, pid, pid + ':peer')

    def selection(self, role, job=None):
        """The model on which the next session of the role, or of `job`, is launched: the first of the role's
        list that no block holds back (model_blocked), or None, on which the job waits.

        A safeguard of the AI system that stopped a session of the job (retention.refusal, the reason
        `model_refusal`) stopped that session over what it was working on. The stop says nothing about the
        model or its provider, so it sets no block and holds back no other job (finish). The same task can
        be stopped again on the same model, so the models on which a safeguard stopped a session of the job
        are passed over for its next session while another model of the list can be launched: the first
        available model among the rest of the list is taken. Where none of the rest can be launched,
        because each of them is blocked or because a safeguard has stopped a session of the job on every
        model of the list, an available model among those passed over is taken, and the job waits
        only while every model of the list is blocked: a job that waited for the rest of the list alone
        could keep its task, and the question it holds, waiting until a provider's reset. The price is that the
        task can be stopped on that model again. Among the models passed over, the one taken is the one on
        which the job was last stopped longest ago, so the job is not launched again on the model that has
        just stopped it while another model of the list can be launched. The sessions of a job are launched
        one after another, so the order of their `started_at` is the order of the stops. A job keeps its key
        through the sessions that hand its task on and through its retries (hand_over, retry), so its
        sessions are the ones whose `job` names it."""
        now = time.time()
        listed = self.settings['roles'].get(role, self.settings['models'])
        last = {}
        for s in (self.state['sessions'].values() if job else ()):
            if s.get('job') == job['id'] and (s.get('refusal') or {}).get('reason') == 'model_refusal':
                last[s['model']] = max(last.get(s['model'], 0), s['started_at'])
        # The models the job does not pass over come first, in the order of the list: sorted keeps the order of
        # items whose keys are equal. The models it passes over follow, the one on which it was last stopped
        # longest ago first.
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
        goal = self.state['pipelines'].get(job['pipeline'], {}).get('subinstance')
        seen = None
        if goal and job['role'] != 'review':  # a review judges a candidate, and does not choose work
            # In the task for the commands of the session (canon_tool.main, coordination.updates).
            statement = job['task']['goal'] = statement_now(self.model, goal)
            record = read_record(Canon(self.instance), statement)
            question = self.goal_question(goal)
            seen = {'name': statement, 'statement': self.model['elements'][statement]['statement'],
                    'words': (record or {}).get('sections', {}).get('Statement'),
                    'reason': self.model['subinstances'][goal].get('reason'),
                    'question': question, 'grounds': self.model['questions'][question]['grounds'],
                    'frontier': frontier_text(self.seen_from(goal), board(self.instance, self.state, self.model),
                                              self.state)}
        return assemble(self.skill, self.instance, self.session_dir(sid), job['role'],
                        job['task'], job['pipeline'], self.model['sequence'], self.settings, seen)

    def dispatch(self, key):
        job = self.state['jobs'][key]
        # A job whose last session handed its task over continues work that is under way (hand_over): its
        # description of its work or its question is on the board already. What holds back, assigns or counts a
        # new attempt or exploration passes it by; the hold of an intake does not, and dispatch_pending asks it first (held).
        continuing = bool(job['task'].get('continues'))
        pool = self.pool(job)
        if job['role'] == 'attempt' and not continuing and pool is None and not self.attempt_dispatch_ready():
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
                    # What was recorded for this job, or for any other exploration still waiting to
                    # launch, is not occupancy: an earlier assignment, or the declaration of a failed
                    # earlier session that its pipeline still names as producer until a relaunch
                    # replaces it. Decide afresh without them (question_view).
                    job['task'].pop('question', None)
                    free = self.question_view(launching=True)['free']
                    # The research as this explorer is launched into it, kept with the job until the explorer
                    # ends: should it take none of these questions, they are the ones it can have left
                    # (finish_no_research).
                    if pool is None:
                        job['questions_met'] = {'sequence': self.model['sequence'], 'free': free}
                    # The explorer of a subinstance is given the question about its goal in the same way.
                    given = ROOT_QUESTION if pool is None else self.goal_question(pool)
                    if given in free:
                        job['task']['question'] = given
                        now = time.time()
                        write_json(session / 'declaration.json',
                                   {'question': {'id': given, 'at': now, 'by': 'runner'}, 'at': now})
                    elif pool is not None:
                        # A session took the question after the runner found it free (goal_question_free). An
                        # explorer of a subinstance explores no other, so the job waits until it is free again.
                        remove_tree(session)
                        return False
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
             'started_at': time.time(), 'host': None, 'cli': None, 'record': None, 'pool': pool}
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
        if pool is not None and not continuing:
            one = self.state['subinstances'][pool]
            if job['role'] == 'attempt':
                one['attempts'] += 1
                if one['attempts'] % self.settings['explore_every'] == 0:
                    one['explore_requested'] = True
            elif job['role'] == 'explore':
                one['explore_requested'] = False
        elif job['role'] == 'attempt' and not continuing:
            # Every explore_every-th attempt launch requests an exploration.
            self.state['attempt_launches'] += 1
            if self.state['attempt_launches'] % self.settings['explore_every'] == 0:
                self.state['explore_requested'] = True
            gate = self.state['attempt_dispatch_gate']
            if gate and gate['mode'] == 'reassess':
                gate['probe_session'] = sid
        elif job['role'] == 'explore' and not continuing:
            self.state['explore_requested'] = False
        self.save()
        try:
            command = worker_command(self.settings['cli'][provider], selected['model'], selected['effort'], session,
                                     self.settings['mcp_servers'])
            launch = {'runner': self.identity, 'command': {'argv': command.argv, 'cwd': str(command.cwd)}}
            # Every role is supervised by its host across turns. A producing role and a peer are asked to
            # reconsider ending; a review and an organizer are resumed while their output does not pass the
            # transport check (ending.py). The role in the policy tells the host which of the two applies.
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
            (session / 'GO').write_bytes(b'go\n')
        except (OSError, ValueError) as exc:
            if out_of_memory(exc):
                raise  # the runner gives the pass up (run); collect ends a session that has no GO
            s['launch_error'] = str(exc)
            (session / 'CANCEL').touch()
            self.save()
        return True

    def backoff(self, attempts):
        """The wait after the given number of consecutive failures: retry_seconds, doubling each time up to
        retry_max_seconds. A job's retry and a refusal without a known reset both wait this long."""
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
        if job['role'] not in PRODUCERS:
            # The replacement continues this job's own stage, so its assignment says why the earlier session
            # did not finish and where what that session left is. A review job assesses one candidate, so the
            # review of an earlier candidate that a new peer replaced is not partial work of this job. A producing
            # job is retried here when its session left nothing (finish), and its next session is told of no
            # earlier one; a producing session that was cut off after it left work has its folder in `continues`
            # (hand_over), which the pack of the next session explains (context.assemble).
            # With `cut_off`, the earlier session was stopped before it came to its end: by a refusal, a stop by
            # a safeguard among them, by a turn that failed, by a CLI or a host that could not be started, by
            # the loss of its host or by a cancellation (finish). `reason` then holds the runner's words for the
            # stop: the word under which the runner keeps a refusal (retention.refusal), the error of the launch
            # that failed, or a sentence about how the session ended. No guide of a session says what these
            # mean. The assignment then says that the session was cut off, and not by what, as the pack of a
            # session that continues a producing task does. The job and the session keep `reason`, where
            # `status` shows it to the operator.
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
        """The task of a session that handed it over, or whose conversation reached the limit of its context
        window, goes on in a new session of the same role.

        Nothing failed: the job waits for no delay and blocks no model, and its count of retries starts again
        at zero. The session worked until its conversation was nearly full, so a failure of a later session
        of the task is not one more failure in a row and waits as a first failure does (backoff). The job
        keeps its pipeline, so the description of the task's work stays on the board and its question stays held
        (coordination.board). Its
        next session is given the folders of the sessions before it on this task, oldest first, as
        `continues` in its assignment, and its pack says what they are (dispatch, context.assemble). The job
        is offered a free slot before every other waiting job (dispatch_pending).

        The task of a producing session that was cut off after it left work, without a decision of its own and
        without the operator's cancellation, goes on in the same way (finish), unless the session had finished
        before it was cut off, on which its work goes to a peer (finished_before_reconsideration). `reason`
        says what cut it off,
        and that is a failure: the job is retried as after any other (retry), its count of retries rises, and
        `availability` is that of retry, which finish gives where a refusal that sets a block cut
        the session off. After such a refusal the job is free again within a second, and the block that the
        refusal set on its provider or its model decides when and on which model the next session is launched
        (selection). After any other cut-off, a stop by a safeguard among them, which sets no block (finish),
        the job waits the delay of a failure, which doubles while its sessions go on being cut off, so such
        a task does not launch one session after another without a wait. Only the folder in
        `continues` differs from a retry, and it is added before the state is saved."""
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
                      'The session host left no end-check.json, which it writes before the first turn: it ended '
                      'before that turn or was never started.')
        if ending.exists():
            s['end_check'] = read_json(ending)
            if s['end_check']['authorization'] is None:
                # Host loss is an interruption, never the worker deciding to end.
                authorize(session, s['end_check'], 'runner', 'interrupted',
                          'The session host ended without recording how the session ended.')
        if not s.get('retained'):
            # File errors leave this stage incomplete for restart recovery.
            retention = capture(session, s['provider'])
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
        if (s.get('end_check', {}).get('authorization') or {}).get('basis') in (HANDED_OVER, CONTEXT_LIMIT):
            # The session's conversation was nearly full, or full, and its task is not done (ending.py). The
            # task goes on in a new session of the role, and nothing goes to a peer or to review yet.
            self.hand_over(job, s)
            return
        if s['role'] in PRODUCERS:
            if (s.get('exit_code') == 0 and not s.get('refusal') and not s.get('launch_error')
                    and s.get('end_check', {}).get('authorization', {}).get('basis') != 'interrupted'):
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
        # A cancellation recorded by the host, even after a clean CLI exit between turns,
        # leaves this stage unfinished; a replacement receives the partial material.
        authorization = s.get('end_check', {}).get('authorization') or {}
        interrupted = authorization.get('basis') == 'interrupted'
        # Any other end authorization by the host ends the session normally, even when its last turn stopped
        # at the output-token cap with a nonzero exit: a peer's own decision, the host's check of a review's
        # or an organizer's output, and for all three the resumption limit or an unavailable resumption.
        # The output then goes to the transport check. A peer's own decision ends its session in this way also
        # where the provider or the model refused the request after it (ending.supervise): the refusal has
        # set its block above, or none where a safeguard stopped the turn, and it does not turn the peer into
        # one that was stopped.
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
        # that turn ended.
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
            s['status'] = 'ended'
            job['status'] = 'done'
            pipeline = self.state['pipelines'][job['pipeline']]
            pipeline['stage'] = 'review'
            # enqueue saves the state, these marks with it: the key is new with the peer's session.
            # `repair_round` tells the review which repair the candidate is, 0 for work that is no repair
            # (coordination.repair_round): it decides whether what the review wants repaired goes to a peer without
            # an explanation (repair_submission).
            self.enqueue('review', {'kind': 'candidate', 'candidate': str(candidate),
                                    'candidate_hashes': hashes,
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

        A frozen candidate that is found changed is a third case (recover_candidate): its review is given to
        nobody either, whether the candidate is restored for another review or made again by a new peer. The
        files of the candidate are then not the ones that were frozen, so with `candidate` false the reports
        of the assessment alone are kept. No origin is given for that case, and the origin is then the one that
        fits the review's verdict: `publication_failed` where the assessment says to publish, and `excluded`
        where it does not.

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
            self.state['last_error'] = {'at': time.time(), 'error': 'the reports about the index of the candidate '
                                        f'that the review {sid} judged were not kept: {exc}'}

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
        """The submission under which what the review `sid` of the job `job` wants repaired, the folder
        output/repairs/ of its session, goes to a peer, or None where nothing goes.

        A review that leaves no such folder wants nothing repaired. The work of each original review has one
        ordinary repair: the review of work that is no repair, and a comprehensive review, which judges the canon,
        give the folder to a peer whenever they leave it. The review of a repair (coordination.repair_round) gives
        it only where its assessment explains, in `repair_exception`, the outstanding defect that warrants another
        peer, and the explanation goes to that peer with the submission. The check of the review's output refuses
        the folder of such a review without the explanation (check.repairs_check), so the folder that stands here
        without it is passed by, and the review's feedback and published output keep what it lists.

        The submission names the review, its role `review` and the pipeline it judged, whose candidate the repair
        corrects; that pipeline is None for a comprehensive review. Where the folder goes to one peer together with
        other work of the same candidate, that peer's pipeline takes this submission as well, so that its review
        knows the work for a repair."""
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
                if any(pipelines[pid]['stage'] != 'done' for pid in intake_chain(pipelines, part['pipeline'])):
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

        - `intake`: an intake has not ended (intake_hold). It holds a job of an attempt, exploration or formalizer,
          in the research and in a subinstance alike. Each such job would launch a new session, so a job whose task
          an earlier session handed over or left after it was cut off (hand_over, retry) waits as well, and its task
          keeps its work description or question until the job launches.
        - `drain`: the run drains (draining). It holds a job of an attempt, exploration or formalizer whose task no
          session has taken on yet, in the research and in a subinstance alike: such a job would begin new research.
          A task that a session handed over or left after it was cut off (`continues`) is research under way, and
          goes on to its end as it would without the drain.
        - `backlog`: a peer or a review waits to be launched in the job's pool (backlog). It holds a job of a new
          attempt or exploration, and not one whose task goes on, for the reason above.
        - `submission`: the job is the peer of a producing task's work, and a submission of that task has not come to
          its end (awaited_submissions)."""
        fresh = not job['task'].get('continues')
        if job['role'] in PRODUCERS:
            if intake_hold(self.state):
                return 'intake'
            if fresh and self.draining():
                return 'drain'
            if fresh and job['role'] in ('attempt', 'explore') and backlog(self.state, self.pool(job)):
                return 'backlog'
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

        Either way no session is given the review that judged the candidate, so what its assessment reports of
        the index is kept for the organizers first (keep_reports). A review that the runner collects with a
        changed candidate may have ended without an assessment (finish); there is then nothing to keep."""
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
            operator_descriptions(item['folder'])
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
        """A proof that review declined to put in place of the canon's stays among the approaches tried.

        The peer's own approach entry for the statement serves when the candidate carries one, and review's
        commentary on that entry says what it judges of the declined proof (canon.apply_written). Where the
        candidate carries none, the entry is made here from the candidate's description, the declined written
        proof and review's reason, each taken as it stands apart from the lines that would open a section
        of the entry (canon.beneath_sections). Review's reason is what stops the approach, and it stands there.
        The entry has no Review section: review wrote no commentary on it, and its assessment of the change as
        a whole stays with the change (canon.apply_written). Like every approach entry, it names the sessions
        whose originals hold the work, the producer and the peer."""
        canon = Canon(self.instance)
        event = publication['event']
        elements = self.model['elements']
        job = self.state['jobs'][publication['job']]
        pipeline = self.state['pipelines'][job['pipeline']]
        sessions = ', '.join(sid for sid in (pipeline['producer'], pipeline['peer']) if sid)
        change = None
        for verdict in assessment['elements']:
            if verdict.get('replaces') is not False:
                continue
            name = verdict['element']
            folder = name_path(elements[name]['statement_of'] if name in elements else name)
            carried = candidate / 'approaches' / folder
            target = canon.approaches / folder / ('declined-' + event['id'] + '.md')
            if (carried.is_dir() and any(carried.glob('*.md'))) or target.exists():
                continue
            change = change or load_change(candidate)
            record = candidate / 'records' / (name_path(name) + '.md')
            proof = parse_record(record.read_text(encoding='utf-8-sig'))['sections'].get('Proof') if record.is_file() else ''
            offered = f'\n\nThe proof as it was offered:\n\n{proof}' if proof else ''
            idea = beneath_sections(f"{change['title'].strip()}. {change['description'].strip()}{offered}")
            target.parent.mkdir(parents=True, exist_ok=True)
            write_text(target, f"---\ntitle: Proof offered by change {event['id']} and not put in place\n"
                               f"sessions: {sessions}\n---\n\n"
                               f"## Idea\n\n{idea}\n\n"
                               '## Established\n\nNothing of it took the place of the proof the canon has.\n\n'
                               "## Where it stops\n\nReview did not put this proof in place of the canon's: "
                               f"{beneath_sections(verdict['reason'].strip())}\n")

    def join_question_texts(self, publication):
        """When an organizer merges questions, the surviving question keeps one understanding text.

        The absorbed question's text becomes the surviving one's when that has none. Otherwise it
        goes to the surviving question's history, where the question's view shows it on request."""
        canon = Canon(self.instance)
        data = read_json(self.session_dir(publication['session']) / 'output/organization.json')
        for merge in data.get('merge_questions', []):
            source = canon.questions / (canonical_question(self.model, merge['from']) + '.md')
            into = canonical_question(self.model, merge['into'])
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
        change = load_change(candidate)
        declined = set()
        if publication['event']['kind'] == 'change':
            assessment = read_json(self.session_dir(publication['session']) / 'output/assessment.json')
            replaced = {item['declaration'] for item in change['replace']}
            declined = {v['element'] for v in assessment['elements']
                        if v.get('replaces') is False and v['element'] in replaced}
        change['replace'] = [item for item in change['replace'] if item['declaration'] not in declined]
        change = withhold(change, publication.get('withheld') or {})
        skipped = {name_path(name) for name in declined}
        records = {path: record for path, record in candidate_records(candidate, change).items() if path not in skipped}
        return change, records

    def publication_failed(self, publication, reason):
        """A candidate that cannot be applied or does not build on the canon as it now is, or that the check of what
        it changed refuses.

        A candidate whose parts conflict with publications made since it was prepared is not one of these: what
        conflicts is held back and reconciled, and the rest is published (separate_candidate, reconcile). What
        comes here is a compile that Lean rejected, or a change that a machine finds wrong on the canon as it now
        is. A build that failed would break the canon for every session, and the peer could not know what was
        published after its session ended. A replacement peer therefore receives the original work, the earlier
        peer's work, the reason and the folder of the review that accepted the candidate, and its candidate
        receives a new review. An organizer's change is made again by a replacement organizer. What the candidate
        and its review reported of the index is kept for the organizers (keep_reports): the review is cancelled."""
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

    def advance_build(self, publication):
        """Apply a candidate to a copy of the canon, build it through the broker and check what it changed.

        Returns True when the publication is ready to be committed and False while it waits for the
        build or after it failed. Each stage is saved, so a restarted runner continues the same build. A
        build in which a compile did not run to its end is made again from the candidate, BUILD_AGAIN times
        at the most, before its failure is charged to the candidate (canon.ended_early)."""
        event = publication['event']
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
        if publication['stage'] == 'build' and self.build_seen == publication['build']:
            # Asked on every pass while the build runs. The broker writes a build's result file when the build
            # ends and at no other time. Until that file is there, nothing has changed since this runner read
            # the build's record below, and the broker's state and the index, each read whole, stay unread.
            from lean_broker import Paths, result_file
            if not result_file(Paths(self.instance), publication['build']).exists():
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
        if publication['stage'] == 'apply':
            job = self.state['jobs'][publication['job']]
            if not organizer:
                # What Python left beside a script of the candidate is no change to the candidate (canon.DERIVED).
                # The check of the review's output removed what the review's own runs had left
                # (check.check_session). The candidate has waited for its turn since then, and a session that
                # checks unpublished work can have run one of its scripts where it stands. So it is removed here
                # as well, apart from the files of that kind that the candidate was frozen with, and every file
                # that is then there is compared. What cannot be removed is left to that comparison.
                try:
                    remove_derived(candidate, job['task']['candidate_hashes'])
                except OSError:
                    pass
            if not organizer and tree_hashes(candidate) != job['task']['candidate_hashes']:
                self.state['publication'] = None
                session = self.state['sessions'][publication['session']]
                # The review no longer waits for a publication. If the recovery below fails, the runner ends
                # and saves this state (run); a session left as publishing would then belong to no publication
                # and never be collected. As running it is collected again by the next runner, whose transport
                # check finds the changed candidate as it does when a review ends (finish).
                session.update(status='running', record=None)
                self.recover_candidate(job, session, CANDIDATE_CHANGED)
                # A publication that comes back to this step has a stage from its earlier pass: after a build that
                # ended early (below), after a change of the extraction (above), or in a runner that started after
                # the stage was made and before its build was saved. Nothing names that stage once the publication
                # is given up, so it is removed here, after recover_candidate has saved the state without the
                # publication, as publication_failed removes it.
                if stage.exists():
                    remove_tree(stage)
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
            # Copied without the read-only flag that a file of the canon can carry, so that the copy can be sent
            # to the disk below.
            shutil.copytree(canon.lean, stage / 'lean', copy_function=shutil.copyfile)
            try:
                change, records = self.effective_change(publication)
                if organizer:
                    # An organizer's change is made again whole on the current canon (publication_failed).
                    conflicts = publication_conflicts(canon, change, records, receipt, index,
                                                      lambda qid: canonical_question(self.model, qid))
                    if conflicts:
                        raise CanonError(conflicts[0]['reason'] + '; the change has to be made again on the '
                                         'current canon')
                changed = apply_lean(stage / 'lean', candidate, change, index, receipt.get('bases'),
                                     self.model['library'])
                removed = []
                if organizer:
                    # What the organizer's output was checked for (check.organization_check), asked again of the
                    # research as it now is. While the output waited for its turn here, a publication can have
                    # given the statement's own declaration a proof that stands higher than the alternative's,
                    # have withdrawn the confirmation of the alternative's, or have left the statement settled
                    # through its own proof alone; the retirement would then put the lower proof in the place
                    # of the higher one, or a proof that is not settled in the place of the one that settles
                    # the statement.
                    for item in change['retire']:
                        retirement_check(self.model, item)
                    written, removed = apply_rearrangement(
                        stage / 'lean', candidate, read_json(candidate / 'organization.json').get('delete', []))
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
            extracted = with_importers(stage / 'lean', self.model['library'], changed)
            publication.update(changed=changed, extracted=extracted, removed=removed, extraction=EXTRACTION)
            if changed or removed:
                try:
                    build = start_build(self.instance, stage / 'lean', self.model['library'], 'runner',
                                        self.settings['lean']['calibration_expect_mb'], extracted,
                                        required_pairs(records), index=index)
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
            change, records = self.effective_change(publication)
            new = read_json(stage / 'index.json') if (stage / 'index.json').exists() else {**index, 'revision': event['sequence']}
            # An organizer's change is compared with the text of the canon as it is now, which this publication
            # replaces: a module that the organizer copied before a later publication changed it would otherwise
            # put the older text back (canon.organizer_text_errors).
            checked = check_applied(index, new, change, records,
                                    lambda name: read_record(canon, name),
                                    self.settings['lean']['allowed_axioms'], organizer=organizer,
                                    sources=(canon.lean, stage / 'lean') if (stage / 'index.json').exists() else None)
            if checked['errors']:
                # A name that a module of the candidate declares and that another publication brought into another
                # module after the candidate was prepared (canon.check_applied) is a conflict with that publication,
                # and the modules of a candidate are not published apart from one another.
                if not organizer and any(new['entries'][name]['module'] != entry['module']
                                         for name, entry in index['entries'].items() if name in new['entries']):
                    earlier = publication.get('withheld') or {}
                    return self.reconcile(publication, {
                        'replace': [], 'texts': [], 'resolutions': [], 'whole': True,
                        'pipeline': earlier.get('pipeline') or uid('p'),
                        'conflicts': [*earlier.get('conflicts', []), *({'reason': error} for error in checked['errors'])]})
                return self.publication_failed(publication, '; '.join(checked['errors']))
            # Nothing further is asked about the proofs the change brings. The library compiled, so Lean's
            # kernel accepted every declaration, and the index holds Lean's account of each proof's axioms.
            applied = {key: checked[key] for key in ('added', 'replaced', 'records', 'retired')}
            withheld = publication.get('withheld')
            if withheld:
                # Read by a replay with the rest of the change (knowledge.change_event): what the change leaves out,
                # and the pipeline that reconciles it (queue_reconciliation).
                applied['withheld'] = {key: withheld[key] for key in ('pipeline', 'replace', 'texts', 'resolutions',
                                                                      'conflicts')}
            publication.update(applied=applied, stage='commit')
            self.save()
        return True

    def separate_candidate(self, publication, receipt, index):
        """What of a reviewed candidate is held back from its publication, as `withheld` of the publication, which is
        saved with it; returned as well.

        While a candidate waits for its review and for its turn, other publications change the canon. Where one of
        them replaced a text or a proof that the candidate replaces as well, the candidate's version was written
        against the earlier one (canon.publication_conflicts). Such a part is held back, with what cannot be
        published apart from it (canon.separate), and the rest of the candidate is published with the verdicts of
        its review: what review judged and what did not conflict needs no second review. What is held back goes to
        a peer with the versions that conflict, the original candidate and the review (queue_reconciliation).

        The proofs that remain are asked once more what the peer's check and the review's check asked
        (check_replacements). A statement can have come to be settled through a replaced proof alone while the
        candidate waited, and a statement that a new proof names can have stopped being settled. The replacements
        were checked together, so where the proofs that remain do not pass, every replacement is held back.

        `whole` says that nothing can be published: what remains carries nothing, or a module of the candidate
        has a name that another publication gave a module of its own, which leaves its declarations and all that
        rests on them without their place. The publication then gives the whole candidate to reconciliation
        (reconcile).

        `pipeline` is the ID of the pipeline that is to reconcile what is held back. It is chosen here and kept
        through a publication that comes back to this step, so that the change, once published, names that
        pipeline (applied.json, `withheld`). A candidate that conflicts nowhere has no `withheld`."""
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
        taken = [{'module': relative, 'reason': f'the module {relative} already exists in the canon: another '
                  'publication added a module of that name after this candidate was prepared'}
                 for relative in change['modules'] if (canon.lean / relative).exists()]
        conflicts += taken
        withheld.update(conflicts=conflicts, pipeline=earlier.get('pipeline') or uid('p'),
                        whole=bool(taken) or not carries_anything(withhold(change, withheld)))
        if conflicts:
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
        rows = read_json(self.session_dir(publication['session']) / 'output/assessment.json')['elements']
        for name in replaced:
            stays_settled(self.model, receipt, name, replaced)
            withheld = unaccepted(self.model, receipt, rows, name, replaced)
            if withheld:
                raise ValueError(
                    f"{name} has come to hold the proof through which a settled statement is settled since this "
                    f"candidate was reviewed, and its review did not both confirm and accept {', '.join(withheld)}; a "
                    'new proof takes the place of that proof only under those verdicts, so that the statement stays '
                    'settled')
        # The new proofs taken together, under the verdicts of the review (check.unsettled_after). A publication
        # made meanwhile can have given a statement that the new proofs name a proof which rests on a statement
        # whose proof this candidate replaces.
        lost = unsettled_after(self.model, receipt, records, replaced, rows)
        if lost:
            raise ValueError(
                f"{', '.join(lost)} would no longer be settled with the new proofs of this candidate in place, on the "
                'research as it now is and under the verdicts of its review: no proof of the statement would be '
                'accepted and rest on settled statements alone, as where the new proofs rest on the statements of one '
                'another. A proof of a settled statement is replaced only so that the statement stays settled')

    def reconcile(self, publication, withheld):
        """Give a reviewed candidate of which nothing can be published to reconciliation (separate_candidate).

        Review recommended publication, but no part can be published separately on the current canon.
        So the review is not cancelled, and no peer of the same pipeline makes the candidate again from the
        producer's work alone, as after a candidate that does not build (publication_failed). A peer of a pipeline
        of its own is given the candidate, the review and the versions that conflict (queue_reconciliation). The
        review's pipeline ends with nothing published, its session as `integrated` with `withheld`, as a review
        that excluded its candidate ends (finish). What the candidate and the review reported of the index is kept
        for the organizers (keep_reports).

        The reconciliation and every mark of this step reach the disk before the publication leaves the state: a
        runner that ends in between finds the same conflicts on the same canon, comes back here, and gives the
        candidate to reconciliation once (queue_reconciliation). Returns False, as a publication that does not go
        on does (advance_build)."""
        job = self.state['jobs'][publication['job']]
        sid = publication['session']
        self.keep_reports('publication_failed', sid, job)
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
        """Give what a publication held back (separate_candidate) to one peer, as a submission of the review `sid`
        (take_submission). `cid` is the change in which the rest was published, or None where nothing was.

        Reconciliation alone does not count as a repair. The canon changed before publication. So where
        the review wants nothing repaired, the submission's role is `reconciliation`, and `repair` says whether the
        pipeline whose work is reconciled was itself a repair (its submission came from a review, or was a
        reconciliation of one), which the reconciled work stays. Where the review left repairs (queue_repairs), the
        one peer is given both: the submission is the review's repairs, of the role `review`, with the material of
        the reconciliation beside them, and it takes the place of the submission that queue_repairs would make.
        `task` is in both cases the pipeline whose work is reconciled, so that what descends from a pipeline is
        found through it (intake_chain).

        The material is written into the submission's output/ (write_reconciliation): under `reconciliation`, which
        the submission names as `reconciliation`, unless the review's repairs hold a folder of that name. The report
        of a pure reconciliation is its report.md; the review's report of repairs is given a paragraph that points
        to the reconciliation.

        Called before the state records the end of the review, as queue_repairs is, and under the same name where
        the two are combined: `seen_requests` then says whether the submission was made, and a runner that comes
        here again makes none a second time. The pipeline takes the ID that `withheld` names."""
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
                          'reason': f'The canon changed after pipeline {parent["id"]} prepared its candidate. '
                                    f'The runner {outcome}. Reconcile the deferred work with the latest canon. '
                                    f'See {folder}/conflicts.json under the source output/ folder.'}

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
                    f'Read `{folder}/report.md` in this output folder for the deferred work and its sources.\n'))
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

        For each written text held back, `proposed/` holds the candidate's version at its path in the candidate,
        `base/` the text of the canon that the candidate was written against, and `current/` the text the canon
        holds now, both at its path in the canon. For each proof held back, `proposed/` holds the candidate's
        declaration at its path in the candidate, and `base/lean/` and `current/lean/` the declaration as the canon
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
            path.write_bytes(data)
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
                row['base_state'] = 'found' if found else 'not found'
                if found:
                    row.update(base_commit=found[0], base=kept('base', place, found[1]))
            if (canon.root / place).is_file():
                row['current'] = kept('current', place, (canon.root / place).read_bytes())
            texts.append(row)
        proofs = []
        for item in change['replace']:
            name = item['declaration']
            if name not in withheld['replace']:
                continue
            row = {'declaration': name, 'proposed': kept('proposed', item['file'], (candidate / item['file']).read_bytes()),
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
                    return f'no declaration retrieved from the canon under `{row["declaration"]}`'
                return f'no file at `canon/{row["canon"]}`'
            if row['base_state'] == 'empty':
                return 'no earlier text at this path'
            if 'declaration' in row:
                return (f'unavailable. Look up `{row["declaration"]}` in earlier versions of `canon/index.json` '
                        'in the instance Git history. Its entry names the module file under `canon/lean/`.')
            return 'unavailable from the instance history. Check the path and any earlier names in Git'

        lines = [f'# Reconcile the candidate from pipeline `{pipeline["id"]}`', '']
        if cid:
            lines += [f'The runner published part of the candidate as change `{cid}`. Reconcile the deferred '
                      'items below with the latest canon. Use the published elements by name. You can check what '
                      f'entered the canon in `knowledge/changes/{cid}/applied.json` in the instance.', '']
        else:
            lines += ['The runner published none of this candidate. Prepare a new version of the entire candidate on the '
                      'latest canon, including material outside the individual conflicts listed below.', '']
        lines += [f'Reviewer `{review}` recommended publication. Read the verdict and reasons for each element '
                  'in the original assessment before relying on a proof. The new candidate will receive a full '
                  'independent review.', '',
                  '## Why publication could not proceed as proposed', '']
        lines += ['- ' + conflict['reason'].rstrip('.') + '.' for conflict in withheld['conflicts']]
        lines += ['', '## Sources', '',
                  f'- Frozen candidate, including `change.json` and `prepared.json` — `{candidate}`',
                  f'- Original assessment — `{review_folder / "output/assessment.json"}`. Its `feedback` field '
                  'names the feedback file in the same output folder.',
                  f'- Original peer — `{job["task"]["peer"]}`',
                  f'- Source work — `{job["task"]["source"]}`',
                  f'- Conflict details — `{folder}/conflicts.json`', '',
                  f'Resolve paths beginning with `{folder}/` from the `output/` folder under `task.source`. '
                  'The runner saved the versions it could retrieve when it prepared this report. Check the canon '
                  'again for later changes. Use the canon log and the history of the affected elements to trace '
                  'the intervening publications.', '']
        if texts or proofs or resolutions:
            lines += ['## Deferred items', '',
                      'An item can appear here because it belongs with another item that conflicted.', '']
        for row in texts:
            lines += [f'### Text for `{row["canon"]}`', '',
                      f'- Proposed in `{row["candidate"]}` — `{row["proposed"]}`',
                      f'- When the peer prepared the candidate — {version(row, "base")}',
                      f'- When the runner prepared this report — {version(row, "current")}', '']
        for row in proofs:
            lines += [f'### Replacement proof of `{row["declaration"]}`', '',
                      f'- Proposed declaration — `{row["proposed"]}`',
                      f'- When the peer prepared the candidate — {version(row, "base")}',
                      f'- When the runner prepared this report — {version(row, "current")}']
            if row['imports']:
                lines.append('- Proposed imports — ' + ', '.join(f'`{name}`' for name in row['imports']))
            lines.append('')
        for item in resolutions:
            lines += [f'Keep proposed resolution `{item["id"]}` with the account of question `{item["question"]}`.', '']
        lines += ['## Prepare the new candidate', '',
                  'Compare the proposal, its original basis where available, and the later versions. Preserve what '
                  'each contribution established and correct any defects you confirm in the deferred work. Omit '
                  'work the canon already covers, but check whether a different proof adds anything of value. '
                  'Explain in the change description what was deferred, what you kept from each version and what '
                  'the canon already covers.', '']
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

        A publication that changed no module and removed none puts no module in place. Its stage holds a copy
        of the canon's module root and nothing else. The copy of a publication that changes or removes a module
        is sent to the disk before its build is saved (advance_build); this one is not, while the stages the
        publication reaches are saved through to the disk in the same pass. A runner that starts after a loss
        of power can therefore find the files of the copy without their content, and installing from them
        would put those files over the canon's modules."""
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
        if kind in ('change', 'organization') and publication['stage'] != 'commit' and not self.advance_build(publication):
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
                                        lambda qid: canonical_question(self.model, qid), after,
                                        [path_name(text[len('records/'):-len('.md')])
                                         for text in withheld.get('texts', ()) if text.startswith('records/')])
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
                # this publication wrote, the only ones that can differ from it (knowledge.record_summary). The
                # index and the summary then take their places one directly after the other. Were the summary
                # gathered with the new index in place, a reader would have, for as long as the gathering takes,
                # the elements of the change without what their records declare, and a written proof that review
                # accepted would stand as no proof.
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
                self.install_canon(publication, index)
                write_json(canon.root / 'records.json', summary)
            elif described:
                # No Lean source and no element changes, so nothing is built and the index stays. The texts are
                # read from the copy the command made, each is written with its history, and the summary is
                # gathered from the files. A repeat finds each text in place and gathers the same summary.
                index = canon.load_index()
                carried = canon_index.apply_descriptions(canon, operator_descriptions(described['folder']), None,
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
            for tree in ('knowledge', 'canon'):
                remove_unfinished_writes(self.instance / tree)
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
        for sid, session in self.active():
            directory = self.session_dir(sid) / 'inbox'
            directory.mkdir(exist_ok=True)
            write_json(directory / (event['id'] + '.json'), {'event': event['id'], 'kind': event['kind'],
                                                            'revision': event['sequence'],
                                                            'text': 'The canon changed. Read the frontier and the elements concerned before relying on the change.'})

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
            data = read_json_cached(session / 'process.json')
            if data is not None and s.get('cli') != data['process']:
                s['cli'] = data['process']
                self.save()
            if alive(s.get('host')) or alive(s.get('cli')):
                continue
            # The host has exited, so this poll reaps it. finish() takes the session off the active
            # list, after which no later pass would poll its host again.
            child = self.hosts.pop(sid, None)
            if child is not None:
                child.poll()
            exit_file = session / 'exit.json'
            if exit_file.exists():
                s.update(read_json(exit_file))
            # Every session comes here once its host has ended, also one whose host died. What its CLI reported
            # of its use is written into its folder, and its totals are kept for the total of the run
            # (accounting.usage).
            s['usage'] = usage(session, s['provider'], s['model'])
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

        A formal settlement says that some declaration is proved in Lean from the allowed axioms and that
        Lean confirmed its statement to be the root's, or the negation of the root's. What remains to be
        shown is that the root's statement, with every definition it is made of, is still the one that
        was posed. Every publication is refused that would change a statement or a definition in place, or
        the file of a module that the root's module imported when the instance was created
        (canon.check_definition_modules), so this holds by construction; here it is read off once more from
        the two ends: the index in the instance's first commit against the index as it stands
        (canon.statement_differences), and the files of those modules in the first commit against the files
        as they stand. The comparison is repeated whenever the settling proof or the library's revision is
        another.

        A difference is kept with its description, and a comprehensive review of the settling proof is
        requested once for it, so that sessions examine what the settlement now rests on."""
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
        differences = statement_differences(first, Canon(self.instance).load_index(), root)
        # Git compares the files, so that a conversion of line endings between the repository and the working
        # files is no difference. With renames detected, a module moved to another path would be listed under
        # its new path alone.
        files = {'canon/lean/' + module_file(module): module for module in definition_modules(self.instance)}
        if files:
            listed = git(self.instance, 'diff', '--name-only', '--no-renames', '-z', commit, '--', *files)
            differences += [f'the file of the definition module {files[path]} is not the file the first commit has'
                            for path in sorted(listed.split('\0')) if path]
        checked = {'proof': proof, 'revision': self.model['revision'], 'compared_with_commit': commit,
                   'status': 'changed' if differences else 'unchanged', 'differences': differences, 'at': time.time()}
        if differences and not (record and record['differences'] == differences):
            request = self.instance / 'control/requests' / (uid('request') + '.json')
            write_json(request, {'kind': 'review', 'elements': [proof], 'concerns': [],
                                 'reason': 'The root is formally settled, and its statement or a definition under it '
                                           'is not what the first commit of the instance fixed: '
                                           + '; '.join(differences)})
            checked['review_request'] = str(request)
        self.state['root_check'] = checked
        self.save()

    def conflicts(self):
        """Contested statements, each with the judgments that currently oppose one another.

        The key changes when a proof on either side is judged again, so the same opposition is
        examined once and a new one is a new cause."""
        elements = self.model['elements']
        keys = []
        for name in self.model['contested']:
            sides = [p for p in elements[name]['proofs'] if elements[p]['settled']]
            sides += [p for p in refuting_proofs(self.model, name) if p not in sides]
            keys.append(name + ':' + ','.join(sorted(str((elements[p]['verdict'] or {}).get('change')) for p in sides)))
        return keys

    def populate(self):
        model = self.model
        pending = [j for j in self.state['jobs'].values() if j['status'] in ('pending', 'running')]
        if not any(j['role'] == 'review' and j['task']['kind'] == 'comprehensive' for j in pending):
            # A concern every proof of which has been replaced since questions no proof the canon has
            # (knowledge.proof_changed), so there is nothing for a review to trace.
            concerns = [key for key, value in model['concerns'].items()
                        if value['status'] != 'cleared' and key not in self.state['processed_concerns']
                        and set(value['targets']) - set(value['earlier'])]
            conflicts = [key for key in self.conflicts() if key not in self.state['processed_conflicts']]
            if concerns or conflicts:
                self.enqueue('review', {'kind': 'comprehensive', 'concerns': concerns, 'conflicts': conflicts,
                                        'purpose': 'The runner assigned this review because the concerns listed '
                                                   'here are not cleared and the statements listed under '
                                                   'conflicts are contested.'})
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
        due = [cid for cid in model['changes'] if cid not in model['organized']]
        if len(due) >= self.settings['organizer_every_records'] and not any(j['role'] == 'organizer' for j in pending):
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
        goal = self.state['pipelines'][job['pipeline']].get('subinstance')
        if session['role'] == 'attempt' and goal:
            # What a subinstance has for an attempt is asked again once something was published since this one was
            # launched (attempt_due), also where the subinstance was stopped meanwhile.
            self.state['subinstances'][goal]['idle_since'] = read_json(
                self.session_dir(sid) / 'input.json')['revision']
        elif session['role'] == 'attempt':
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
        return any(pipeline['role'] == 'attempt' and pipeline['producer'] and not pipeline.get('subinstance')
                   and (current['work'].get(pid) or {}).get('by') == pipeline['producer']
                   and not (baseline['work'].get(pid) or {}).get('by')
                   for pid, pipeline in self.state['pipelines'].items())

    def attempt_dispatch_ready(self):
        gate = self.state['attempt_dispatch_gate']
        if gate is None:
            return True
        before = json.dumps(gate, sort_keys=True)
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
            if self.state['sessions'][sid]['status'] not in ACTIVE_STATUSES:
                gate['probe_session'] = None
        if before != json.dumps(gate, sort_keys=True):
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

    def pool(self, job):
        """The goal of the subinstance in whose slots the sessions of a job run, or None for the slots of the
        research (job_pool)."""
        return job_pool(self.state, job)

    def room(self, pool=None, jobs=None):
        """How many slots are free, of the research or of the subinstance `pool`: those that its sessions and the
        delayed ones among `jobs` (delayed) leave. A session counts where it was launched. The Lean broker counts
        the slots of a subinstance by the same rule (runtime_support.allowed_sessions)."""
        if pool is None:
            slots = self.settings['max_sessions']
        else:
            slots = subinstance_slots(self.settings, self.state['subinstances'][pool])
        return slots - sum(1 for _, s in self.active() if s.get('pool') == pool) - self.delayed(jobs, pool)

    def delayed(self, jobs=None, pool=None):
        """The number of waiting jobs that keep a slot while they wait: those that wait out the delay of a
        failure and nothing else. They are counted among `jobs`, or among all the jobs where none are given,
        for the slots of the research or of the subinstance `pool`.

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
        else holds back (held) is not counted either: an intake, a drain, a backlog of peers and reviews or a
        submission that a peer waits for can each last far beyond a delay."""
        now = time.time()
        return sum(1 for job in (self.state['jobs'].values() if jobs is None else jobs)
                   if job['status'] == 'pending' and job['not_before'] > now
                   and self.pool(job) == pool and not self.held(job)
                   and not self.waits_for_its_kind(job) and self.selection(job['role'], job) is not None)

    def question_view(self, launching=False):
        """Free, occupied and choosing questions as the runner counts them.

        While an exploration waits to launch or relaunch, its pipeline may still record a question:
        the runner's earlier assignment in its job, or the declaration of a failed session that the
        pipeline names as producer until the relaunch replaces it. No live explorer holds that
        question, and the pipeline is not choosing yet. When a pending exploration is launched, every
        pending exploration's pipeline is therefore left out, and such a question is free to whichever
        of them launches first. Leaving out only the launching job's own pipeline would let two pending
        explorations hold each other back for good: each would count the other as a chooser, or as the
        holder of the question it would itself take, while that question stays free.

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

    def dispatch_pending(self):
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
        order (delayed)."""
        changed = False
        ordered = sorted((job for job in self.state['jobs'].values() if job['status'] == 'pending'),
                         key=lambda j: (not j['task'].get('continues'), PRIORITY[j['role']]))
        for place, job in enumerate(ordered):
            pool = self.pool(job)
            if self.room(pool, ordered[:place + 1]) <= 0:
                continue
            # A job whose last session handed its task over continues work that is under way (hand_over).
            # What cancels or holds back a new attempt, exploration or formalizer does not apply to it, apart from
            # the hold of an intake (held).
            fresh = not job['task'].get('continues')
            # Nor is anything begun for a subinstance that does not run; it makes new ones when it does.
            left = pool is None and self.state['pipelines'].get(job['pipeline'], {}).get('subinstance')
            if (self.state['complete'] or left) and fresh and job['role'] in ('attempt', 'explore'):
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
            # An intake, a drain, a backlog of peers and reviews or a submission that a peer waits for holds the job
            # back (held). Nothing below is asked of it, so the hold neither spends the launch interval nor uses up a
            # request for an exploration.
            if self.held(job):
                continue
            if job['role'] == 'explore' and fresh and (not self.launch_due() or not (
                    self.question_slot(launching=True) if pool is None
                    else self.goal_question_free(pool, launching=True))):
                continue
            if job['role'] == 'attempt' and fresh and pool is not None:
                if not self.launch_due() or not self.attempt_due(pool):
                    continue
            elif job['role'] == 'attempt' and fresh:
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
            if job['not_before'] <= time.time() and self.selection(job['role'], job):
                self.dispatch(job['id'])  # saves what it changes
        if changed:
            self.save()

    def schedule(self):
        self.populate()
        self.dispatch_pending()
        # While an intake or a drain holds them back (held), no new attempt or exploration is made, in the research or
        # in a subinstance, and while a peer or a review waits to be launched in a pool (backlog), none is made in
        # that pool. The request for an exploration, the spacing of launches and the counts stay as they are.
        if self.state['complete'] or intake_hold(self.state) or self.draining():
            return
        if not backlog(self.state):
            self.schedule_research()
        for goal, one in self.state['subinstances'].items():
            if one['status'] == 'running' and not backlog(self.state, goal):
                self.schedule_subinstance(goal)

    def oversee(self):
        """Bring the subinstances up to date: take up those that organizers launched, end those whose goal is
        settled or refuted, and start those that wait, while there is room (settings, `subinstances`).

        A subinstance is `queued` until it runs, and `stopped` from the operator's stop to the operator's resume
        (ingest_inputs). One whose goal was settled, or refuted, waits again where a later review withdrew what
        settled it. With more running than `max` allows, those that were launched last wait."""
        known, before = self.state['subinstances'], json.dumps(self.state['subinstances'], sort_keys=True)
        for goal, launched in self.model['subinstances'].items():
            known.setdefault(goal, {'goal': goal, 'question': launched['question'], 'status': 'queued',
                                    'sessions': None, 'attempts': 0, 'explore_requested': False, 'idle_since': None,
                                    'stopped': False})
        for goal, one in known.items():
            ending = goal_ending(self.model, goal)
            if ending:
                one['status'] = ending
            elif one['stopped']:
                one['status'] = 'stopped'
            elif one['status'] != 'running':
                one['status'] = 'queued'
        # In the order in which they were launched, the running ones first.
        waiting = sorted((one for one in known.values() if one['status'] in ('running', 'queued')),
                         key=lambda one: one['status'] != 'running')
        for place, one in enumerate(waiting):
            one['status'] = 'running' if place < self.settings['subinstances']['max'] else 'queued'
        if before != json.dumps(known, sort_keys=True):
            self.save()

    def seen_from(self, goal):
        """The research as the sessions of a subinstance see it, with its goal as the root (knowledge.look_from)."""
        return look_from({**self.model}, goal)

    def goal_question(self, goal):
        return canonical_question(self.model, self.state['subinstances'][goal]['question'])

    def goal_question_free(self, goal, launching=False):
        return self.goal_question(goal) in self.question_view(launching)['free']

    def attempt_due(self, goal):
        """Whether a subinstance has work that remains for another attempt. After an attempt that found none worth
        taking on, it has none until something is published."""
        return (self.state['subinstances'][goal]['idle_since'] != self.model['sequence']
                and bool(self.seen_from(goal)['remaining']))

    def schedule_subinstance(self, goal):
        """Fill the free slots of a running subinstance with attempts on its goal and, after every explore_every-th
        attempt and whenever no attempt is due, with an exploration of the question about it. Where a job of the
        role waits already, no other is made: that one is launched first (dispatch_pending)."""
        one = self.state['subinstances'][goal]
        waiting = {job['role'] for job in self.state['jobs'].values()
                   if job['status'] == 'pending' and self.pool(job) == goal}
        while self.room(goal) > 0 and self.launch_due():
            due = self.attempt_due(goal) and self.selection('attempt')
            if (one['explore_requested'] or not due) and self.selection('explore') and self.goal_question_free(goal):
                role = 'explore'
            elif due:
                role = 'attempt'
            else:
                return
            if role in waiting or not self.dispatch(self.producer(role, subinstance=goal)):
                return

    def schedule_research(self):
        """Fill the free slots of the research with new attempts and explorations."""
        while self.room() > 0:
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
        signature = json.dumps([rows, self.model['sequence'], investigations], sort_keys=True)
        if signature != self.last_board:
            # A change of the board leaves the research as it is. The views that hold the research alone were
            # written when this runner last made its model (publish), or are written here on its first pass.
            render(self.instance, self.model, rows, research=self.last_board is None, state=self.state)
            self.last_board = signature

    def ingest_inputs(self):
        # Asked of a set: the list holds every request the instance has had, and this runs at every pass.
        seen = set(self.state['seen_requests'])
        waiting = [path for path in (self.instance / 'control/requests').glob('*.json')
                   if path.name not in seen and path.name not in self.unknown_requests]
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
            if request['kind'] == 'review':
                task = {'kind': 'comprehensive', 'concerns': request['concerns'], 'conflicts': [],
                        'requested_elements': request['elements'], 'purpose': request['reason']}
                self.enqueue('review', task, key='operator:' + path.stem)
            elif request['kind'] == 'organize':
                self.enqueue('organizer', {}, key='operator:' + path.stem)
            elif request['kind'] == 'subinstance':
                one = self.state['subinstances'][request['goal']]
                if request['sessions'] is not None:
                    one['sessions'] = request['sessions']
                if request['action'] is not None:
                    one['stopped'] = request['action'] == 'stop'
            elif request['kind'] == 'withdrawal':
                # The parts of the intake that have not gone to a peer are not given (advance_intake). The mark changes
                # nothing of an intake that has ended, and an intake that was refused is not there to be marked. The
                # intake request, if in this batch, has already been processed.
                for intake in self.state.get('intakes', ()):
                    if intake['request'] == request['intake']:
                        intake['withdrawn'] = True
            elif request['kind'] == 'reconsider-attempts':
                self.state['attempt_availability_epoch'] += 1
                probe = (self.state['attempt_dispatch_gate'] or {}).get('probe_session')
                if self.state['sessions'].get(probe, {}).get('status') not in ACTIVE_STATUSES:
                    probe = None
                self.state['attempt_dispatch_gate'] = {
                    'mode': 'reassess', 'reported_by': None, 'snapshot': None,
                    'baseline': self.current_availability(), 'probe_session': probe,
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
                                            'error': f'request {path.name} is of the kind {request["kind"]!r}, which this '
                                                     'runner does not know; the runner that is started next takes it '
                                                     'up where the installation knows that kind'}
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
            self.settings_stamp = stamp
            self.settings = load_settings(self.instance)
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
        self.oversee()
        self.attempt_dispatch_ready()
        self.refresh()
        if (self.instance / 'control/STOP').exists():
            # The stop holds back dispatch and nothing else. The work that is due is queued under it as well, as
            # the follow-ups of a session that ends under it are (finish). Without that, a runner whose root is
            # formally settled finds no job left below, takes itself for finished and exits while work is due.
            self.populate()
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
            self.state = read_json(self.state_path)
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
                        self.state = read_json(self.state_path)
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
        path = instance / 'runner/process.json'
        if path.exists():
            receipt = read_json(path)
            if receipt.get('token') == token and token in stdout.read_text(encoding='utf-8'):
                if alive(receipt['process']) or read_json(instance / 'runner/state.json')['finished']:
                    # The runner's own start record names the process to end. On Windows a virtual
                    # environment's python.exe is a redirector, and the runner is its child process.
                    return {'pid': receipt['process']['pid'], 'stdout': str(stdout), 'stderr': str(stderr),
                            'instance': str(instance)}
        if child.poll() is not None:
            raise RuntimeError('runner exited before readiness; read ' + str(stderr))
        time.sleep(0.05)


def status(instance):
    instance = Path(instance).resolve()
    state = read_json(instance / 'runner/state.json')
    model = replay(instance)
    from lean_broker import Paths, broker_status
    rows = board(instance, state, model)
    return {'instance': str(instance), 'runner_alive': runner_alive(instance),
            'root_state': model['root_state'], 'finished': state['finished'],
            # Whether the formally settled root still states what the first commit fixed (Runner.check_root);
            # nothing until the root is formally settled and a runner has seen it.
            'root_check': state.get('root_check'),
            'stopped': (instance / 'control/STOP').exists(),
            # Whether the operator has asked the run to drain (`drain`): `finished` says when it has drained.
            'draining': (instance / 'control/DRAIN').exists(), **schedule_view(state),
            'intake': intake_view(state), 'board': rows,
            'attempt_dispatch': state['attempt_dispatch_gate'],
            'subinstances': [{**one, 'active': sorted(sid for sid, s in state['sessions'].items()
                                                      if s.get('pool') == one['goal'] and s['status'] in ACTIVE_STATUSES)}
                             for one in state['subinstances'].values()],
            'questions': {**question_availability(instance, state, model, rows),
                          'explore_requested': state['explore_requested']},
            'blocks': state['blocks'], 'lean': broker_status(Paths(instance)),
            'usage': accounting.usage(instance, state), 'state': state}


def archive_finished(instance):
    import lzma
    import tarfile
    try:
        with InstanceLock(Path(instance) / 'runner/archive-lock', 'archiver'):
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
                            pack(Path(instance) / 'sessions' / sid)
                        except (OSError, ValueError, RuntimeError, tarfile.TarError, lzma.LZMAError, EOFError) as exc:
                            print(json.dumps({'session': sid, 'error': str(exc)}), file=sys.stderr, flush=True)
    except RuntimeError:
        pass
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog='Use %(prog)s COMMAND --help for arguments. A path in the JSON field "request" means the runner has a '
               'request to process. Check status for the outcome. Use start if the runner has exited. '
               'See reference/operations.md in the skill folder for procedures and status fields.')
    sub = parser.add_subparsers(dest='command', required=True, metavar='COMMAND')
    commands = {
        'init': 'Create an instance and compile the initial library. Start research separately.',
        'start': 'Start a detached runner and wait for its readiness record.',
        'run': 'Run in the foreground until the runner exits.',
        'status': 'Show runner activity, research results, queues, blocks and reported usage.',
        'stop': 'Pause dispatch, including follow-up sessions and resumed turns.',
        'drain': 'Lift any stop and finish work under way without starting new research.',
        'resume': 'Clear both stop and drain. Use start as well if the runner has exited.',
        'input': 'Save standing user instructions for future sessions.',
        'message': 'Queue a message for one running session.',
        'questions': 'Request publication of questions without peer development or review.',
        'describe': 'Request publication of index descriptions without peer development or review.',
        'submit': 'Ask a peer to develop one contribution for independent review.',
        'intake': 'Submit parts in order or withdraw the parts still waiting.',
        'review': 'Request a comprehensive review of published work.',
        'organize': 'Ask an organizer to review the library and update the account of the whole problem (q0).',
        'subinstance': 'Request a change to the pool working on one goal.',
        'reconsider-attempts': 'Request a fresh assessment of available work in the main pool.',
        'unblock': 'Request removal of usage and credit blocks for a provider.',
        'kill-session': 'Cancel one session, including any pending resumption.',
        'render': 'Rebuild the research views while the runner is off.',
        'restart-broker': 'Restart the Lean service for this instance after an environment change.',
        'cleanup': 'Reclaim space from builds, search files and caches, then pack the Git repository.',
    }
    maintenance = ('Run stop first. Wait for current turns, publications and Lean jobs to finish, including '
                   'queued publications and compiles. Sessions waiting behind the stop may stay open.')
    details = {
        'start': 'The new runner records its process in runner/process.json. Check runner_alive in status '
                 'after startup. A runner with no remaining work can already have exited.',
        'organize': 'You can request an organizer even when no new changes are waiting.',
        'status': 'Check runner_alive for the process, board for current work, stopped and draining for the controls, '
                  'and finished for completion of the run. A drain can finish with the root proposition unresolved. '
                  'Read root_state and root_check before reporting a mathematical result.',
        'stop': 'Current turns can finish. Queued and active publications continue. A drain stays recorded. '
                'Use drain to continue winding down or resume to lift both controls.',
        'drain': 'New sessions can continue existing tasks. Review, repairs and publication can take time. '
                 'Check finished and root_state separately in status. Use start if no runner is alive.',
        'input': 'Later instructions take precedence on the same subject. To reach a running session, '
                 'use message as well.',
        'message': 'The returned path confirms queuing. A session can end before delivery. '
                   'Use input for conditions that should also apply to future sessions.',
        'describe': 'Supply both --folder and --reason. Check the published descriptions against your request.',
        'intake': 'Supply --reason and one --folder per part, or use --withdraw alone. While an intake is open, '
                  'active sessions continue. The runner starts no new sessions to solve the root (attempt), '
                  'explore questions (explore) or formalize proofs (formalizer), even to continue a task. '
                  'Check intake in status for each part.',
        'reconsider-attempts': 'The runner launches one attempt session at a time to look for work. '
                                'Normal dispatch can resume when that session describes its work '
                                'on the board shown by status. Another report of no '
                                'worthwhile distinct work can pause attempts again. Dispatch controls still apply.',
        'review': 'Supply at least one --element or --concern. You can repeat either option.',
        'subinstance': 'Specify --stop, --resume or --sessions. You can set the session limit with either action.',
        'unblock': 'Use this when the account can run sessions again. The runner does not check '
                   'the account. Other blocks and dispatch controls stay in effect.',
        'kill-session': 'Check the session ID and role in status first. For roles attempt, explore and formalizer, '
                        'the runner sends surviving files and conversation evidence to a peer. The runner can retry a task '
                        'with no material or replace an interrupted peer, reviewer or organizer.',
        'restart-broker': maintenance,
        'cleanup': 'You can preview the cleanup at any time with --dry-run. Before removal, save results '
                   'you still need from any compiles you submitted yourself. ' + maintenance,
    }
    # The runner starts its own hosts and archiver. Keep those entry points out of the operator menu.
    for name in (*commands, '_session', '_archive'):
        p = sub.add_parser(name, description=commands.get(name), epilog=details.get(name),
                           **({'help': commands[name]} if name in commands else {}))
        if name in ('describe', 'submit'):
            # Keep missing arguments on the existing JSON error path while showing the required pair.
            p.usage = '%(prog)s [-h] instance --folder FOLDER --reason REASON' + (
                ' [--revision REVISION]' if name == 'describe' else '')
        elif name == 'intake':
            p.usage = ('%(prog)s [-h] instance --folder FOLDER [--folder FOLDER ...] --reason REASON\n'
                       '       %(prog)s instance --withdraw REQUEST')
        elif name == 'review':
            p.usage = '%(prog)s [-h] instance (--element ELEMENT | --concern CONCERN) ... [--reason REASON]'
        p.add_argument('instance', type=Path, help='new folder path' if name == 'init' else 'instance folder')
        if name == 'init':
            p.add_argument('--root', required=True, type=Path, help='UTF-8 file containing the root statement in words')
            p.add_argument('--canon', required=True, type=Path,
                           help='initial library folder containing lean/ and records/')
            p.add_argument('--root-declaration', required=True, help='the Lean name of the root statement')
            p.add_argument('--settings', type=Path, help='UTF-8 JSON settings file')
        if name == 'run':
            p.add_argument('--token', help=argparse.SUPPRESS)
        if name in ('input', 'questions', 'message'):
            p.add_argument('--file', required=True, type=Path,
                           help='UTF-8 JSON with reason and a questions array of objects with id, statement and grounds'
                           if name == 'questions' else 'nonempty UTF-8 text file')
        if name in ('kill-session', 'message'):
            p.add_argument('session', help='session ID from status')
        if name == 'review':
            p.add_argument('--element', action='append', default=[], help='declaration name in the canon')
            p.add_argument('--concern', action='append', default=[],
                           help='concern ID from knowledge/frontier.md in the instance')
            p.add_argument('--reason', default='Operator requested renewed examination.', help='what to investigate')
        if name == 'unblock':
            p.add_argument('--provider', required=True, choices=('codex', 'claude'),
                           help='provider whose usage or credit limit has cleared')
        if name == 'describe':
            p.add_argument('--folder', type=Path,
                           help='a folder with descriptions/modules/<Module path>.md and '
                                'descriptions/folders/<Folder path>.md')
            p.add_argument('--reason', help='why these descriptions are published')
            p.add_argument('--revision', type=int, default=None,
                           help='canon revision used to write the descriptions (defaults to the current revision)')
        if name == 'submit':
            p.add_argument('--folder', type=Path,
                           help='required folder containing report.md and its supporting files')
            p.add_argument('--reason', help='required explanation for the peer')
        if name == 'intake':
            p.add_argument('--folder', type=Path, action='append', default=[],
                           help='folder containing report.md and supporting files for one part, in submission order')
            p.add_argument('--reason', help='explanation sent with every part')
            p.add_argument('--withdraw', metavar='REQUEST',
                           help='intake request filename from status. Parts marked in_progress continue '
                                'even if the peer has yet to start')
        if name == 'subinstance':
            p.add_argument('--goal', required=True, help='the goal of the subinstance, as status names it')
            action = p.add_mutually_exclusive_group()
            action.add_argument('--stop', dest='action', action='store_const', const='stop',
                                help='stop new research on this goal. Active sessions continue and follow-up jobs '
                                     'can run in the main pool')
            action.add_argument('--resume', dest='action', action='store_const', const='resume',
                                help='queue a stopped subinstance again if its goal is still open')
            p.add_argument('--sessions', type=int, help='override subinstances.sessions for this goal (at least 1)')
        if name == 'cleanup':
            p.add_argument('--dry-run', action='store_true',
                           help='show counts and unmet conditions without removing anything')
    args = parser.parse_args(argv)
    instance = args.instance.resolve()
    try:
        result = {'instance': str(instance)}
        if args.command == '_session':
            return session_host(instance)
        if args.command == '_archive':
            return archive_finished(instance)
        if args.command != 'init':
            instance_metadata(instance)  # refuses a folder whose instance.json has another schema
        if args.command == 'init':
            initialize(instance, args.root, args.canon, args.root_declaration, args.settings)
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
                raise ValueError('the first commit of this instance cannot be read. init makes it as its last '
                                 'step, so a folder in which init did not run to its end has none: such a folder '
                                 'is not an instance, and init creates the instance at a new path. '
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
            # its whole text, so the result says what the session receives of it. The Codex CLI is told to hand
            # on whatever the hook returns (launch.codex_hooks), so a session on it receives such a message whole.
            size = len(message_hook.HANDED % ('operator', content))
            if size > message_hook.WHOLE and state['sessions'][args.session]['provider'] == 'claude':
                result['shortened'] = (f'the message is {size} characters with the line that names its sender, and '
                                       f'the CLI hands a session at most {message_hook.WHOLE} characters whole: the '
                                       'session receives the beginning of the message and the path of a file that '
                                       'holds all of it, and is not asked to read that file')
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
                    raise ValueError('unknown review target: ' + ', '.join(unknown) + '; --element takes the name of a '
                                     'declaration as the canon shows it, and --concern the ID of a concern as the '
                                     'frontier lists it')
                request.update(elements=args.element, concerns=args.concern, reason=args.reason)
            path = instance / 'control/requests' / (uid('request') + '.json')
            write_json(path, request)
            result['request'] = str(path)
        elif args.command == 'subinstance':
            known = read_json(instance / 'runner/state.json')['subinstances']
            if args.goal not in known:
                raise ValueError(f'no subinstance has the goal {args.goal}; there are: ' + (', '.join(known) or 'none'))
            if args.action is None and args.sessions is None:
                raise ValueError('subinstance needs --stop, --resume or --sessions')
            if args.sessions is not None and args.sessions < 1:
                raise ValueError('--sessions must be at least 1')
            path = instance / 'control/requests' / (uid('request') + '.json')
            write_json(path, {'kind': 'subinstance', 'goal': args.goal, 'action': args.action, 'sessions': args.sessions})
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
                raise ValueError('no module or folder of the canon has the name: ' + ', '.join(unknown)
                                 + '; a module line is filed under descriptions/modules/ and a folder '
                                 'description under descriptions/folders/, each at the path its name gives')
            # The revision of the canon the texts were written against becomes the revision of each description
            # (canon_index.apply_descriptions). The texts were written outside the run, from the canon as it was
            # at some earlier time, and a module that came to a folder since then is one its description has not
            # seen. The revision is the number the command `index` shows: the sequence of the latest publication.
            present = replay(instance, index)['sequence']
            revision = present if args.revision is None else args.revision
            if not 0 <= revision <= present:
                raise ValueError(f'--revision takes the revision of the canon the descriptions were written against, '
                                 f'from 0 to {present}, the revision the canon has now; got {revision}')
            # The texts are copied, in their stored form, into a folder of the request, so that the publication
            # does not depend on the folder given here staying as it is. The copy is complete before the
            # request names it: the runner collects a request as soon as its file is there.
            rid = uid('request')
            copy = instance / 'control/requests' / (rid + '-descriptions')
            staging = copy.with_name(copy.name + '.part')
            for kind, key in canon_index.KINDS.items():
                for name, text in described[key].items():
                    target = canon_index.description_file(staging, kind, name)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    write_text(target, text)
            rename_directory(staging, copy)
            path = instance / 'control/requests' / (rid + '.json')
            write_json(path, {'kind': 'descriptions', 'reason': args.reason, 'folder': str(copy), 'revision': revision})
            result.update(request=str(path), modules=len(described['modules']), folders=len(described['folders']),
                          revision=revision)
        elif args.command == 'submit':
            # The operator's material, such as things that sessions left in their reports, reaches the canon
            # only through a peer and a review, as a producing session's work does (Runner.take_submission).
            if args.folder is None or args.reason is None:
                raise ValueError('submit needs --folder and --reason')
            if not args.reason.strip():
                raise ValueError('submit needs a nonempty --reason')
            # The copy is complete before the request names it (copy_submission).
            rid, copy, files = copy_submission(instance, {'': submission_folder(args.folder)})
            path = instance / 'control/requests' / (rid + '.json')
            write_json(path, {'kind': 'submission', 'folder': str(copy), 'reason': args.reason, 'by': 'operator',
                              'role': None, 'task': None})
            result.update(request=str(path), files=files)
        elif args.command == 'intake' and args.withdraw is not None:
            # The user has decided that the parts of an intake that have not gone to a peer are not to enter: the runner
            # gives none of them, and the part under way goes on to its end (Runner.ingest_inputs, advance_intake). The
            # path that `intake` printed names the request as well as its file name does.
            if args.folder or args.reason is not None:
                raise ValueError('intake --withdraw is given without --folder and --reason')
            name = Path(args.withdraw).name
            given = instance / 'control/requests' / name
            if not given.is_file() or read_json(given).get('kind') != 'intake':
                raise ValueError(f'no intake request of this instance is named {name}; give the file name of the '
                                 "intake's request, which status shows under intake as its request")
            path = instance / 'control/requests' / (uid('request') + '.json')
            write_json(path, {'kind': 'withdrawal', 'intake': name})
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
            rid, copy, _ = copy_submission(instance, {str(number): folder for number, folder in enumerate(args.folder, 1)},
                                           'intake')
            parts = [copy / str(number) for number in range(1, len(args.folder) + 1)]
            path = instance / 'control/requests' / (rid + '.json')
            write_json(path, {'kind': 'intake', 'folders': [str(part) for part in parts], 'reason': args.reason})
            result.update(request=str(path),
                          parts=[sum(1 for item in part.rglob('*') if item.is_file()) for part in parts])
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
                raise ValueError('the Lean broker was not replaced: ' + '; '.join(unmet))
            # No session is in a turn or waits for publication, so every session still active is held behind STOP.
            state = read_json(instance / 'runner/state.json')
            result['held_sessions'] = sorted(sid for sid, s in state['sessions'].items()
                                             if s['status'] in ACTIVE_STATUSES)
            paths = Paths(instance)
            try:
                stop_broker(paths)
            except RuntimeError as exc:
                raise RuntimeError(f'{exc}, so none was started in its place; run restart-broker again') from None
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
