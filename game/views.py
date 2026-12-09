import secrets

from django.conf import settings
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from agents.moderation import is_blocked
from agents.provider import NARRATEUR_LABEL
from engine.models import Role
from engine.roster import PRENOMS
from game.session import max_games_per_ip, session, start_limiter

MAX_PSEUDO_LEN = 20
# Pseudos interdits à l'humain : le libellé des annonces du jeu (sinon ses messages
# arriveraient aux IA comme des annonces du narrateur) et les prénoms des IA.
RESERVED_PSEUDOS = {name.casefold() for name in (NARRATEUR_LABEL, *PRENOMS)}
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
        "can_resume": mine and session.running and not session.finished,
        "error": request.GET.get("erreur"),
        "roles": ROLE_CHOICES,
        "minimum_age": settings.MINIMUM_AGE,
    })


@require_POST
def new_game(request):
    pseudo = " ".join(request.POST.get("pseudo", "").split())[:MAX_PSEUDO_LEN]
    if not pseudo:
        return redirect("/?erreur=pseudo")
    if pseudo.casefold() in RESERVED_PSEUDOS:
        return redirect("/?erreur=pseudo-reserve")
    if is_blocked(pseudo):
        return redirect("/?erreur=pseudo-refuse")
    human_role = CHOOSABLE_ROLES.get(request.POST.get("role", ""))  # absent ou « aleatoire » : tirage au sort
    ip, limit = _client_ip(request), max_games_per_ip()
    if not start_limiter.allowed(ip, limit):  # SEC-02 : limite de parties par IP et par heure
        return redirect("/?erreur=limite")
    key = _owner(request) or secrets.token_urlsafe(16)
    request.session["player_key"] = key
    if not session.start(key, pseudo, human_role):
        return redirect("home")
    if limit > 0:
        start_limiter.record(ip)
    return redirect("play")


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
