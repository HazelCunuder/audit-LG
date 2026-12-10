"""Limite de parties par IP (SEC-02) derrière le proxy de Render.

En production, Daphne est lancé sans `--proxy-headers` (render.yaml) : REMOTE_ADDR
est l'adresse du proxy de Render pour TOUS les visiteurs. La limite « 3 parties
par IP et par heure » devient alors « 3 parties par heure pour tout le site », et
un seul visiteur peut bloquer le service une heure (faille trouvée le 2026-12-09).

Ajouter `--proxy-headers` ne suffit pas : Daphne retient alors la PREMIÈRE adresse
de X-Forwarded-For, que le client écrit lui-même. L'adresse fiable est la dernière,
ajoutée par le proxy.

Hypothèse à confirmer avec la documentation de Render : son proxy ajoute l'adresse
réelle du client à la fin de X-Forwarded-For. Les tests marqués expectedFailure
décrivent le comportement attendu ; retirer le décorateur avec la correction.
"""
import pathlib
import unittest

from django.conf import settings
from django.test import Client, SimpleTestCase, override_settings

from game.session import session, start_limiter

FAST = dict(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=30, DEBATE_DURATION_S=5)
WOLF = {"pseudo": "Alice", "role": "loup"}
RENDER_PROXY = "10.201.7.3"  # adresse interne du répartiteur, vue par Daphne pour tout le monde


@override_settings(**FAST, MAX_GAMES_PER_IP_PER_HOUR=3)
class ClientIpBehindProxyTests(SimpleTestCase):
    def setUp(self):
        session.abandon()
        session.reset()
        start_limiter.clear()

    def tearDown(self):
        session.abandon()
        start_limiter.clear()

    def _start(self, forwarded_for=None, remote=RENDER_PROXY):
        headers = {"REMOTE_ADDR": remote}
        if forwarded_for is not None:
            headers["HTTP_X_FORWARDED_FOR"] = forwarded_for
        resp = Client(**headers).post("/nouvelle-partie/", WOLF)
        session.abandon()  # la partie est finie : le serveur est libre pour le suivant
        return resp["Location"]

    @unittest.expectedFailure  # FAILLE NON CORRIGÉE : tous les visiteurs partagent l'IP du proxy
    def test_distinct_visitors_behind_the_proxy_have_their_own_quota(self):
        for n in range(4):
            self.assertEqual(self._start(f"198.51.100.{n}"), "/jouer/", f"visiteur {n}")

    @unittest.expectedFailure  # FAILLE NON CORRIGÉE : même cause
    def test_one_visitor_exhausting_their_quota_does_not_block_the_others(self):
        for _ in range(3):
            self._start("198.51.100.66")
        self.assertIn("erreur=limite", self._start("198.51.100.66"))
        self.assertEqual(self._start("203.0.113.5"), "/jouer/")

    def test_a_forged_forwarded_address_does_not_bypass_the_limit(self):
        # Le visiteur 198.51.100.66 ajoute de fausses adresses en tête de l'en-tête ;
        # le proxy ajoute la vraie à la fin. Il doit rester limité à 3 parties.
        results = [self._start(f"192.0.2.{n}, 198.51.100.66") for n in range(4)]
        self.assertEqual(results[:3], ["/jouer/"] * 3)
        self.assertIn("erreur=limite", results[3])

    def test_direct_connection_without_proxy_uses_the_socket_address(self):
        # En local (pas de proxy, pas d'en-tête), la limite reste par adresse de connexion.
        for _ in range(3):
            self._start(remote="127.0.0.9")
        self.assertIn("erreur=limite", self._start(remote="127.0.0.9"))
        self.assertEqual(self._start(remote="127.0.0.10"), "/jouer/")


class DeploymentCommandTests(SimpleTestCase):
    def test_daphne_does_not_trust_the_first_forwarded_address(self):
        # Avec --proxy-headers, Daphne remplace REMOTE_ADDR par la première adresse de
        # X-Forwarded-For, choisie par le client : la limite par IP serait contournable.
        render = (pathlib.Path(settings.BASE_DIR) / "render.yaml").read_text()
        start = next(line for line in render.splitlines() if "startCommand" in line)
        self.assertIn("daphne", start)
        self.assertNotIn("--proxy-headers", start)
