"""Resolve Kit's view of Orbi's repository policy without touching a deployment."""

DEFAULT_QUEUE = 'ai-ready'
READY_PRIORITIES = ('p0', 'bug')  # Ordered label scans before ordinary ready issues.
PLANNING = 'ai-planning'
ABSOLUTE_HOLDS = frozenset({'ai-paused', 'ai-needs-detail', 'owner-task'})
HOLDS = ABSOLUTE_HOLDS | {PLANNING}
ACTIVE = frozenset({'ai-in-progress', 'ai-pr-opened', 'ai-fix-needed', 'ai-awaiting-merge'})
TERMINAL = frozenset({'ai-merged', 'ai-epic', 'ai-blocked'})
SPECIAL = frozenset({'ai-release', 'ai-content-only', 'ai-ops-only'})
RESERVED = HOLDS | ACTIVE | TERMINAL | SPECIAL | {*READY_PRIORITIES, 'ai-human-review'}


def resolve(repo, read, host=None):
    """read(path) returns repository TOML, or None only on confirmed absence."""
    host = host or {}
    path = '.github/orbi.toml'
    entries = host.get('repositories', [])
    if not isinstance(entries, list) or not all(isinstance(item, dict) for item in entries):
        raise ValueError('invalid repositories configuration')
    for entry in entries:
        if str(entry.get('github', '')).casefold() == repo.casefold():
            path = entry.get('config_path') or path
            break
    if not isinstance(path, str) or path.startswith('/') or '..' in path.split('/') or any(c in path for c in '?#'):
        raise ValueError('invalid repository policy path')
    raw = read(path)
    policy = {}
    if raw is not None:
        import tomllib
        try:
            policy = tomllib.loads(raw)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f'{path}: invalid TOML') from exc
    result = {key: policy.get(key, host.get(key)) for key in ('active_milestone', 'base_branch')}
    result['dispatch_label'] = policy.get('dispatch_label', DEFAULT_QUEUE)
    for key, value in result.items():
        if value is None and key != 'dispatch_label':
            continue
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'{path}: {key} must be a non-empty string')
    if result['dispatch_label'].strip().casefold() in RESERVED:
        raise ValueError('dispatch_label conflicts with a reserved role')
    return result
