import os
from unittest import mock

from django.test import SimpleTestCase

from config.settings import env_int


class EnvIntTests(SimpleTestCase):
    """COUT-01 : une valeur de configuration invalide ne doit pas empêcher les parties
    de démarrer ; on revient à la valeur par défaut avec un avertissement."""

    def _read(self, value, minimum=0):
        env = {} if value is None else {"X_TEST_INT": value}
        with mock.patch.dict(os.environ, env, clear=False):
            if value is None:
                os.environ.pop("X_TEST_INT", None)
            return env_int("X_TEST_INT", 150_000, minimum)

    def test_absent_or_empty_gives_the_default(self):
        self.assertEqual(self._read(None), 150_000)
        self.assertEqual(self._read("  "), 150_000)

    def test_valid_values_are_used(self):
        self.assertEqual(self._read("90000"), 90_000)
        self.assertEqual(self._read("0"), 0)

    def test_invalid_values_fall_back_with_a_warning(self):
        for raw in ("abc", "1e5", "12.5", "-3"):
            with self.subTest(raw=raw), self.assertLogs("config", level="WARNING"):
                self.assertEqual(self._read(raw), 150_000)


class SettingsTypoTests(SimpleTestCase):
    """QUAL-27 : une faute de frappe dans une durée (« 75s », « 2,5 »)
    empêchait le site de démarrer (ValueError à l'import des réglages)."""

    def _start(self, **env):
        import subprocess
        import sys

        code = ("import django; django.setup(); from django.conf import settings as s; "
                "print(s.HUMAN_TIMEOUT_S, s.DEBATE_DURATION_S, s.IDLE_ABANDON_S, s.PHASE_PAUSE_S, s.MINIMUM_AGE)")
        full_env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings_test", **env}
        return subprocess.run([sys.executable, "-c", code], env=full_env, capture_output=True, text=True)

    def test_typos_fall_back_to_the_defaults_instead_of_crashing(self):
        result = self._start(HUMAN_TIMEOUT_S="75s", DEBATE_DURATION_S="trois minutes", IDLE_ABANDON_S="2,5",
                             PHASE_PAUSE_S="-1", MINIMUM_AGE="quinze")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.split()[-5:], ["75", "180", "30.0", "2.5", "15"])
        self.assertIn("HUMAN_TIMEOUT_S='75s' invalide", result.stdout + result.stderr)

    def test_valid_decimal_durations_are_used(self):
        result = self._start(IDLE_ABANDON_S="12.5", PHASE_PAUSE_S="0")
        self.assertEqual(result.stdout.split()[-3:-1], ["12.5", "0.0"])
