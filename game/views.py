import logging
import random
import re
import secrets
import threading
import unicodedata

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from agents.moderation import is_blocked
from agents.provider import NARRATEUR_LABEL
from engine.models import Role
from engine.roster import PRENOMS, new_game as new_roster
from game.session import max_games_per_ip, session, start_limiter
from monitoring.daily_budget import daily_budget_reached

logger = logging.getLogger(__name__)
MAX_PSEUDO_LEN = 20
# Liste blanche (SEC-04) : lettres latines, accentuées comprises, chiffres, espace,
# apostrophe et tiret. Les autres alphabets sont refusés : un « а » cyrillique
# s'affiche comme un « a » latin et permettait d'imiter « Narrateur ».
# FON-18 : bloc latin étendu A ajouté (Œ, Ł, Đ, Ş, Ž…), pour les prénoms français
# et européens ; il ne contient aucun sosie d'une lettre de « Narrateur » ou « ia »
# que le squelette ne ramène pas à sa lettre de base (voir SKELETON_LETTERS).
PSEUDO_ALLOWED = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿĀ-ſ0-9' -]+")

# FON-18 : les claviers iOS et macOS remplacent « ' » par « ’ », et certains claviers
# insèrent des tirets ou des espaces typographiques. Ramenés à leur forme simple
# avant la validation, au lieu de refuser le pseudo.
TYPOGRAPHIC = str.maketrans({
    "’": "'", "‘": "'", "ʼ": "'", "´": "'", "`": "'",
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-", "−": "-",
    "\u00a0": " ", "\u202f": " ", "\u2009": " ",
})


def normalize_pseudo(raw: str) -> str:
    """Pseudo tel qu'il est enregistré : forme Unicode composée, ponctuation
    typographique simplifiée, espaces réduits, longueur bornée."""
    text = unicodedata.normalize("NFC", raw).translate(TYPOGRAPHIC)
    return " ".join(text.split())[:MAX_PSEUDO_LEN]


# Lettres du bloc latin étendu A qui ne se décomposent pas en lettre + accent :
# ramenées à leur lettre de base pour la comparaison (« ıa2 » ne doit pas imiter « ia2 »).
SKELETON_LETTERS = str.maketrans({"ı": "i", "ł": "l", "ŀ": "l", "đ": "d", "ħ": "h", "ŧ": "t",
                                  "ĸ": "k", "ſ": "s", "œ": "oe", "æ": "ae", "ø": "o", "ŋ": "n", "ĳ": "ij"})


def pseudo_skeleton(pseudo: str) -> str:
    """Forme de comparaison d'un pseudo : NFKC, sans accents, sans casse, et réduite
    aux lettres et chiffres. « Narrateur. », « NARRATEUR » et « Narra-teur » donnent
    tous « narrateur » ; « Inès » donne « ines » ; « ia_2 » donne « ia2 »."""
    text = unicodedata.normalize("NFKC", pseudo)
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return "".join(c for c in text.casefold().translate(SKELETON_LETTERS) if c.isalnum())


# Pseudos interdits à l'humain : le libellé des annonces du jeu (sinon ses messages
# arriveraient aux IA comme des annonces du narrateur), les prénoms des IA et les
# identifiants internes que voient les modèles (« human », « ia_1 »…).
RESERVED_PSEUDOS = {pseudo_skeleton(name) for name in (NARRATEUR_LABEL, *PRENOMS, "human")}
RESERVED_ID = re.compile(r"ia\d+")
# SEC-15 : la comparaison exacte laissait passer « Le Narrateur », « Narratrice » ou
# « Maître du jeu », lus par les IA comme une voix du jeu. Ces racines sont refusées
# partout dans le pseudo ; elles sont assez longues pour ne pas toucher de vrais prénoms.
RESERVED_PARTS = tuple(pseudo_skeleton(part) for part in (
    "narrat", "maître du jeu", "maîtresse du jeu", "maître des jeux", "meneur de jeu",
    "organisateur", "organisatrice", "système", "administrateur", "modérateur", "modératrice",
))
# Mots courts, refusés seuls ou suivis de chiffres seulement : en partie d'un nom, ils
# toucheraient de vrais prénoms (« Benjamin », « Schumann »). Les prénoms des IA suivis
# de chiffres (« Inès2 ») et les identifiants neutres envisagés pour FON-14 (« j1 ») aussi.
AI_FIRST_NAMES = {pseudo_skeleton(name) for name in PRENOMS}
RESERVED_WORD = re.compile(
    r"(?:mj|ia|humain|human|jeu|j|" + "|".join(pseudo_skeleton(p) for p in PRENOMS) + r")\d*"
)


def pseudo_error(pseudo: str) -> str | None:
    """Code d'erreur affiché sur l'accueil, ou None si le pseudo est accepté."""
    if not pseudo:
        return "pseudo"
    skeleton = pseudo_skeleton(pseudo)
    words = {pseudo_skeleton(word) for word in re.split(r"[\s'-]+", pseudo)}
    if (skeleton in RESERVED_PSEUDOS or RESERVED_ID.fullmatch(skeleton) or RESERVED_WORD.fullmatch(skeleton)
            or any(part in skeleton for part in RESERVED_PARTS)
            # « Ines bis », « Sarah toi » : le prénom d'une IA, mot à part du pseudo (SEC-15).
            or words & AI_FIRST_NAMES):
        return "pseudo-reserve"
    if not skeleton or not PSEUDO_ALLOWED.fullmatch(pseudo):
        return "pseudo-invalide"
    return None
ROLE_CHOICES = [("aleatoire", "🎲 Aléatoire"), ("loup", "🐺 Loup-Garou"), ("sorciere", "🧪 Sorcière"), ("villageois", "🧑‍🌾 Villageois")]
CHOOSABLE_ROLES = {"loup": Role.LOUP, "sorciere": Role.SORCIERE, "villageois": Role.VILLAGEOIS}


def _owner(request) -> str | None:
    return request.session.get("player_key")


def _client_ip(request) -> str:
    # Derrière le proxy de Render, REMOTE_ADDR n'est la vraie adresse du client que si
    # Daphne est lancé avec --proxy-headers (sinon toutes les requêtes partagent l'IP du proxy).
    return request.META.get("REMOTE_ADDR") or "inconnue"


def _legal_context() -> dict:
    """Identité de l'éditeur et contact, partagés par les pages légales."""
    return {
        "contact_email": settings.PRIVACY_CONTACT_EMAIL,
        "publisher": settings.LEGAL_PUBLISHER,
        "publisher_address": settings.LEGAL_PUBLISHER_ADDRESS,
        "publication_director": settings.LEGAL_PUBLICATION_DIRECTOR,
        "minimum_age": settings.MINIMUM_AGE,
    }


def privacy(request):
    """Page d'information RGPD / AI Act (statique, accessible sans partie)."""
    return render(request, "game/privacy.html", _legal_context())


def legal_notice(request):
    """Mentions légales (LCEN, art. 1-1), accessibles sans partie."""
    return render(request, "game/legal.html", _legal_context())


def home(request):
    mine = session.is_owner(_owner(request))
    busy = session.active and session.running and not mine
    return render(request, "game/home.html", {
        "busy": busy,
        # COUT-06 : inutile de proposer une partie que les IA ne pourraient pas jouer.
        "ai_quota_reached": not busy and daily_budget_reached(cached=True),
        "can_resume": mine and session.running and not session.finished,
        "error": request.GET.get("erreur"),
        "roles": ROLE_CHOICES,
        "minimum_age": settings.MINIMUM_AGE,
    })


@require_POST
def new_game(request):
    pseudo = normalize_pseudo(request.POST.get("pseudo", ""))
    error = pseudo_error(pseudo)
    if error:
        return redirect(f"/?erreur={error}")
    if is_blocked(pseudo):
        return redirect("/?erreur=pseudo-refuse")
    human_role = CHOOSABLE_ROLES.get(request.POST.get("role", ""))  # absent ou « aleatoire » : tirage au sort
    if daily_budget_reached():  # COUT-06 : quota d'IA du site épuisé pour la journée
        logger.warning("Budget quotidien d'IA atteint (limite %d jetons sur 24 h) : nouvelle partie refusée",
                       settings.AI_DAILY_TOKEN_BUDGET)
        return redirect("/?erreur=quota")
    # Après le budget quotidien : un lancement refusé faute de quota ne compte pas dans la limite par IP.
    ip, limit = _client_ip(request), max_games_per_ip()
    if not start_limiter.reserve(ip, limit):  # SEC-02 : limite de parties par IP et par heure
        return redirect("/?erreur=limite")
    started = False
    try:
        key = _owner(request) or secrets.token_urlsafe(16)
        request.session["player_key"] = key
        started = session.start(key, pseudo, human_role)
    finally:
        if not started and limit > 0:
            start_limiter.release(ip)  # partie non lancée : elle ne compte pas
    return redirect("play" if started else "home")


def play(request):
    if not session.is_owner(_owner(request)):
        return redirect("home")
    return render(request, "game/play.html")


@require_POST
def abandon(request):
    """Abandonne (ou, une fois terminée, efface) la partie du joueur : ses données sont
    effacées du serveur et sa clé de joueur est oubliée (RGPD-04)."""
    if session.is_owner(_owner(request)):
        session.abandon()
    request.session.pop("player_key", None)
    return redirect("home")


GAME_LOOP_THREAD = "game-loop"  # nom donné au thread de jeu par game/session.py


def healthz(request):
    """Contrôle de santé pour Render (QUAL-11).

    `/` répondait 200 même si le thread de jeu était mort. Ici :
    - le moteur doit savoir créer une partie (imports, règles, distribution des rôles) ;
    - si une partie est « en cours », son thread de jeu doit être vivant, et la partie
      doit avoir avancé depuis moins de GAME_STALL_S secondes (QUAL-25).
    Réponse 503 sinon, pour que Render redémarre le service.
    """
    problems = []
    try:
        state = new_roster("sante", rng=random.Random(0))
        if len(state.players) != 6:
            problems.append("distribution des rôles incorrecte")
    except Exception:
        problems.append("le moteur ne sait plus créer une partie")
    running = bool(session.running)
    if running and not any(t.name == GAME_LOOP_THREAD and t.is_alive() for t in threading.enumerate()):
        problems.append("partie en cours mais thread de jeu arrêté")
    # QUAL-25 : un thread vivant mais bloqué (appel qui ne rend jamais la main) passait.
    stalled = session.stalled_for()
    if stalled > settings.GAME_STALL_S:
        problems.append(f"partie en cours bloquée depuis {stalled:.0f} s")
    status = 503 if problems else 200
    return JsonResponse({"status": "ok" if not problems else "erreur", "partie_en_cours": running,
                         "problemes": problems}, status=status)
