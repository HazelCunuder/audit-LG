"""Budget quotidien de jetons de tout le site (COUT-06).

Le budget de COUT-01 est propre à chaque partie. Les quotas gratuits des
fournisseurs, eux, sont partagés par tous les joueurs : une quinzaine de parties
par jour suffisent à les épuiser, et les suivantes se jouaient avec des IA
muettes, sans explication. Ici, les jetons des parties lancées depuis 24 heures
sont additionnés (tables `Game` et `RoundCost`) ; au-delà du budget, l'accueil
l'annonce et aucune nouvelle partie n'est lancée.

Fenêtre glissante de 24 heures plutôt que jour calendaire : elle reste prudente
quelle que soit l'heure de remise à zéro des quotas chez le fournisseur.

Les en-têtes `x-ratelimit-remaining-tokens` de Groq ne servent pas ici : ils
comptent les jetons par minute, pas par jour.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

logger = logging.getLogger(__name__)
WINDOW = timedelta(hours=24)
# L'accueil relit le budget au plus toutes les DISPLAY_CACHE_S secondes : sans cela,
# chaque visite interrogerait la base, et une base injoignable écrirait une erreur
# complète dans les journaux à chaque visite. Le lancement d'une partie relit
# toujours la base, pour ne jamais laisser partir une partie de trop.
DISPLAY_CACHE_S = 30.0

_lock = threading.Lock()
_display_cache: dict = {"value": False, "read_at": float("-inf")}


def tokens_used_last_24h(now=None) -> int:
    """Jetons consommés par les parties lancées dans les dernières 24 heures."""
    from monitoring.models import RoundCost

    since = (now or timezone.now()) - WINDOW
    total = RoundCost.objects.filter(game__started_at__gte=since).aggregate(total=Sum("total_tokens"))["total"]
    return total or 0


def daily_budget_reached(cached: bool = False, now=time.monotonic) -> bool:
    """Le budget quotidien d'IA est-il atteint ? Toujours faux avec l'IA scriptée.

    `cached` : pour l'affichage seulement, réutilise une lecture de moins de
    DISPLAY_CACHE_S secondes. Appelé depuis les vues : Django y gère la connexion.
    Si la base est illisible, les parties restent permises (le jeu ne doit pas
    dépendre du suivi des coûts, comme le coupe-circuit) et l'erreur est journalisée."""
    if settings.FAKE_AI:
        return False
    with _lock:
        if cached and now() - _display_cache["read_at"] < DISPLAY_CACHE_S:
            return _display_cache["value"]
        try:
            value = tokens_used_last_24h() >= settings.AI_DAILY_TOKEN_BUDGET
        except Exception:
            logger.exception("Budget quotidien d'IA illisible : nouvelles parties laissées autorisées")
            value = False
        _display_cache.update(value=value, read_at=now())
        return value


def reset_cache() -> None:
    """Oublie la dernière lecture (tests)."""
    with _lock:
        _display_cache.update(value=False, read_at=float("-inf"))
