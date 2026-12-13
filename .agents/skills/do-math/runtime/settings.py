"""The settings of a research instance: their defaults and the check of a settings file."""
from copy import deepcopy
from functools import cache
import math
import os
from pathlib import Path
import shutil
from cli_adapter import build_command, provider_for_model
from runtime_support import LEAN_DEFAULTS, read_json

ROLES = ('attempt', 'explore', 'formalizer', 'peer', 'review', 'organizer')
PRODUCERS = ('attempt', 'explore', 'formalizer')
MODELS = [{'model': 'codex/gpt-6.2-astra', 'effort': 'xhigh'}]
# Peer and review come from a different model than the producing roles (reference/operations.md).
ROLE_MODELS = {'attempt': MODELS, 'explore': MODELS, 'organizer': MODELS,
               'formalizer': [{'model': 'codex/gpt-6.2-sol', 'effort': 'xhigh'}],
               'peer': [{'model': 'claude/claude-opus-5-5', 'effort': 'xhigh'}],
               'review': [{'model': 'claude/claude-fable-5-2', 'effort': 'xhigh'}]}
# The examiners of a peer's or an organizer's output, tried in order before the session's own model (examine.py).
ADVERSARIAL_MODELS = [{'model': 'codex/gpt-6.2-sol', 'effort': 'xhigh'}]
AXIOMS = ['propext', 'Classical.choice', 'Quot.sound']


def literature_server():
    """The literature server scholarly-mcp, where the repository that holds this skill keeps it.

    Every instance receives it unless its settings give `mcp_servers` themselves. `--public-only`
    serves the sources that need no institutional login (reference/operations.md, External tools)."""
    home = Path(__file__).resolve().parents[4] / 'services' / 'scholarly-mcp'
    python = home / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    return {'command': python.as_posix(), 'args': [(home / 'server.py').as_posix(), '--public-only']}


@cache
def executable(name):
    """A CLI as the search path of the system finds it, or its bare name where no folder of that path holds it.

    Looked up once in a process. validate takes the defaults at every call, and the runner and the Lean broker
    call it at every pass for as long as settings.json holds an edit that they reject (Runner.reload_settings,
    lean_broker.Broker.reload_settings). A lookup tries the name in each folder of the search path with each
    suffix that the system takes for a program, where it is not found earlier."""
    return shutil.which(name) or name


def defaults():
    return {'schema': 1, 'max_sessions': 4, 'explore_every': 1,
            # How many subinstances run at one time, and the sessions each has beside max_sessions unless the
            # operator gives it a number of its own (runner.py, `subinstance`).
            'subinstances': {'max': 2, 'sessions': 2},
            'organizer_every_records': 3, 'launch_interval': 180, 'models': deepcopy(MODELS),
            'roles': {role: deepcopy(listed) for role, listed in ROLE_MODELS.items()},
            'adversarial_models': deepcopy(ADVERSARIAL_MODELS),
            'cli': {p: executable(p) for p in ('codex', 'claude')},
            'retry_seconds': 60, 'retry_max_seconds': 1800,
            'mcp_servers': {'scholarly': literature_server()},
            # Meant not to be reached: a session ends by its own decision, by output that passes its check or
            # by handing its task over, and a lower value ends it at that number of resumed turns (ending.supervise).
            'max_end_resumptions': 1000,
            # Two considerations review weighs before accepting a correct proof (roles/review.md).
            'acceptance': {'decline_reducible_proofs': True,
                           'decline_uncomprehended_computation': True},
            # The light sessions that read the index of the canon for a search or a blind descent test
            # (search.py): their model, which is a Claude model, and their effort. `parallel` bounds how many of
            # them, and how many searches that read the research into memory, run at one time in the instance. The
            # user who runs these researches asked for at least eight. A light session is a call that waits on the
            # provider, and it takes a few hundred megabytes.
            'search': {'model': 'claude/sonnet', 'effort': 'medium', 'parallel': 8},
            'lean': {**LEAN_DEFAULTS, 'command': ['lean'],
                     'version_command': ['lean', '--version'], 'cwd': None,
                     'env': {}, 'cache_epoch': 'initial', 'allowed_axioms': list(AXIOMS),
                     # The folder of a shared Lean broker, which schedules the compiles of this instance
                     # together with those of others; null gives the instance a broker of its own.
                     'shared_broker': None}}


def check_resources(values, prefix=''):
    """Check the numbers by which a Lean broker schedules compiles, as many of them as `values` holds: those of the
    `lean` block of an instance, or those of a shared broker (lean_broker.pool_settings). `prefix` stands before
    the name of a key in what is said of it."""
    for key in ('memory_budget_mb', 'cpu_threads_budget', 'threads', 'calibration_expect_mb'):
        derived = key in ('memory_budget_mb', 'cpu_threads_budget')  # null: the broker derives the budget from the machine
        if key not in values or values[key] is None and derived:
            continue
        if type(values[key]) is not int or values[key] < 1:
            raise ValueError(f'{prefix}{key} must be a positive integer' + (' or null' if derived else ''))
    for key in ('min_free_memory_mb', 'max_passes'):
        if key in values and (type(values[key]) is not int or values[key] < 0):
            raise ValueError(f'{prefix}{key} must be a nonnegative integer')
    for key in ('confidence', 'default_spread'):
        if key in values and (type(values[key]) not in (int, float) or not math.isfinite(values[key])
                              or values[key] < 0):
            raise ValueError(f'{prefix}{key} must be a nonnegative finite number')


def validate(raw):
    if not isinstance(raw, dict) or raw.get('schema', 1) != 1:
        raise ValueError('settings must be a schema 1 object')
    sections = ('cli', 'lean', 'acceptance', 'search', 'subinstances')
    for section in sections:
        if not isinstance(raw.get(section, {}), dict):
            raise ValueError(section + ' must be an object')
    known = defaults()
    value = {**known, **raw}
    unknown = [key for key in raw if key not in known]
    for section in sections:
        value[section] = {**known[section], **raw.get(section, {})}
        unknown += [section + '.' + key for key in raw.get(section, {}) if key not in known[section]]
    if isinstance(raw.get('roles'), dict):
        # Role lists are keyed by role name, so a misspelled role is an unknown setting as well.
        unknown += ['roles.' + key for key in raw['roles'] if key not in ROLES]
    if unknown:
        # A misspelled key would otherwise leave its default silently in force.
        raise ValueError('unknown setting: ' + ', '.join(unknown))
    for key in ('max_sessions', 'explore_every', 'organizer_every_records',
                'retry_seconds', 'retry_max_seconds'):
        if type(value[key]) is not int or value[key] < 1:
            raise ValueError(f'{key} must be a positive integer')
    for key, least in (('max', 0), ('sessions', 1)):
        if type(value['subinstances'][key]) is not int or value['subinstances'][key] < least:
            raise ValueError(f'subinstances.{key} must be a whole number of at least {least}')
    if type(value['launch_interval']) is not int or value['launch_interval'] < 0:
        raise ValueError('launch_interval must be a nonnegative integer number of seconds')
    if type(value['max_end_resumptions']) is not int or value['max_end_resumptions'] < 0:
        raise ValueError('max_end_resumptions must be a nonnegative integer')
    for key, applied in value['acceptance'].items():
        if type(applied) is not bool:
            raise ValueError(f'acceptance.{key} must be true or false')
    if value['retry_max_seconds'] < value['retry_seconds']:
        raise ValueError('retry_max_seconds must be at least retry_seconds')
    search = value['search']
    if not isinstance(search['model'], str) or not search['model'].startswith('claude/'):
        # The reader that the settings name is a call of the Claude CLI without tools (light.command).
        raise ValueError(f"search.model must be a Claude model, claude/<model>; got: {search['model']!r}")
    # Refuses an effort the Claude CLI does not take. The executable is asked for only where a light session
    # is run, so settings without a Claude CLI stay valid for an instance that searches nothing.
    build_command('claude', search['model'], search['effort'], Path.cwd())
    if type(search['parallel']) is not int or search['parallel'] < 1:
        raise ValueError('search.parallel must be a positive integer')
    if not isinstance(value['roles'], dict):
        raise ValueError('roles must be an object')
    if not isinstance(value['mcp_servers'], dict) or not all(isinstance(k, str) and isinstance(v, dict) for k, v in value['mcp_servers'].items()):
        raise ValueError('mcp_servers must map explicit server names to configurations')
    # The common list is checked as a pool of its own after the roles, also where every role has a list: the
    # paper command and the finalize pipeline take their writing model from its first entry
    # (command_sessions.Sessions). `roles` has no key `models`, which is refused above as an unknown setting,
    # so the last turn of the loop takes `models` itself.
    for role in (*ROLES, 'models'):
        pool = value['roles'].get(role, value['models'])
        if not isinstance(pool, list) or not pool:
            raise ValueError(f'{role} needs an ordered nonempty model list')
        for choice in pool:
            if not isinstance(choice, dict) or set(choice) != {'model', 'effort'}:
                raise ValueError(f'{role} model entries need exactly "model" and "effort"; got: {choice!r}')
            provider = provider_for_model(choice['model'])
            if not isinstance(value['cli'][provider], str):
                raise ValueError(f'cli.{provider} must be an executable path or name')
            build_command(value['cli'][provider], choice['model'], choice['effort'], Path.cwd())
    # The examiners of an adversarial examination; an empty list leaves the session's own model alone.
    if not isinstance(value['adversarial_models'], list):
        raise ValueError('adversarial_models must be an ordered list of models, possibly empty')
    for choice in value['adversarial_models']:
        if not isinstance(choice, dict) or set(choice) != {'model', 'effort'}:
            raise ValueError(f'adversarial_models entries need exactly "model" and "effort"; got: {choice!r}')
        provider = provider_for_model(choice['model'])
        if not isinstance(value['cli'][provider], str):
            raise ValueError(f'cli.{provider} must be an executable path or name')
        build_command(value['cli'][provider], choice['model'], choice['effort'], Path.cwd())
    lean = value['lean']
    if not isinstance(lean['cache_epoch'], str) or not lean['cache_epoch'].strip():
        raise ValueError('lean.cache_epoch must be nonempty text')
    for key in ('command', 'version_command'):
        if not isinstance(lean[key], list) or not lean[key] or not all(isinstance(x, str) and x.strip() for x in lean[key]):
            raise ValueError(f'lean.{key} must be a nonempty command array')
    if lean['cwd'] is not None and not (isinstance(lean['cwd'], str) and Path(lean['cwd']).is_absolute()):
        raise ValueError('lean.cwd must be absolute or null')
    if not isinstance(lean['env'], dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in lean['env'].items()):
        raise ValueError('lean.env must map strings to strings')
    if lean['shared_broker'] is not None and not (
            isinstance(lean['shared_broker'], str) and Path(lean['shared_broker']).is_absolute()
            and (Path(lean['shared_broker']) / 'instances').is_dir()):  # lean_broker.SharedPaths
        raise ValueError('lean.shared_broker must be null or the absolute path of the folder of a shared Lean '
                         'broker, which `lean_broker.py shared start` makes')
    check_resources(lean, 'lean.')
    if lean['priority'] not in ('normal', 'below_normal', 'idle'):
        raise ValueError('unknown Lean priority')
    if not isinstance(lean['allowed_axioms'], list) or not all(isinstance(x, str) and x for x in lean['allowed_axioms']):
        raise ValueError('allowed_axioms must be a string list')
    if 'sorryAx' in lean['allowed_axioms']:
        raise ValueError('sorryAx cannot be allowed')
    return value


def load_settings(instance):
    return validate(read_json(Path(instance) / 'settings.json'))


def allowed_axioms(instance):
    """`lean.allowed_axioms` as settings.json of an instance holds it, and the default where the file leaves the
    key, or the whole of `lean`, out.

    The commands that read the research, `prepare` and `verify` take the list from the file as it stands
    (knowledge.new_model, canon_tool.build_candidate), also while it holds an edit that validate refuses, so
    they do not read it through load_settings. An omitted setting has its default for them as it has for the
    runner (validate, reference/operations.md)."""
    return read_json(Path(instance) / 'settings.json').get('lean', {}).get('allowed_axioms', list(AXIOMS))
