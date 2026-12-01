"""Run the actual canary probe step against a stand-in agy."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
STEP = next(x for x in yaml.safe_load((ROOT / '.github/workflows/agy-canary.yml').read_text())
            ['jobs']['probe']['steps'] if x.get('id') == 'probe')['run'].replace('sleep 30', 'sleep 0')
DEFAULTS = (ROOT / '.github/workflows/agy-review.yml').read_text()

FAKE = r'''#!/bin/sh
case "$1" in
  models) echo "gemini-4-hydrogen-high"; exit 0 ;;
  --version) echo 9.9.9; exit 0 ;;
esac
case "$HOME" in
  */primary) mode="$PRIMARY" ;;
  *) mode="$FALLBACK" ;;
esac
case "$mode" in
  ok) printf '{"status":"SUCCESS","response":"ok"}' ;;
  quota) echo "Individual quota reached." >&2; exit 3 ;;
  junk) echo "not json"; exit 0 ;;
esac
'''


class Canary(unittest.TestCase):
    def run_probe(self, primary, fallback):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'home/.local/bin').mkdir(parents=True)
            (root / 'primary').mkdir()
            (root / 'fallback').mkdir()
            (root / '.github/workflows').mkdir(parents=True)
            (root / '.github/workflows/agy-review.yml').write_text(DEFAULTS)
            agy = root / 'home/.local/bin/agy'
            agy.write_text(FAKE)
            agy.chmod(0o755)
            out = root / 'out'
            out.write_text('')
            env = {'HOME': str(root / 'home'), 'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'INPUT_MODEL': '',
                   'INPUT_EFFORT': '', 'AGY_HOME_PRIMARY': str(root / 'primary'),
                   'AGY_HOME_FALLBACK': str(root / 'fallback'), 'GITHUB_OUTPUT': str(out),
                   'PRIMARY': primary, 'FALLBACK': fallback}
            done = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', STEP],
                                  cwd=root, env=env, capture_output=True, text=True, timeout=60)
            return done, out.read_text()

    def test_primary_answers(self):
        done, out = self.run_probe('ok', 'quota')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('state=ok', out)

    def test_exhausted_primary_falls_through_to_fallback(self):
        done, out = self.run_probe('quota', 'ok')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('state=ok', out)
        self.assertIn('answered on fallback', out)

    def test_both_failing_is_reported_not_aborted(self):
        for primary, fallback in (('quota', 'quota'), ('junk', 'quota'), ('junk', 'junk')):
            with self.subTest(primary=primary, fallback=fallback):
                done, out = self.run_probe(primary, fallback)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn('state=run-failed', out)
                self.assertIn('primary:', out)
                self.assertIn('fallback:', out)


if __name__ == '__main__':
    unittest.main()
