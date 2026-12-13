"""launch.quiet_logs: notices from the graphics stack that need nothing done stay out of a terminal,
and every other message still shows."""
import importlib.util
import os
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import launch

SRC = Path(__file__).resolve().parents[2] / 'src'
HAVE_GI = importlib.util.find_spec('gi') is not None


class QuietTests(unittest.TestCase):
    def test_only_the_listed_gdk_warnings_are_quiet(self):
        self.assertTrue(launch.quiet('Gdk', 'Duplicate call to gdk_frame_timings_presented() with different '
                                            'values: presentation time is 8.333ms off from expected'))
        self.assertTrue(launch.quiet('Gdk', 'gdk_frame_timings_presented() called on discarded frame.'))
        self.assertFalse(launch.quiet('Gtk', 'gdk_frame_timings_presented() called on discarded frame.'))
        self.assertFalse(launch.quiet('Gdk', 'Something else went wrong'))
        self.assertFalse(launch.quiet('Gtk', 'Unable to connect to the accessibility bus'))

    def run_logging(self, env):
        """A process that sets up quiet_logs as NowCaption does, then logs as GDK and GTK would."""
        script = textwrap.dedent('''
            import os, sys
            from nowcaption import launch
            launch.quiet_logs()
            print('MESA', os.environ.get('MESA_VK_IGNORE_CONFORMANCE_WARNING'))
            from gi.repository import GLib
            def log(domain, level, text):
                GLib.log_variant(domain, level, GLib.Variant('a{sv}', {'MESSAGE': GLib.Variant('s', text)}))
            log('Gdk', GLib.LogLevelFlags.LEVEL_WARNING, 'gdk_frame_timings_presented() called on discarded frame.')
            log('Gdk', GLib.LogLevelFlags.LEVEL_WARNING, 'Duplicate call to gdk_frame_timings_presented() with '
                'different values: presentation time is 8.333ms off from expected')
            log('Gdk', GLib.LogLevelFlags.LEVEL_WARNING, 'A Gdk warning that matters')
            log('Gtk', GLib.LogLevelFlags.LEVEL_CRITICAL, 'A Gtk critical that matters')
        ''')
        env = dict({k: v for k, v in os.environ.items()
                    if k not in ('NOWCAPTION_DEBUG', 'MESA_VK_IGNORE_CONFORMANCE_WARNING', 'G_DEBUG')},
                   PYTHONPATH=str(SRC), **env)
        return subprocess.run([sys.executable, '-c', script], env=env, capture_output=True, text=True, timeout=60)

    @unittest.skipUnless(HAVE_GI, 'PyGObject logs the messages')
    def test_the_listed_warnings_are_left_out_and_the_rest_still_shows(self):
        out = self.run_logging({})
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('MESA 1', out.stdout)
        self.assertNotIn('gdk_frame_timings_presented', out.stderr)
        self.assertIn('A Gdk warning that matters', out.stderr)
        self.assertIn('A Gtk critical that matters', out.stderr)

    @unittest.skipUnless(HAVE_GI, 'PyGObject logs the messages')
    def test_nowcaption_debug_keeps_everything(self):
        out = self.run_logging({'NOWCAPTION_DEBUG': '1'})
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('MESA None', out.stdout)
        self.assertEqual(out.stderr.count('gdk_frame_timings_presented'), 2)
        self.assertIn('A Gdk warning that matters', out.stderr)

    @unittest.skipUnless(HAVE_GI, 'PyGObject logs the messages')
    def test_a_mesa_setting_of_the_users_own_is_kept(self):
        out = self.run_logging({'MESA_VK_IGNORE_CONFORMANCE_WARNING': '0'})
        self.assertIn('MESA 0', out.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
