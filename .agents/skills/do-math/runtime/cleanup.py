"""Reclaim space without losing research records or files needed by unfinished tasks.

Cleanup removes eligible files under runner/lean/ and runner/search/.
It also asks Git to pack the instance repository. It leaves sessions/, canon/, knowledge/
and control/ alone. See ../operator/recovery.md for the operator procedure.

An ended session can still have readers. Its successor, peer or reviewer may need to
retrieve a build or follow a search receipt. Use finished_sessions to check whether
the pipeline or standalone job has finished processing the work.

* Keep Lean jobs and builds while a session can still need them. The broker can also
  check a result by ID when it sees a duplicate request. Keep results for IDs still
  in the queue. Retain calibration folders because the calibration table can point
  to stdout.log as the only explanation of a rejection.
* A build that used a cached module can still need its compiler output. Preserve the
  cache entries for retained builds and jobs and for the current canon. If cleanup
  cannot establish which entries to keep, skip the cache. A later build can recreate
  other entries by compiling the modules again.
* Keep search answers at the paths cited in session reports and preserve the usage
  ledger. Other files can go once the caller qualifies for cleanup and no worker
  holds the lock. Check shared files under joint/ separately. Even a finished
  search may need to run again after cleanup.

The preview estimates what is removable at the time of the survey. For actual removal,
clean checks the maintenance conditions again after acquiring the broker lock. Search
workers use separate locks, which sweep checks before removing their files.
"""
import os
from pathlib import Path
import re
import shutil
import time

from canon import Canon, library_modules
from coordination import ACTIVE_STATUSES
from lean_broker import (ACTIVE, BUILD_ID, FINISHED, JOB_ID, OWNERS, Paths, cached_entry, discover_modules,
                         ensure_broker, environment_of, module_key, saved_state, stop_broker)
from runtime_support import InstanceLock, alive, git, read_json

REMOVING = 'removing-'  # the name of a job's or build's folder begins so from the moment it is taken out of sight
MANIFEST = '.artifacts.json'  # the file that makes a cache entry complete (lean_broker.cached_entry)
ENTRY_FILE = re.compile(r'([0-9a-f]{32})(\..+)')  # a file of a cache entry: the key, then the suffix
# A file that a broker was writing into the cache when it ended. lean_broker.Broker.cache_module writes each file
# of an entry under such a name and then moves it onto the entry's own.
UNFINISHED_FILE = re.compile(r'\.[0-9a-f]{32}\..+\.[0-9a-f]{32}')
SHOWN = 20  # how many of the files and folders that could not be removed the result names
# The folder of a search or of a blind descent test under runner/search/ (search.key_of, search_folder).
SEARCH_ID = re.compile(r'[st]-[0-9a-f]{16}(-r\d+(-\d+)?)?')
REQUEST = 'request.json'  # what was asked, with the caller; a later command finds a search by it (search.began_at)
ANSWERS = 'answers'  # the answers of a search, one file for each question: what stays in an emptied folder
WORKER_LOCK = 'worker.lock'  # held by the process that does the work of such a folder while it lives (search.work)
# What goes first from such a folder: the result, the mark that it was given, and the list of the parts (sweep).
ANSWERED = ('result.json', 'delivered', 'parts.json')


# ----------------------------------------------------------------------------- when an instance is cleaned

def unmet_conditions(instance):
    """List the conditions that still prevent cleanup or a broker restart.

    Both commands require a stop. Active turns, publications and Lean jobs must
    have finished. A session waiting for another turn can remain open. The checks
    describe the state we can see now. They cannot rule out new work or a request
    the broker has yet to register.
    """
    instance = Path(instance)
    state = read_json(instance / 'runner/state.json')
    unmet = []
    if not (instance / 'control/STOP').exists():
        unmet.append('Run stop first to pause new sessions and further turns.')
    turns, publishing = [], []
    for sid, session in state['sessions'].items():
        if session['status'] == 'publishing':
            publishing.append(sid)
        elif session['status'] in ACTIVE_STATUSES:
            check = instance / 'sessions' / sid / 'end-check.json'
            held = check.is_file() and read_json(check)['status'] == 'waiting_dispatch'
            if not held or alive(session.get('cli')):
                turns.append(sid)
    if turns:
        unmet.append('Cannot confirm that these active sessions are paused: ' + ', '.join(sorted(turns))
                     + '. For a session waiting for its next turn, check that end-check.json shows '
                       'waiting_dispatch and that the recorded CLI process has exited. If the session '
                       'has ended, check that the runner processed its exit.')
    if publishing or state.get('publication') or state.get('publish_queue'):
        unmet.append('A publication is in progress or queued. Check state.publication and state.publish_queue.'
                     + (' Sessions awaiting publication: ' + ', '.join(sorted(publishing)) if publishing else ''))
    # The broker may not answer the request to save changes. The saved state can also omit queued
    # requests it has yet to register. An empty list here cannot prove that the broker is idle.
    compiles = saved_state(Paths(instance), current=True)
    unfinished = sorted(identifier for kind in ('jobs', 'builds')
                        for identifier, record in compiles.get(kind, {}).items() if record['status'] in ACTIVE)
    if unfinished:
        unmet.append('Lean compiles are queued or running: ' + ', '.join(unfinished))
    return unmet


def finished_sessions(state):
    """Return inactive sessions whose work has finished processing.

    Both cleanup and the archiver use this rule. A peer, reviewer or successor
    may need the files long after the session itself ends. Wait until the
    pipeline reaches done, or until a standalone job is done or cancelled."""
    finished = set()
    for sid, session in state['sessions'].items():
        job = state['jobs'][session['job']]
        pipeline = state['pipelines'].get(job['pipeline'])
        done = pipeline['stage'] == 'done' if pipeline else job['status'] in ('done', 'cancelled')
        if done and session['status'] not in ACTIVE_STATUSES:
            finished.add(sid)
    return finished


# ----------------------------------------------------------------------------- what stands there

def tree_size(folder, *, exclude=()):
    """Estimate the file count and bytes freed by removing a directory tree.

    Ignore files we cannot stat. Count each hard link as a file but omit its
    size while another link exists. A build can link to a cached module whose
    size the cache survey already counts."""
    files = size = 0
    for top, dirs, names in os.walk(folder):
        if exclude and top == os.fspath(folder):
            dirs[:] = [name for name in dirs if name not in exclude]
            names = [name for name in names if name not in exclude]
        for name in names:
            try:
                found = os.lstat(os.path.join(top, name))
            except OSError:
                continue
            files += 1
            if found.st_nlink <= 1:
                size += found.st_size
    return files, size


def survey_compiles(folder, pattern, finished, waiting):
    """Identify the job or build folders eligible for removal.

    Check IDs against pattern. Keep queued requests, calibration
    evidence and results whose owners may still need them. A result qualifies
    for removal when it is final, its owner is in finished or OWNERS and the
    request has left the queue.

    List eligible duplicates before their targets. A duplicate has no session
    of its own in the result, so use the target's eligibility and check the
    duplicate's queue entry separately. Also retry folders already renamed
    with REMOVING after an interrupted cleanup.

    Return the removable folders with their sizes in unread, a count of the
    others in kept, the cache keys found in retained results and the first ID
    with an unreadable result, if any. An unreadable build prevents cache cleanup."""
    ended, duplicates, keys, unread, kept, unreadable = {}, {}, set(), [], 0, None
    names = []
    if folder.is_dir():
        with os.scandir(folder) as listing:
            names = sorted(item.name for item in listing if item.is_dir(follow_symlinks=False))
    for name in names:
        if name.startswith(REMOVING) and pattern.fullmatch(name[len(REMOVING):]):
            unread.append(name)
            continue
        if not pattern.fullmatch(name):
            kept += 1
            continue
        try:
            record = read_json(folder / name / 'result.json')
            if not isinstance(record, dict):
                raise ValueError('not an object')
        except FileNotFoundError:
            kept += 1
            continue
        except (OSError, ValueError):
            kept += 1
            unreadable = unreadable or name
            continue
        if record.get('status') == 'duplicate':
            duplicates[name] = record.get('duplicate_of')
            continue
        owner = record.get('session')
        ended[name] = (record.get('status') in FINISHED and isinstance(owner, str)
                       and (owner in finished or owner in OWNERS) and name not in waiting)
        if not ended[name]:
            kept += 1
            if record.get('key'):
                keys.add(record['key'])
            rows = record.get('modules')
            for row in rows.values() if isinstance(rows, dict) else ():
                if isinstance(row, dict) and row.get('key'):
                    keys.add(row['key'])
    answered = [name for name, target in duplicates.items()
                if isinstance(target, str) and ended.get(target) and name not in waiting]
    kept += len(duplicates) - len(answered)
    unread += answered + [name for name, over in ended.items() if over]
    listed = []
    for name in unread:
        files, size = tree_size(folder / name)
        listed.append({'path': folder / name, 'files': files, 'bytes': size})
    return {'unread': listed, 'kept': kept, 'keys': keys, 'unreadable': unreadable}


def canon_keys(instance, paths, broker):
    """Return a cache key for every module in the canon, or an empty map and a reason.

    Reconstruct the keys as for a cached build, using the broker's saved
    environment, each module's source hash and the identities of the local
    imports it reads. If an import lacks a cache entry, we may be unable to
    identify the keys of dependent modules. Keep the entire cache in that case.

    During startup the broker can spend minutes waiting for Lake before
    recording a Lean version. Distinguish that wait from a missing cache
    entry so an operator knows when to retry without rebuilding."""
    try:
        library = read_json(instance / 'instance.json')['library']
        lean_root = Canon(instance).lean
        modules = discover_modules(lean_root, [path for _, path in library_modules(lean_root, library)])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {}, f'Cleanup could not read the modules in the canon. {exc}'
    if not modules:
        return {}, 'Cleanup found no Lean modules in the canon. Check the library name and the files in canon/lean/.'
    if 'version' in broker and broker['version'] is None and not broker.get('version_error'):
        return {}, ("The broker has not recorded the Lean version yet. Cleanup needs that version to identify "
                    "the cache entries the canon uses. Check that the broker finished starting up and retry "
                    "cleanup when status shows the expected value for lean.version.")
    try:
        environment = environment_of(broker)
    except (KeyError, TypeError):
        return {}, ("Cleanup could not identify the Lean environment from the broker’s saved state. "
                    "Check that the broker started correctly. In status, look for errors in lean.version_error "
                    "and lean.config_error.")
    keys, identities, absent = {}, {}, []
    for name, module in modules:
        if all(needed in identities for needed in module['needs']):
            key = module_key(environment, name, module['source_sha256'],
                             [(needed, identities[needed][module['reads']]) for needed in module['needs']])
            found = cached_entry(paths.cache, key)
            if found is not None:
                keys[name], identities[name] = key, found[1]
                continue
        absent.append(name)
    if absent:
        return {}, (f'Cleanup could not verify cache entries for {len(absent)} of the {len(modules)} modules '
                    f'in the canon, including {absent[0]}. A missing cache entry for one module can prevent '
                    'verification of every module that imports it. Check the broker’s Lean environment and '
                    'the last build of the canon in that environment.')
    return keys, None


def survey_cache(instance, paths, broker, named, unreadable):
    """Find cache files that the canon and retained jobs and builds no longer need.

    An unreadable build result or an incomplete set of canon keys leaves the
    cache intact. Return the reason in skipped. Otherwise protect the canon,
    the keys in named and any keys in active builds in the broker's saved
    state. A preview can run before these builds have results on disk.

    Group removable files by key and suffix in unread. List temporary writes
    separately in unfinished. Count retained keys and unknown files in kept."""
    entries, unfinished, unknown = {}, [], 0
    if paths.cache.is_dir():
        with os.scandir(paths.cache) as listing:
            for item in listing:
                try:
                    regular = item.is_file(follow_symlinks=False)
                    size = item.stat(follow_symlinks=False).st_size if regular else 0
                except OSError:
                    continue  # gone since it was listed
                entry = ENTRY_FILE.fullmatch(item.name) if regular else None
                if entry:
                    entries.setdefault(entry[1], {})[entry[2]] = size
                elif regular and UNFINISHED_FILE.fullmatch(item.name):
                    unfinished.append((Path(item.path), size))
                else:
                    unknown += 1
    reason = canon = None
    if unreadable:
        reason = (f'Cleanup could not read the record for build {unreadable}. It cannot tell which '
                  'entries that build needs, so it leaves the cache intact.')
    else:
        canon, reason = canon_keys(instance, paths, broker)
    if reason:
        return {'skipped': reason, 'unread': {}, 'unfinished': [], 'kept': {'entries': len(entries)}}
    stated = {row['key'] for build in broker.get('builds', {}).values() if build['status'] in ACTIVE
              for row in build.get('modules', {}).values() if row.get('key')}
    used = set(canon.values())
    others = (named | stated) - used
    return {'skipped': None,
            'unread': {key: files for key, files in entries.items() if key not in used and key not in others},
            'unfinished': unfinished,
            'kept': {'canon': len(used), 'named_by_builds': len(others & set(entries)), 'unknown_files': unknown}}


def lock_held(path):
    """Check an existing lock without creating a missing lock file.

    If the file cannot be opened or the lock cannot be acquired, assume the
    work is still active. A successful probe releases the lock immediately."""
    if not path.is_file():
        return False
    lock = InstanceLock(path)
    try:
        lock.__enter__()
    except (OSError, RuntimeError):
        return True
    lock.__exit__(None, None, None)
    return False


def idle_part(home, name):
    """The files that go for one part under joint/ of the folder `home`, as [(path, bytes)], or None while a
    search waits on the part.

    A search that waits for a reading of a part leaves a file in the part's folder joint/<name>/, named
    <folder of the search>-<number of the part>.json (search.joint_entry), and the process that reads the part
    holds joint/<name>.lock meanwhile (search.read_search_parts). So a search waits on the part while a process
    holds that lock, and while a process does the work of a search that has a file in the folder. Otherwise the
    lock file goes, with the files that searches without such a process left in the folder."""
    lock, folder = home / 'joint' / (name + '.lock'), home / 'joint' / name
    if lock_held(lock):
        return None
    files = [lock]
    if folder.is_dir():
        for entry in sorted(folder.iterdir()):
            if lock_held(home / entry.name.rsplit('-', 1)[0] / WORKER_LOCK):
                return None
            files.append(entry)
    sizes = []
    for path in files:
        try:
            sizes.append((path, os.lstat(path).st_size))
        except OSError:
            continue  # not there, or gone since it was listed
    return sizes


def survey_search(home, finished):
    """Find disposable search files under runner/search/ while keeping answer paths valid.

    List a folder in unread only if its request identifies the operator or a
    finished session and no worker holds its lock. Count only the files and
    bytes outside answers/. Count other recognized search folders in kept.
    Check shared parts separately and list idle ones in joint."""
    unread, joint, kept, names, parts = [], [], 0, [], []
    if home.is_dir():
        with os.scandir(home) as listing:
            names = sorted(item.name for item in listing if item.is_dir(follow_symlinks=False))
    for name in names:
        if not SEARCH_ID.fullmatch(name):
            continue
        folder = home / name
        try:
            caller = read_json(folder / REQUEST)['caller']
        except (OSError, ValueError, KeyError, TypeError):
            caller = None
        if not (caller == 'operator' or isinstance(caller, str) and caller in finished) \
                or lock_held(folder / WORKER_LOCK):
            kept += 1
            continue
        files, size = tree_size(folder, exclude=(ANSWERS,))
        unread.append({'path': folder, 'files': files, 'bytes': size})
    if (home / 'joint').is_dir():
        with os.scandir(home / 'joint') as listing:
            parts = sorted({item.name.removesuffix('.lock') for item in listing})
    for name in parts:
        files = idle_part(home, name)
        if files is not None:
            joint.append({'name': name, 'files': files})
    return {'unread': unread, 'joint': joint, 'kept': kept, 'home': home}


def survey(instance, paths):
    """What a cleaning would remove as the instance stands at this moment, and what it would keep.

    Read the runner state to identify finished sessions, then check the owner
    of each job, build and search. Use the saved broker state and current canon
    to identify cache entries to keep. The survey removes no files."""
    state = read_json(instance / 'runner/state.json')
    finished = finished_sessions(state)
    broker = read_json(paths.state) if paths.state.exists() else {}
    waiting = {path.stem for path in paths.queue.glob('*.json')} if paths.queue.is_dir() else set()
    builds = survey_compiles(paths.builds, BUILD_ID, finished, waiting)
    jobs = survey_compiles(paths.jobs, JOB_ID, finished, waiting)
    cache = survey_cache(instance, paths, broker, builds['keys'] | jobs['keys'], builds['unreadable'])
    return {'builds': builds, 'jobs': jobs, 'cache': cache,
            'search': survey_search(instance / 'runner/search', finished)}


def removable(found):
    """The count of what a survey lists for removal, in the form in which `sweep` counts what it removed."""
    cache = found['cache']
    sizes = [size for files in cache['unread'].values() for size in files.values()]
    sizes += [size for _, size in cache['unfinished']]
    count = {'cache': {'entries': len(cache['unread']), 'files': len(sizes), 'bytes': sum(sizes)}}
    # Under `search` the files of the parts under joint/ are counted with those of the folders that are emptied.
    parts = [size for part in found['search']['joint'] for _, size in part['files']]
    for kind, further in (('builds', []), ('jobs', []), ('search', parts)):
        count[kind] = {'folders': len(found[kind]['unread']),
                       'files': sum(folder['files'] for folder in found[kind]['unread']) + len(further),
                       'bytes': sum(folder['bytes'] for folder in found[kind]['unread']) + sum(further)}
    return count


# ----------------------------------------------------------------------------- removing

def sweep(paths, found):
    """Remove the files marked by the survey and report counts and failures.

    Order each removal so an interruption leaves either a usable result or
    enough information to retry cleanup.

    * Remove a cache entry's manifest first. Without it the broker recompiles
      the module. If the manifest cannot be removed, keep the whole entry.
      Otherwise delete the artifacts before the logs. A later survey can still identify any
      leftover files by their key.
    * Rename a job or build directory before removing its contents. Readers
      looking up the ID can never open a half-deleted result. The next survey
      recognizes a directory left under the REMOVING prefix.
    * Keep search answers at their original paths. Acquire the worker lock
      before deleting anything. Remove result and delivery markers and the
      parts list before deleting the parts. A repeated search can then split
      the material again and discard obsolete readings (search.search_work).
      Remove request.json last so the next survey can still identify the caller
      if deletion fails. Check shared parts again just before removal because
      another search may have started waiting since the survey.

    Report failures through left so the operator can retry cleanup later."""
    count = {'cache': {'entries': 0, 'files': 0, 'bytes': 0}, 'search': {'folders': 0, 'files': 0, 'bytes': 0},
             'builds': {'folders': 0, 'files': 0, 'bytes': 0}, 'jobs': {'folders': 0, 'files': 0, 'bytes': 0}}
    left = []

    def remove_file(path, size, kind='cache'):
        try:
            os.unlink(path)
        except FileNotFoundError:
            return True
        except OSError as exc:
            left.append({'path': str(path), 'error': str(exc)})
            return False
        count[kind]['files'] += 1
        count[kind]['bytes'] += size
        return True

    for key, files in found['cache']['unread'].items():
        if MANIFEST in files and not remove_file(paths.cache / (key + MANIFEST), files[MANIFEST]):
            continue
        for suffix in sorted(set(files) - {MANIFEST}, key=lambda suffix: (suffix.endswith('.log'), suffix)):
            remove_file(paths.cache / (key + suffix), files[suffix])
        count['cache']['entries'] += 1
    for path, size in found['cache']['unfinished']:
        remove_file(path, size)

    def refused(function, path, error):
        left.append({'path': str(path), 'error': str(error)})

    for kind in ('builds', 'jobs'):
        for folder in found[kind]['unread']:
            path = folder['path']
            if not path.name.startswith(REMOVING):
                moved = path.with_name(REMOVING + path.name)
                try:
                    os.rename(path, moved)
                except FileNotFoundError:
                    continue
                except OSError as exc:
                    left.append({'path': str(path), 'error': str(exc)})
                    continue
                path = moved
            shutil.rmtree(path, onexc=refused)
            if not path.exists():
                for unit, amount in (('folders', 1), ('files', folder['files']), ('bytes', folder['bytes'])):
                    count[kind][unit] += amount
    home = found['search']['home']
    for folder in found['search']['unread']:
        path = folder['path']
        lock = InstanceLock(path / WORKER_LOCK, 'search')
        try:
            lock.__enter__()
        except FileNotFoundError:
            continue  # the folder has gone since the survey
        except (OSError, RuntimeError) as exc:
            left.append({'path': str(path), 'error': str(exc)})  # a process has begun its work there since the survey
            continue
        refusals = len(left)
        try:
            between = set(os.listdir(path)) - {*ANSWERED, REQUEST, ANSWERS, WORKER_LOCK}
            for name in (*ANSWERED, *sorted(between), REQUEST):
                if len(left) > refusals:
                    break  # the request stays with what was refused, and the next survey finds the folder by it
                item = path / name
                if item.is_dir() and not item.is_symlink():
                    shutil.rmtree(item, onexc=refused)
                    continue
                try:
                    os.unlink(item)
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    refused(os.unlink, item, exc)
        finally:
            lock.__exit__(None, None, None)
        if len(left) > refusals:
            continue
        try:
            os.unlink(path / WORKER_LOCK)
            os.rmdir(path)  # a folder that held no answers
        except OSError:
            pass  # the answers stay in it, or a command is looking at the lock at this moment
        for unit, amount in (('folders', 1), ('files', folder['files']), ('bytes', folder['bytes'])):
            count['search'][unit] += amount
    for part in found['search']['joint']:
        files = idle_part(home, part['name'])  # as it stands now
        if files is None:
            continue
        folder = home / 'joint' / part['name']
        for path, size in files:
            if path.parent == folder:
                remove_file(path, size, 'search')
        try:
            os.rmdir(folder)
        except FileNotFoundError:
            pass
        except OSError:
            continue  # a search has left its file there since, or a file was refused: the lock file stays with it
        for path, size in files:
            if path.parent != folder:
                remove_file(path, size, 'search')
    return count, left


def end_broker(paths):
    """Suspend service for this instance and acquire the broker lock.

    Return the acquired lock and whether service was active. A shared broker
    can keep serving other instances. The lock prevents the broker from
    registering or advancing work here during cleanup. Requests already in
    the queue wait for service to resume.

    The runner can restart service between stop_broker and lock acquisition.
    If another process acquires the lock first, try again until the deadline.
    A failure at this stage precedes any removal."""
    was_alive = False
    deadline = time.monotonic() + 60
    while True:
        try:
            was_alive = stop_broker(paths) or was_alive
        except RuntimeError as exc:
            raise RuntimeError(f'{exc}. Cleanup stopped and nothing was removed.') from None
        lock = InstanceLock(paths.lock, 'Lean broker', wait=2.0)
        try:
            lock.__enter__()
            return lock, was_alive
        except RuntimeError:
            if time.monotonic() >= deadline:
                raise RuntimeError('Cleanup could not acquire the Lean broker lock and nothing was removed. '
                                   'Check broker activity before retrying.') from None


def repository(instance, pack):
    """Report the size of the instance repository's loose and packed objects.

    With pack enabled, run Git garbage collection and report counts before and
    after it. This preserves the publication history reachable from the current
    branch. Report a Git error separately from the results of file removal."""
    def count():
        counted = dict(line.split(': ', 1) for line in git(instance, 'count-objects', '-v').splitlines())
        return {'loose_objects': int(counted['count']), 'loose_bytes': int(counted['size']) * 1024,
                'packed_bytes': int(counted['size-pack']) * 1024}
    try:
        before = count()
        if not pack:
            return before
        git(instance, 'gc', '--quiet')
        return {'before': before, 'after': count()}
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        return {'error': str(exc)}


def clean(instance, dry_run=False):
    """Preview cleanup or remove eligible files and ask Git to pack the repository.

    A preview removes no files. It can ask a live broker to save its state (unmet_conditions).
    The result lists unmet conditions under `conditions` and estimates what could be removed
    under `removable`. The broker may not have registered every request yet.

    For removal, check the conditions before suspending broker service for this instance
    and again under the broker lock. Keep the lock throughout the survey and sweep so no
    build can start or advance during removal. The broker checks the cache again for new
    builds. If service was active, try to restore it afterward.

    Searches use separate locks. An operator can start a search during cleanup. Once its
    worker has the lock, sweep leaves the folder alone. A caller that tries to reuse a
    folder while sweep is emptying it may have to repeat the command (search.submit).

    The result reports removals under `removed` and failures under `left`, with paths for
    the first SHOWN failures. Check `kept` and `cache_skipped` for the survey's decisions.
    `broker` holds the restart receipt, an error, or None if no restart was needed.
    For an instance with a Git repository, `repository` reports object counts or an error.
    """
    instance = Path(instance).resolve()
    paths = Paths(instance)
    unmet = unmet_conditions(instance)
    if dry_run:
        found = survey(instance, paths)
        result = {'dry_run': True, 'conditions': unmet, 'removable': removable(found)}
    else:
        if unmet:
            raise ValueError('Cleanup could not start, so nothing was removed.\n' + '\n'.join(unmet))
        lock, was_alive = end_broker(paths)
        broker = None
        try:
            unmet = unmet_conditions(instance)
            if unmet:
                raise ValueError('The conditions for cleanup changed while the command was starting, '
                                 'so nothing was removed.\n' + '\n'.join(unmet))
            found = survey(instance, paths)
            count, left = sweep(paths, found)
        finally:
            lock.__exit__(None, None, None)
            if was_alive:
                try:
                    broker = ensure_broker(paths)
                except (OSError, RuntimeError) as exc:
                    broker = {'error': str(exc)}
        result = {'dry_run': False, 'conditions': [], 'removed': count,
                  'left': {'count': len(left), 'first': left[:SHOWN]}, 'broker': broker}
    result['kept'] = {'builds': found['builds']['kept'], 'jobs': found['jobs']['kept'], 'cache': found['cache']['kept'],
                      'search': found['search']['kept']}
    result['cache_skipped'] = found['cache']['skipped']
    if (instance / '.git').is_dir():
        result['repository'] = repository(instance, pack=not dry_run)
    return result
