"""Lecture à chaud du coupe-circuit des appels IA (COUT-04).

Le réglage est relu au plus toutes les CACHE_S secondes : basculer la case dans
l'admin coupe les appels en quelques secondes, sans redéployer. Si la base est
injoignable, les appels restent autorisés (le jeu ne doit pas dépendre du suivi
des coûts) et l'erreur est journalisée.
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
