# Lancer depuis la racine du dépôt : python audit/preuves/scripts/cout02_sortie_reelle.py [--openrouter]
#   (appels LLM réels, clés dans .env : 1 appel par modèle Groq, + 1 par modèle OpenRouter avec --openrouter)
"""COUT-02 — Taille réelle des réponses des IA, modèle par modèle.

Envoie UN tour de débat réaliste (jour 2, villageois IA) à chaque modèle
configuré, avec exactement la requête de production (`_post` du client), et
affiche : statut HTTP, raison d'arrêt (`length` = réponse coupée par la limite
de jetons), jetons d'entrée et de sortie, jetons de raisonnement, longueur du
message et validité du JSON. Plafond dur : une requête par modèle, sans relance.
"""
import os
import random
import sys
import time

import requests
from dotenv import load_dotenv

sys.path.insert(0, os.getcwd())
load_dotenv(".env")

from agents.client import GroqClient, OpenRouterClient  # noqa: E402
from agents.provider import AIActionProvider  # noqa: E402
from agents.schema import ResponseParseError, parse_response  # noqa: E402
from engine.context import build_context  # noqa: E402
from engine.models import Phase, Role  # noqa: E402
from engine.roster import new_game  # noqa: E402


def debate_turn():
    """Prompt système et message utilisateur d'un vrai tour de débat, en milieu de partie."""
    state = new_game("Camille", rng=random.Random(7), human_role=Role.VILLAGEOIS)
    ia = {pid: p for pid, p in state.players.items() if not p.is_human}
    provider = AIActionProvider(None, {k: p.pseudo for k, p in ia.items()},
                                {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
    provider._player_names["human"] = "Camille"
    villager = next(p for p in ia.values() if p.role == Role.VILLAGEOIS)
    others = [p for p in ia.values() if p is not villager]
    state.cycle, state.phase = 2, Phase.JOUR_DEBAT
    state.main_room_log += [
        {"author": None, "text": "☀️ Le jour se lève, le village se réveille…"},
        {"author": None, "text": "Personne n'est mort cette nuit."},
        {"author": others[0].id, "text": "Personne n'est mort, la sorcière a dû sauver quelqu'un. Qui se sent visé ?"},
        {"author": "human", "text": f"Je trouve que {others[1].pseudo} est très discret depuis hier, c'est louche."},
    ]
    context = build_context(state, villager, [])
    return provider._system_prompts[villager.id], provider._build_user_content(villager.id, context)


def measure(client, model, system_prompt, user_content):
    start = time.time()
    try:
        response = client._post(model, system_prompt, user_content)
    except requests.RequestException as exc:
        print(f"{model:36} erreur réseau : {type(exc).__name__}")
        return
    latency = time.time() - start
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.status_code != 200:
        error = (body.get("error") or {}).get("message", "") if isinstance(body, dict) else ""
        print(f"{model:36} HTTP {response.status_code} : {error[:120]}")
        return
    choice = body["choices"][0]
    content = choice["message"].get("content") or ""
    usage = body.get("usage") or {}
    reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", "?")
    try:
        message = parse_response(content).get("message") or ""
        verdict = f"JSON valide, message de {len(message)} caractères"
    except ResponseParseError as exc:
        verdict = f"JSON INVALIDE ({str(exc)[:40]})"
    print(f"{model:36} {latency:4.1f} s | arrêt={choice.get('finish_reason')} | entrée={usage.get('prompt_tokens')} "
          f"sortie={usage.get('completion_tokens')} (raisonnement={reasoning}) | {verdict}")


def main():
    system_prompt, user_content = debate_turn()
    clients = [GroqClient()]
    if "--openrouter" in sys.argv:
        clients.append(OpenRouterClient())
    for client in clients:
        print(f"== {type(client).__name__}")
        for model in client.models:
            params = client._generation_params(model) if hasattr(client, "_generation_params") else {}
            print(f"   paramètres envoyés : {params or 'aucun'}")
            measure(client, model, system_prompt, user_content)


if __name__ == "__main__":
    main()
