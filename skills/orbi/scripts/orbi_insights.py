"""User systemd launcher for scheduled Orbi Insights. No delivery ticks."""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


ORBI = Path(__file__).absolute().parents[1] / 'bin/orbi'
RUNTIME = Path('/run/user') / str(os.getuid())
MINIMUM = {'core': 1000, 'graphql': 1000}
RESET_MARGIN = 30
MAX_ATTEMPTS = 3


@contextlib.contextmanager
def slot():
    """One common pair of locks across deployments, including missed runs at login."""
    for index in range(2):
        path = RUNTIME / f'kit-orbi-insights-{index}.lock'
        with os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), 'r+') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                continue
            yield True
            return
    yield False


def quota_delay():
    result = subprocess.run(['gh', 'api', 'rate_limit'], capture_output=True, timeout=30, check=True)
    resources = json.loads(result.stdout)['resources']
    now = time.time()
    delay = 0
    for name, reserve in MINIMUM.items():
        resource = resources[name]
        limit, remaining, reset = (resource[k] for k in ('limit', 'remaining', 'reset'))
        if (any(type(n) is not int for n in (limit, remaining, reset))
                or not 0 <= remaining <= limit or limit <= 0 or not 0 < reset <= now + 86400):
            raise ValueError('invalid GitHub quota')
        if remaining < min(reserve, limit):
            delay = max(delay, max(0, reset - now) + RESET_MARGIN)
    return delay


def run_report():
    # Only retry a terminal primary-limit refusal. Earlier warnings can be
    # recoverable, and a successful report may already have published issues.
    reset = None
    with subprocess.Popen([str(ORBI), 'insights'], stderr=subprocess.PIPE) as child:
        for line in child.stderr:
            sys.stderr.buffer.write(line)
            sys.stderr.buffer.flush()
            if line.startswith(b'insights_failed '):
                continue
            match = re.match(rb'^WARNING (?:\[[^]]+\] )?github_rate_limited .* reset=(\d{1,12}|None)\b', line)
            reset = (0 if match[1] == b'None' else int(match[1])) if match else None
        return child.wait(), reset


def main():
    attempts = failures = 0
    deadline = time.monotonic() + 24 * 3600
    while time.monotonic() < deadline:
        delay = 30
        with slot() as acquired:
            if acquired:
                try:
                    delay = quota_delay()
                except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
                    failures += 1
                    print('Insights quota unavailable, report held', file=sys.stderr)
                    if failures >= 5:
                        return 1
                    delay = 60 * failures
                else:
                    failures = 0
                    if not delay:
                        attempts += 1
                        status, reset = run_report()
                        if status != 1 or reset is None or attempts >= MAX_ATTEMPTS:
                            return status
                        # Recheck both budgets after releasing the slot.
                        delay = max(0, reset - time.time()) + RESET_MARGIN
                    print(f'Insights deferred for GitHub quota, recheck in {delay:.0f}s', file=sys.stderr)
        time.sleep(min(delay, max(0, deadline - time.monotonic())))
    print('Insights wait exceeded one day', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
