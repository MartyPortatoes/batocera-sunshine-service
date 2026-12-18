import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SERVICE = Path(__file__).resolve().parents[1] / 'sunshine'


class SecurityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(os.environ, SUNSHINE_SERVICE_ROOT=tmp.name,
                        SUNSHINE_PIDFILE=str(self.root / 'pid'))
        self.config = self.root / 'configs/sunshine-service.conf'
        self.config.parent.mkdir(mode=0o700)
        self.config.touch(mode=0o600)
        self.libs = self.root / 'extra-libs'
        self.libs.mkdir(mode=0o700)
        self.log = self.root / 'logs/sunshine.log'
        self.log.parent.mkdir(mode=0o700)
        self.image = self.root / 'bin/sunshine-service-current'
        self.image.parent.mkdir(mode=0o700)
        self.image.write_text('#!/bin/sh\nprintenv LD_LIBRARY_PATH\nexec sleep 20\n')
        self.image.chmod(0o700)
        self.addCleanup(self.call, 'stop')

    def call(self, action='check'):
        return subprocess.run([str(SERVICE), action], env=self.env, capture_output=True,
                              text=True, timeout=15)

    def test_literal_configuration(self):
        self.config.write_text('SUNSHINE_DISPLAY=$(touch "$ROOT/marker")\n')
        self.assertNotEqual(self.call('start').returncode, 0)
        self.assertFalse((self.root / 'marker').exists())
        self.config.write_text('PATH=/bin\n')
        self.assertNotEqual(self.call().returncode, 0)

    def test_private_configuration(self):
        self.config.chmod(0o644)
        self.assertNotEqual(self.call().returncode, 0)
        self.config.unlink()
        self.config.symlink_to(self.image)
        self.assertNotEqual(self.call().returncode, 0)

    def test_library_permissions_and_links(self):
        self.libs.chmod(0o777)
        self.assertNotEqual(self.call().returncode, 0)
        self.libs.chmod(0o755)
        lib = self.libs / 'libtest.so'
        lib.touch()
        lib.chmod(0o666)
        self.assertNotEqual(self.call().returncode, 0)
        lib.unlink()
        lib.symlink_to(self.image)
        self.assertNotEqual(self.call().returncode, 0)
        self.env['SUNSHINE_LIBRARY_PATH'] = str(self.libs) + ':/tmp'
        self.assertNotEqual(self.call().returncode, 0)

    def test_log_links_and_directory(self):
        target = self.root / 'target'
        target.write_text('untouched')
        target.chmod(0o600)
        self.log.symlink_to(target)
        for action in ('diagnose', 'start'):
            self.assertNotEqual(self.call(action).returncode, 0)
        self.assertEqual(target.read_text(), 'untouched')
        self.log.unlink()
        os.link(target, self.log)
        self.assertNotEqual(self.call().returncode, 0)
        self.log.unlink()
        self.log.parent.chmod(0o777)
        self.assertNotEqual(self.call().returncode, 0)

    def test_clean_library_path_and_private_log(self):
        self.env['LD_LIBRARY_PATH'] = '/tmp/unused'
        result = self.call('start')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log.read_text().strip(), str(self.libs))
        self.assertEqual(self.log.stat().st_mode & 0o777, 0o600)
