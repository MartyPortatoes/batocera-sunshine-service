import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(platform.system() == 'Linux' and shutil.which('setsid') and shutil.which('flock'),
                     'Process-group tests require Linux, setsid and flock')
class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'bin').mkdir()
        fake = self.root / 'bin/sunshine-service-current'
        fake.write_text('#!/usr/bin/env python3\nimport time\nwhile True: time.sleep(0.1)\n')
        fake.chmod(0o755)
        self.pidfile = self.root / 'sunshine.pid'
        self.env = dict(os.environ, SUNSHINE_SERVICE_ROOT=str(self.root), SUNSHINE_PIDFILE=str(self.pidfile))

    def tearDown(self):
        self.call('stop', check=False)
        self.temp.cleanup()

    def call(self, action, check=True):
        return subprocess.run(['bash', str(ROOT / 'sunshine'), action], env=self.env,
                              check=check, capture_output=True, text=True, timeout=20)

    def test_offline_start_idempotence_status_and_stop(self):
        self.assertEqual(self.call('status', check=False).returncode, 1)
        self.call('start')
        first = self.pidfile.read_text()
        self.call('start')
        self.assertEqual(self.pidfile.read_text(), first)
        self.call('status')
        self.call('stop')
        self.assertEqual(self.call('status', check=False).returncode, 1)

    def test_stale_pid_does_not_kill_an_unrelated_process(self):
        other = subprocess.Popen(['sleep', '60'])
        try:
            self.pidfile.write_text(f'{other.pid} 0\n')
            self.call('stop')
            self.assertIsNone(other.poll())
        finally:
            other.terminate()
            other.wait()

    def test_restart_preserves_existing_log(self):
        (self.root / 'logs').mkdir(mode=0o700)
        log = self.root / 'logs/sunshine.log'
        log.write_text('previous startup\n')
        log.chmod(0o600)
        self.call('start')
        old = self.pidfile.read_text()
        self.call('restart')
        self.assertNotEqual(self.pidfile.read_text(), old)
        self.assertIn('previous startup', log.read_text())

    def test_stop_waits_for_child_after_leader_exits(self):
        fake = self.root / 'bin/sunshine-service-current'
        fake.write_text("""#!/usr/bin/env python3
import os, signal, time
from pathlib import Path
def shutdown(*args):
    time.sleep(0.6)
    Path(os.environ['HOME'], 'child-stopped').touch()
    raise SystemExit
if os.fork() == 0:
    signal.signal(signal.SIGTERM, shutdown)
time.sleep(12)
""")
        self.call('start')
        self.call('stop')
        self.assertTrue((self.root / 'child-stopped').exists())

    def test_pid_write_failure_does_not_leave_process_running(self):
        # File writes fail with EFBIG even under root. Directory creation still works.
        fake = self.root / 'bin/sunshine-service-current'
        fake.write_text('#!/bin/bash\nmkdir "$HOME/$$"\nexec sleep 15\n')
        result = subprocess.run(['bash', '-c', 'trap "" XFSZ; ulimit -f 0; exec bash "$1" start',
                                 'test', str(ROOT / 'sunshine')], env=self.env,
                                capture_output=True, timeout=8)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'Sunshine failed to start', result.stderr)
        for marker in self.root.iterdir():
            if marker.name.isdigit():
                pid = int(marker.name)
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    continue
                os.kill(pid, signal.SIGKILL)
                self.fail('Failed start left a live service')

    def test_rotation_only_at_start_above_limit(self):
        self.env['SUNSHINE_LOG_MAX_BYTES'] = '8'
        log = self.root / 'logs/sunshine.log'
        log.parent.mkdir(mode=0o700)
        log.write_text('old startup\n')
        log.chmod(0o600)
        self.call('start')
        archive = log.with_name('sunshine.log.1')
        self.assertEqual(archive.read_text(), 'old startup\n')
        log.write_text('new startup\n')
        log.chmod(0o600)
        self.call('start')
        self.assertEqual(log.read_text(), 'new startup\n')


if __name__ == '__main__': unittest.main()
