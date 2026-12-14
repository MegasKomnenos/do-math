"""Supply defaults and validate settings for a research instance."""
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
# The default peer and reviewer use different models from each other and from the producers.
# A supplied roles map replaces this entire table. Roles omitted from that map use models.
ROLE_MODELS = {'attempt': MODELS, 'explore': MODELS, 'organizer': MODELS,
               'formalizer': [{'model': 'codex/gpt-6.2-sol', 'effort': 'xhigh'}],
               'peer': [{'model': 'claude/claude-opus-5-5', 'effort': 'xhigh'}],
               'review': [{'model': 'claude/claude-fable-5-2', 'effort': 'xhigh'}]}
# The examiners of a peer's or an organizer's output, tried in order before the session's own model (examine.py).
ADVERSARIAL_MODELS = [{'model': 'codex/gpt-6.2-sol', 'effort': 'xhigh'}]
AXIOMS = ['propext', 'Classical.choice', 'Quot.sound']


def literature_server():
    """Configure the repository's scholarly-mcp service for public sources.

    An explicit mcp_servers map replaces the default, even when empty.
    See operator/start.md for setup and access requirements."""
    home = Path(__file__).resolve().parents[4] / 'services' / 'scholarly-mcp'
    python = home / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    return {'command': python.as_posix(), 'args': [(home / 'server.py').as_posix(), '--public-only']}


@cache
def executable(name):
    """Return the executable path, or the name itself if the search fails.

    Cache the lookup for this process. The runner and the Lean broker can
    call validate on every pass while a settings edit remains invalid."""
    return shutil.which(name) or name


def defaults():
    return {'schema': 1, 'max_sessions': 4, 'explore_every': 1,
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
            # Claude is the primary reader for searches and blind descent tests. Search can
            # also use a Codex fallback for unread material (search.py). Within each search
            # directory, parallel limits concurrent readers and, separately, searches loading
            # the research into memory. Operator calls with --out use the specified directory.
            'search': {'model': 'claude/sonnet', 'effort': 'medium', 'parallel': 8},
            'lean': {**LEAN_DEFAULTS, 'command': ['lean'],
                     'version_command': ['lean', '--version'], 'cwd': None,
                     'env': {}, 'cache_epoch': 'initial', 'allowed_axioms': list(AXIOMS),
                     # The folder of a shared Lean broker, which schedules the compiles of this instance
                     # together with those of others; null gives the instance a broker of its own.
                     'shared_broker': None}}


def check_resources(values, prefix=''):
    """Validate the resource settings present in an instance or shared broker configuration.

    Use the caller's prefix to identify the setting in each diagnostic."""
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
        raise ValueError('The settings file must contain a schema 1 object. Omit "schema" or set it to 1. '
                         'The instance format has a separate version number.')
    sections = ('cli', 'lean', 'acceptance', 'search')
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
    if type(value['launch_interval']) is not int or value['launch_interval'] < 0:
        raise ValueError('Set launch_interval to a whole number of seconds, zero or greater.')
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
        raise ValueError(f"search.model must be a Claude model. Use claude/<model> in place of {search['model']!r}.")
    # Refuses an effort the Claude CLI does not take. The executable is asked for only where a light session
    # is run, so settings without a Claude CLI stay valid for an instance that searches nothing.
    build_command('claude', search['model'], search['effort'], Path.cwd())
    if type(search['parallel']) is not int or search['parallel'] < 1:
        raise ValueError('search.parallel must be a positive integer')
    if not isinstance(value['roles'], dict):
        raise ValueError('roles must be an object mapping role names to lists of models. Omit "roles" to keep '
                         'the default assignments. If you supply "roles", any role you leave out uses the '
                         'list in "models".')
    if not isinstance(value['mcp_servers'], dict) or not all(isinstance(k, str) and isinstance(v, dict) for k, v in value['mcp_servers'].items()):
        raise ValueError('mcp_servers must map each server name to a JSON object with its configuration.')
    # Paper and package sessions use the first entry of models as the default writer.
    # Validate that list even if every research role has an override. The unknown-key
    # check above ensures that the last iteration cannot pick up a role named models.
    for role in (*ROLES, 'models'):
        key = 'roles.' + role if role in value['roles'] else 'models'
        pool = value['roles'].get(role, value['models'])
        if not isinstance(pool, list) or not pool:
            raise ValueError(f'{key} must be a nonempty list of models in order of preference')
        for choice in pool:
            if not isinstance(choice, dict) or set(choice) != {'model', 'effort'}:
                raise ValueError(f'In {key}, model entries need exactly two fields, "model" and "effort". '
                                 f'Check the entry {choice!r}.')
            provider = provider_for_model(choice['model'])
            if not isinstance(value['cli'][provider], str):
                raise ValueError(f'cli.{provider} must be an executable path or name')
            build_command(value['cli'][provider], choice['model'], choice['effort'], Path.cwd())
    # The examiners of an adversarial examination; an empty list leaves the session's own model alone.
    if not isinstance(value['adversarial_models'], list):
        raise ValueError('adversarial_models must be a list of models in order of preference. The list can be empty.')
    for choice in value['adversarial_models']:
        if not isinstance(choice, dict) or set(choice) != {'model', 'effort'}:
            raise ValueError(f'In adversarial_models, each entry needs exactly two fields, "model" and "effort". '
                             f'Check the entry {choice!r}.')
        provider = provider_for_model(choice['model'])
        if not isinstance(value['cli'][provider], str):
            raise ValueError(f'cli.{provider} must be an executable path or name')
        build_command(value['cli'][provider], choice['model'], choice['effort'], Path.cwd())
    lean = value['lean']
    if not isinstance(lean['cache_epoch'], str) or not lean['cache_epoch'].strip():
        raise ValueError('lean.cache_epoch must be nonempty text')
    for key in ('command', 'version_command'):
        if not isinstance(lean[key], list) or not lean[key] or not all(isinstance(x, str) and x.strip() for x in lean[key]):
            raise ValueError(f'lean.{key} must be a nonempty command array. Give the executable name or path '
                             'first, followed by each argument as a separate string. No entry can be blank.')
    if lean['cwd'] is not None and not (isinstance(lean['cwd'], str) and Path(lean['cwd']).is_absolute()):
        raise ValueError('lean.cwd must be an absolute path or null.')
    if not isinstance(lean['env'], dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in lean['env'].items()):
        raise ValueError('lean.env must map strings to strings. Use a JSON object with environment variable '
                         'names as keys and text values in double quotes.')
    if lean['shared_broker'] is not None and not (
            isinstance(lean['shared_broker'], str) and Path(lean['shared_broker']).is_absolute()
            and (Path(lean['shared_broker']) / 'instances').is_dir()):  # lean_broker.SharedPaths
        raise ValueError('Check lean.shared_broker. For a shared broker, use the absolute path to the folder '
                         'created by `lean_broker.py shared start` and check that it contains instances/. '
                         'Set this field to null only if you intend to use a private broker.')
    check_resources(lean, 'lean.')
    if lean['priority'] not in ('normal', 'below_normal', 'idle'):
        raise ValueError('lean.priority must be "normal", "below_normal" or "idle"')
    if not isinstance(lean['allowed_axioms'], list) or not all(isinstance(x, str) and x for x in lean['allowed_axioms']):
        raise ValueError('lean.allowed_axioms must be a string list. Each entry must be a nonempty axiom name.')
    if 'sorryAx' in lean['allowed_axioms']:
        raise ValueError('sorryAx cannot be allowed')
    return value


def load_settings(instance):
    return validate(read_json(Path(instance) / 'settings.json'))


def allowed_axioms(instance):
    """Read the axiom list directly, defaulting to AXIOMS when the list is absent.

    Research views, prepare and verify can see an edit to settings.json that
    the runner rejected. They read this field without validating the
    rest of the file. See reference/operations.md for the consequences."""
    return read_json(Path(instance) / 'settings.json').get('lean', {}).get('allowed_axioms', list(AXIOMS))
