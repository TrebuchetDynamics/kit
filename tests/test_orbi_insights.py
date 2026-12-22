"""Offline checks for the scheduled Insights launcher and its systemd binding."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/orbi/scripts'))
try:
    import orbi_control as control
    import orbi_insights as insights
finally:
    sys.path.pop(0)


class InsightsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.enterContext(mock.patch.object(insights, 'RUNTIME', self.home))

    def test_two_slots_and_release(self):
        with insights.slot() as first, insights.slot() as second:
            self.assertTrue(first and second)
            with insights.slot() as third:
                self.assertFalse(third)
        with insights.slot() as fourth:
            self.assertTrue(fourth)

    def test_low_quota_waits_outside_slots_and_rechecks_after_later_reset(self):
        def response(core, graphql):
            resources = {name: dict(remaining=n, limit=5000, reset=reset)
                         for name, n, reset in [('core', core, 1300), ('graphql', graphql, 1700)]}
            return subprocess.CompletedProcess([], 0, stdout=json.dumps({'resources': resources}))

        def check_free(delay):
            self.assertEqual(delay, 730)
            with insights.slot() as first, insights.slot() as second:
                self.assertTrue(first and second)

        with mock.patch.object(subprocess, 'run', side_effect=[response(0, 200), response(5000, 5000)]) as probe, \
                mock.patch.object(insights.time, 'time', return_value=1000), \
                mock.patch.object(insights.time, 'sleep', side_effect=check_free), \
                mock.patch.object(insights, 'run_report', return_value=(0, None)) as report:
            self.assertEqual(insights.main(), 0)
            self.assertEqual(probe.call_count, 2)
            report.assert_called_once()

    def test_unreadable_budget_fails_closed(self):
        with mock.patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, stdout='{}')), \
                mock.patch.object(insights.time, 'sleep'), mock.patch.object(insights, 'run_report') as report:
            self.assertEqual(insights.main(), 1)
            report.assert_not_called()

    def test_retry_only_after_terminal_limit(self):
        marker = 'WARNING [abcd1234] github_rate_limited command="gh issue view" status=None reset=1200 stderr="..."'
        executable = self.home / 'orbi'
        with mock.patch.object(insights, 'ORBI', executable), mock.patch.object(insights.sys, 'stderr', io.TextIOWrapper(io.BytesIO())):
            for detail, expected in [('', 1200), ('echo "ERROR other failure" >&2', None)]:
                executable.write_text(f'#!/bin/sh\necho \'{marker}\' >&2\n{detail}\necho insights_failed reason=test >&2\nexit 1\n')
                executable.chmod(0o700)
                self.assertEqual(insights.run_report(), (1, expected))
        with mock.patch.object(insights, 'quota_delay', return_value=0) as probe, \
                mock.patch.object(insights.time, 'time', return_value=1000), \
                mock.patch.object(insights.time, 'sleep') as sleep, \
                mock.patch.object(insights, 'run_report', side_effect=[(1, 1200), (0, None)]):
            self.assertEqual(insights.main(), 0)
            sleep.assert_called_once_with(230)
            self.assertEqual(probe.call_count, 2)

    def test_verified_dropins_only(self):
        ctx = control.Context(env={'HOME': str(self.home)})
        manager = control.FleetManager('user', ('--user',), os.getuid(), self.home)
        directory = control.user_unit_dir(ctx)
        prefix = 'orbi-example-insights@'
        wrapper = self.home / '.local/libexec/orbi-insights.py'
        wrapper.parent.mkdir(parents=True)
        wrapper.write_bytes(Path(insights.__file__).read_bytes())
        wrapper.chmod(0o600)
        for suffix, data in [('timer', b'[Timer]\nOnCalendar=\nOnCalendar=Mon *-*-* 04:30:00\n'),
                             ('service', control.INSIGHTS_SERVICE)]:
            name = prefix + '1.' + suffix
            template = directory / (prefix + '.' + suffix)
            path = directory / (template.name + '.d') / control.INSIGHTS_OVERRIDE
            path.parent.mkdir(parents=True)
            template.write_text('[Service]\nExecStart=%h/.local/bin/orbi insights\n')
            path.write_bytes(data)
            path.chmod(0o600)
            values = dict(FragmentPath=str(template), Type='oneshot', Unit=prefix + '1.service',
                          ExecStart=f'{{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I {wrapper} ; }}')
            args = ctx, manager, name, values, path
            self.assertTrue(control.fleet_insights_override(*args))
            path.write_bytes(data + b'Unit=other.service\n')
            with self.assertRaises(control.ControlError):
                control.fleet_insights_override(*args)
            path.write_bytes(data)
        wrapper.write_text('unreviewed')
        with self.assertRaises(control.ControlError):
            control.fleet_insights_override(*args)

    def test_calendar_must_target_the_deployments_insights_command(self):
        ctx = control.Context(env={'HOME': str(self.home)})
        manager = control.FleetManager('user', ('--user',), os.getuid(), self.home)
        directory = control.user_unit_dir(ctx)
        prefix = 'orbi-example-insights@'
        service, timer = prefix + '1.service', prefix + '1.timer'
        config = self.home / 'orbi.toml'
        config.write_text('source_repos=["example/repo"]\nunit_name="example"\n')
        template = directory / (prefix + '.timer')
        path = directory / (template.name + '.d') / control.INSIGHTS_OVERRIDE
        path.parent.mkdir(parents=True)
        path.write_bytes(b'[Timer]\nOnCalendar=\nOnCalendar=Mon *-*-* 01:15:00\n')
        template.write_text('[Timer]\nUnit=orbi-example-insights@%i.service\n[Install]\nWantedBy=timers.target\n')
        fragment = directory / (prefix + '.service')
        bootstrap = self.home / '.local/bin/orbi'
        common = dict(NeedDaemonReload='no', ActiveState='inactive', CanStart='yes', CanStop='yes',
                      LoadState='loaded', DynamicUser='no', UnitFileState='disabled')
        values = {
            service: dict(common, Id=service, Type='oneshot', KillMode='control-group', SendSIGKILL='yes',
                          WorkingDirectory=str(self.home), Environment=f'ORBI_CONFIG={config}',
                          FragmentPath=str(fragment), TriggeredBy=timer),
            timer: dict(common, Id=timer, Names=timer, Unit=service, Triggers=service,
                        FragmentPath=str(template), DropInPaths=str(path)),
        }
        self.enterContext(mock.patch.object(control, 'fleet_listing', return_value=set(values)))
        self.enterContext(mock.patch.object(control, 'fleet_jobs', return_value={}))
        self.enterContext(mock.patch.object(control, 'fleet_unit', side_effect=lambda c, m, n: values[n]))

        def inventory(command):
            fragment.write_text(f'[Service]\nEnvironment=ORBI_CONFIG={config}\nExecStart={command}\n')
            for file in (fragment, template, path):
                file.chmod(0o600)
            values[service]['ExecStart'] = f'{{ path={bootstrap} ; argv[]={command} ; }}'
            return control.fleet_inventory(ctx, [manager])[0]

        self.assertEqual(len(inventory(f'{bootstrap} insights')), 2)
        with self.assertRaisesRegex(control.ControlError, 'Insights calendar'):
            inventory(str(bootstrap))
        config.write_text('source_repos=["example/repo"]\nunit_name="other"\n')
        with self.assertRaisesRegex(control.ControlError, 'Insights calendar'):
            inventory(f'{bootstrap} insights')
        config.write_text('source_repos=["example/repo"]\nunit_name="example"\n')
        wrapper = self.home / '.local/libexec/orbi-insights.py'
        wrapper.parent.mkdir(parents=True)
        wrapper.write_bytes(Path(insights.__file__).read_bytes())
        wrapper.chmod(0o600)
        override = directory / (fragment.name + '.d') / control.INSIGHTS_OVERRIDE
        override.parent.mkdir()
        override.write_bytes(control.INSIGHTS_SERVICE)
        override.chmod(0o600)
        fragment.write_text(f'[Service]\nEnvironment=ORBI_CONFIG={config}\nExecStart=%h/.local/bin/orbi insights\n')
        values[service].update(DropInPaths=str(override),
                               ExecStart=f'{{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I {wrapper} ; }}')
        self.assertEqual(len(control.fleet_inventory(ctx, [manager])[0]), 2)
