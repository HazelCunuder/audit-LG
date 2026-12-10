"""Lecture à chaud du coupe-circuit des appels IA (COUT-04).

Le réglage est relu au plus toutes les CACHE_S secondes : basculer la case dans
l'admin coupe les appels en quelques secondes, sans redéployer. Si la base est
injoignable, les appels restent autorisés (le jeu ne doit pas dépendre du suivi
des coûts) et l'erreur est journalisée.

Second levier, sans base (QUAL-28) : la variable d'environnement
AI_CALLS_ENABLED=0 coupe les appels quel que soit l'état de la base. La base
gratuite de Render expire après 30 jours ; sans ce levier, l'exploitant n'avait
alors plus aucun moyen d'arrêter la dépense d'IA.
"""

from __future__ import annotations

import logging
import threading
import time

from django.db import close_old_connections

logger = logging.getLogger(__name__)
CACHE_S = 5.0

_lock = threading.Lock()
_cache: dict = {"value": True, "read_at": float("-inf")}


def ai_calls_enabled(now=time.monotonic) -> bool:
    from django.conf import settings

    if not settings.AI_CALLS_ENABLED:
        return False
    with _lock:
        if now() - _cache["read_at"] < CACHE_S:
            return _cache["value"]
        try:
            from monitoring.models import AISwitch

            close_old_connections()  # appelé depuis le thread de jeu, hors requête
            switch = AISwitch.objects.filter(pk=1).first()
            value = switch.ai_enabled if switch else True
        except Exception:
            logger.exception("Coupe-circuit IA illisible : appels IA laissés autorisés")
            value = True
        _cache.update(value=value, read_at=now())
        return value


def reset_cache() -> None:
    """Oublie la dernière lecture (tests, ou juste après une modification)."""
    with _lock:
        _cache.update(value=True, read_at=float("-inf"))
