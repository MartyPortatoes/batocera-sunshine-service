import contextlib
import hashlib
import io
import json
import os
import platform
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_update import updater


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bin = self.root / 'bin'
        self.current = self.bin / 'sunshine-service-current'
        env = patch.dict(os.environ, SUNSHINE_SERVICE_ROOT=temp.name)
        env.start()
        self.addCleanup(env.stop)
        machine = patch.object(updater.platform, 'machine', return_value='x86_64')
        machine.start()
        self.addCleanup(machine.stop)

    def release(self, version, payload, *args):
        asset = {'name': 'sunshine.AppImage', 'size': len(payload),
                 'digest': 'sha256:' + hashlib.sha256(payload).hexdigest(),
                 'browser_download_url': 'https://github.com/LizardByte/Sunshine/releases/download/v'
                                         + version + '/sunshine.AppImage'}
        metadata = json.dumps({'tag_name': 'v' + version, 'assets': [asset]}).encode()
        responses = [io.BytesIO(metadata), io.BytesIO(payload)]
        output = io.StringIO()
        with patch('urllib.request.urlopen', side_effect=responses), contextlib.redirect_stdout(output):
            self.assertEqual(updater.main(list(args)), 0)
        return output.getvalue()

    def test_download_only_preserves_selected_legacy_asset_and_original(self):
        self.bin.mkdir()
        original = self.bin / 'sunshine.AppImage'
        original.write_bytes(b'original')
        self.release('1.0', b'first', '--activate')
        self.release('2.0', b'second')
        self.release('1.0', b'republished')
        self.assertEqual(self.current.read_bytes(), b'first')
        self.assertEqual(original.read_bytes(), b'original')
        self.assertIn('1.0', self.current.resolve().name)

    def test_cached_image_verification_uses_bounded_memory(self):
        import tracemalloc
        payload = b'a' * (8 * 1024 * 1024)
        self.release('1.0', payload, '--activate')
        tracemalloc.start()
        try:
            self.release('1.0', payload)
            self.assertLess(tracemalloc.get_traced_memory()[1], len(payload) // 2)
        finally:
            tracemalloc.stop()

    def test_failed_restart_recovers_and_still_reports_failure(self):
        self.release('1.0', b'working', '--activate')
        service = self.root / 'services/sunshine'
        service.parent.mkdir()
        service.write_text("""#!/bin/sh
cd "$SUNSHINE_SERVICE_ROOT" || exit 1
test "$1" = restart || exit 2
test "$(cat bin/sunshine-service-current)" = working || exit 3
touch recovered
""")
        service.chmod(0o755)
        with self.assertRaises(subprocess.CalledProcessError):
            self.release('2.0', b'broken', '--activate', '--restart')
        self.assertEqual(self.current.read_bytes(), b'working')
        self.assertTrue((self.root / 'recovered').exists())

    def test_rollback_offline_checks_integrity_and_can_switch_back(self):
        self.release('1.0', b'first', '--activate')
        first = self.current.resolve()
        self.release('2.0', b'second', '--activate')
        self.release('2.0', b'second', '--activate')
        with patch('urllib.request.urlopen', side_effect=AssertionError('network used')):
            first.write_bytes(b'altered')
            with self.assertRaises(ValueError):
                updater.main(['--rollback'])
            self.assertEqual(self.current.read_bytes(), b'second')
            first.write_bytes(b'first')
            self.assertEqual(updater.main(['--rollback']), 0)
            self.assertEqual(self.current.read_bytes(), b'first')
            self.assertEqual(updater.main(['--rollback']), 0)
            self.assertEqual(self.current.read_bytes(), b'second')

    @unittest.skipUnless(platform.system() == 'Linux', 'Requires the Linux service')
    def test_diagnose_offline_respects_service_configuration(self):
        service = self.root / 'services/sunshine'
        service.parent.mkdir()
        service.symlink_to(Path(__file__).resolve().parents[1] / 'sunshine')
        config = self.root / 'configs/sunshine-service.conf'
        config.parent.mkdir(mode=0o700)
        config.write_text('SUNSHINE_DISPLAY=:551.0\nSUNSHINE_LOGFILE="$ROOT/probe.log"\n')
        (self.root / 'probe.log').write_text('private line\nFound H.264 encoder: h264_nvenc\n')
        config.chmod(0o600)
        (self.root / 'probe.log').chmod(0o600)
        result = subprocess.run([str(service), 'diagnose'],
                                capture_output=True, text=True)
        self.assertIn(':551.0', result.stdout)
        self.assertIn('H.264', result.stdout)
        self.assertIn('/dev/uhid', result.stdout)
        self.assertIn('/dev/uinput', result.stdout)
        self.assertNotIn('private line', result.stdout)
        with patch('urllib.request.urlopen', side_effect=AssertionError('network used')):
            self.assertEqual(updater.main(['--diagnose']), result.returncode)
        self.assertFalse(self.bin.exists())

    def test_notify_is_quiet_unless_newer_and_never_installs(self):
        self.release('1.9', b'first', '--activate')
        before = set(self.bin.iterdir())
        self.assertEqual(self.release('1.9', b'first', '--notify'), '')
        self.assertEqual(self.release('1.8', b'older', '--notify'), '')
        self.assertIn('1.10', self.release('1.10', b'newer', '--notify'))
        self.assertEqual(self.current.read_bytes(), b'first')
        self.assertEqual(set(self.bin.iterdir()), before)

    @unittest.skipUnless(platform.system() == 'Linux' and shutil.which('setsid') and shutil.which('flock'),
                         'Requires Linux process groups')
    def test_restart_after_separate_activation_restores_running_service(self):
        service = self.root / 'services/sunshine'
        service.parent.mkdir()
        service.symlink_to(Path(__file__).resolve().parents[1] / 'sunshine')
        pidfile = self.root / 'service.pid'
        good = b'#!/bin/sh\nexec sleep 30\n'
        broken = b'#!/bin/sh\nexit 1\n'
        with patch.dict(os.environ, SUNSHINE_PIDFILE=str(pidfile)):
            try:
                self.release('1.0', good, '--activate', '--restart')
                self.release('2.0', broken, '--activate')
                with self.assertRaises(subprocess.CalledProcessError):
                    self.release('2.0', broken, '--activate', '--restart')
                self.assertEqual(self.current.read_bytes(), good)
                subprocess.run([str(service), 'status'], check=True, timeout=5)
            finally:
                subprocess.run([str(service), 'stop'], check=True, timeout=15)

    def test_download_only_never_repairs_active_image_in_place(self):
        self.release('1.0', b'first', '--activate')
        self.current.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.release('1.0', b'first')
        self.assertEqual(self.current.read_bytes(), b'changed')

    def test_failed_first_restart_leaves_no_selection(self):
        with self.assertRaises(FileNotFoundError):
            self.release('1.0', b'first', '--activate', '--restart')
        self.assertFalse(self.current.is_symlink())
        with self.assertRaisesRegex(ValueError, 'No previous'):
            updater.main(['--rollback'])

    def test_failed_recovery_keeps_previous_selection_and_reports_both_failures(self):
        self.release('1.0', b'first', '--activate')
        with self.assertRaisesRegex(ValueError, 'also failed to restart'):
            self.release('2.0', b'second', '--activate', '--restart')
        self.assertEqual(self.current.read_bytes(), b'first')

    def test_invalid_mode_combinations_do_not_contact_github_or_install(self):
        cases = [['--check', '--activate'], ['--notify', '--restart'],
                 ['--diagnose', '--activate'], ['1.0', '--rollback'], ['--restart']]
        with patch('urllib.request.urlopen', side_effect=AssertionError('network used')):
            for args in cases:
                with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as exc:
                        updater.main(args)
                    self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.bin.exists())
