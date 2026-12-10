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
