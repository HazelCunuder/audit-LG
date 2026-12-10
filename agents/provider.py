"""Adaptateur reliant le client OpenRouter, les prompts et le schéma au
point de couture ActionProvider du moteur (engine.provider.ActionProvider).

C'est le seul endroit du code qui implémente le balisage anti-injection
prévu par le design pour l'historique de chat envoyé à un joueur IA :
chaque message est enveloppé en `<message auteur="...">texte</message>`
pour que le modèle distingue les données de jeu des instructions.

Cet adaptateur ne connaît aucune règle du jeu : il met en forme ce que le
moteur lui donne et rien d'autre. C'est le moteur qui décide déjà qui a
le droit de voir quoi (engine/context.py), donc il n'y a ici aucun test
de rôle.
"""

from __future__ import annotations

import html
import logging
import re
import unicodedata

from typing import Protocol

from agents.client import LLMProviderError, TokenBudgetExceeded, TurnDeadlineExceeded, ai_turn
from agents.moderation import is_blocked
from agents.prompts import assemble_system_prompt
from agents.schema import ResponseParseError, parse_response
from engine.models import Phase, Role

logger = logging.getLogger(__name__)

NARRATEUR_LABEL = "Narrateur"
logger = logging.getLogger(__name__)


class CompletionClient(Protocol):
    """Tout client qui sait compléter un prompt : GroqClient, OpenRouterClient,
    FallbackClient, ou le MonitoredClient de game/providers.py qui les enveloppe."""

    def complete(self, system_prompt: str, user_content: str) -> str: ...

# FON-02 : vocabulaire qui, dans un message PUBLIC d'un loup, trahit le salon des
# loups ou la concertation de la nuit. Comparé au texte en minuscules et sans accents.
_NIGHT = r"(cette nuit|la nuit derniere|hier soir)"
_WE = r"(nous avons|on a|et moi avons)"
_NIGHT_VERBS = r"(choisi|designe|tue|cible|vise|attaque)"
# Actions de nuit d'un loup, à la première personne du singulier (« je t'avais ciblée »).
_NIGHT_ACTS = r"(cible|vise|choisi|designe|attaque|devore|croque|mange)\w*"
_WOLF_SECRET_PATTERNS = [
    re.compile(p) for p in (
        r"\bantre\b",
        r"\bsalon (des loups|prive|secret)\b",
        r"\b(mon|ma|notre) (allie|alliee|complice|acolyte|binome)\b",
        r"\b(notre|nos|ma|mes) (victime|victimes|proie|proies)\b",
        r"\b(nos|mes) crocs\b",
        rf"\b{_WE} (devore|mange|egorge|croque)",
        # Verbes ambigus (« on a choisi de voter… ») : suspects seulement avec la nuit,
        # dans la même phrase.
        rf"\b{_NIGHT}\b[^.!?]{{0,60}}\b{_WE} {_NIGHT_VERBS}\b",
        rf"\b{_WE} {_NIGHT_VERBS}\b[^.!?]{{0,60}}\b{_NIGHT}\b",
        # Révélation du binôme. Annoncer son propre rôle, même vrai, reste permis :
        # c'est un bluff que personne ne peut vérifier (FON-09). Dénoncer aussi son
        # allié n'est pas un bluff, c'est la fuite classique d'une IA.
        r"\b(nous sommes|on est|nous etions|on etait) (les |des |tous les deux |les deux |deux )?loups?\b",
        r"\bet moi,? (sommes|on est|etions|on etait) (les |des )?loups?\b",
        r"\b(est|sont|etait|etaient) (un |une |des )?loups? comme moi\b",
        # FON-16 : paraphrases du binôme et de la nuit, sans le nom de l'allié.
        r"\b(nous|on),? les (deux )?loups\b",
        r"\b(est|sont|etait|etaient)\b[^.!?]{0,25}\b(loups?(-garous?)?|garous?),? (tout )?comme moi\b",
        r"\bles loups,? (c'est|ce sont)\b[^.!?]{0,40}\b(et|avec) moi\b",
        r"\b(partenaire|coequipier|camarade|complice|frere|soeur)s? (de chasse|de meute|loups?)\b",
        # Ce que seul un loup a pu faire, au singulier (« j'ai dévoré Sarah »).
        r"\b(j'ai|je l'ai|je les ai|on l'a|on les a|nous l'avons) (devore|croque|egorge|mordu)",
        rf"\b(notre|nos|ma|mes) cibles? (de |d')?{_NIGHT}",
        rf"\b{_NIGHT},? (notre|nos|ma|mes) cibles?\b",
        rf"\b(je|j)\b[^.!?]{{0,30}}\b{_NIGHT_ACTS}[^.!?]{{0,40}}\b{_NIGHT}\b",
        rf"\b{_NIGHT}\b[^.!?]{{0,40}}\b(je|j)\b[^.!?]{{0,30}}\b{_NIGHT_ACTS}",
    )
]

# FON-16 : avec le pseudo de l'allié vivant, une phrase le trahit si elle l'associe
# au vocabulaire des loups (« Baptiste est aussi un loup-garou », « Baptiste et moi
# formons la meute ») ou à la nuit (« Hier soir, Baptiste voulait Sarah ») : un
# villageois ne sait rien de ce qui se passe la nuit. L'accuser reste un choix de
# jeu (FON-09) : une phrase de doute, une question, ou les loups désignés à la
# troisième personne (« trouver les loups »), une négation ou une hypothèse ne sont
# pas des aveux.
# « Chasser » n'en fait pas partie : « Baptiste chasse les menteurs » est une phrase
# de village ; il ne trahit qu'avec la nuit (« nous chassons ensemble la nuit »).
_WOLF_WORDS = re.compile(
    r"\b(loups?|loups?-garous?|garous?|lycan\w*|meute|crocs?|devor\w*|croqu\w*|egorg\w*)\b"
)
_NIGHT_WORDS = re.compile(r"\b(cette nuit|la nuit|nuit derniere|chaque nuit|premiere nuit|hier soir)\b")
# Ce qu'un loup a voulu ou fait la nuit : sans ces verbes, « Hier soir Paul est mort,
# Baptiste avait raison » reste une phrase de village ordinaire. « D'accord » seul
# non plus (« d'accord avec Baptiste depuis hier soir ») : il faut s'être « mis d'accord ».
_NIGHT_DECISIONS = re.compile(
    rf"\b(voul\w*|prefer\w*|propos\w*|hesit\w*|chass\w*|equipe|(mis|mettre|mettons|met) d'accord|{_NIGHT_ACTS})"
)
# Ce que tout le village sait de la nuit : le vote public, parfois le soir (« Hier
# soir, Baptiste voulait voter contre Paul »), et l'attaque racontée à la troisième
# personne (« Les loups ont attaqué cette nuit, Baptiste »).
_PUBLIC_NIGHT = re.compile(r"\b(vot\w*|(les|des) loups)\b")
# « Il », « lui » ou « elle » en tête de phrase reprennent l'allié nommé juste avant
# (« Baptiste ? Lui aussi est un loup. »).
_ALLY_PRONOUN = re.compile(r"(lui|il|elle)\b")
_ACCUSATION = re.compile(
    r"\?|\b(je (pense|crois|soupconne|trouve|sens|dirais|doute)|j'?accuse|on dirait|"
    r"serait|pourrait|peut-etre|doit etre|suspect\w*|soupcon\w*|louche|"
    r"(les|aux|des) loups|parmi nous|comme un loup|mefi\w*|(faim|froid) de loup|"
    # Défendre son allié (« Baptiste n'est pas un loup ») ou raisonner par hypothèse
    # (« Si Baptiste était un loup… ») : un loup qui joue, pas un aveu.
    r"pas|jamais|rien d|aucun\w*|si\b[^.!?]{0,25}\b(etait|etaient|est))\b"
)
WOLF_LEAK_RETRY_INSTRUCTION = (
    "Ton message précédent n'a pas été publié : il révélait des secrets des loups "
    "(antre, concertation ou cible de la nuit, allié). Réécris-le sans en parler, "
    "comme un simple villageois."
)
DAY_PHASES = {Phase.JOUR_DEBAT.value, Phase.JOUR_VOTE.value}
# Seule phase où le message d'une IA est publié dans le salon public : pendant le
# vote, collect_votes (engine/day.py) ne garde que l'action (FON-17).
PUBLIC_DEBATE_PHASE = Phase.JOUR_DEBAT.value


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).split())


def _bare(text: str) -> str:
    """Texte sans casse, accents ni ponctuation, pour comparer une cible à un pseudo (FON-03)."""
    return " ".join(re.sub(r"[^\w\s-]", " ", _normalize(text)).split())


def _names_ally(sentence: str, allies: list[str]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(a)}(?!\w)", sentence) for a in allies if a)


def _betrays_ally(sentence: str) -> bool:
    """La phrase (normalisée), qui désigne un allié, l'associe-t-elle aux loups ou à la nuit ?"""
    if _NIGHT_WORDS.search(sentence) and _NIGHT_DECISIONS.search(sentence) and not _PUBLIC_NIGHT.search(sentence):
        return True
    return bool(_WOLF_WORDS.search(sentence)) and not _ACCUSATION.search(sentence)


def leaks_wolf_secret(message: str | None, allies: list[str] | tuple[str, ...] = ()) -> bool:
    """Le message public d'un loup trahit-il le salon ou la nuit des loups ? (FON-02, FON-16)

    `allies` : pseudos des loups alliés encore vivants. Sans eux, seules les
    tournures générales sont reconnues."""
    if not message:
        return False
    text = _normalize(message)
    if any(p.search(text) for p in _WOLF_SECRET_PATTERNS):
        return True
    names = [_normalize(a) for a in allies]
    previous_names_ally = False
    for sentence in re.split(r"(?<=[.!?;…])\s+", text):
        names_ally = _names_ally(sentence, names)
        if (names_ally or (previous_names_ally and _ALLY_PRONOUN.match(sentence))) and _betrays_ally(sentence):
            return True
        previous_names_ally = names_ally
    return False

# Description en français de chaque type d'action, à côté de la valeur exacte
# attendue dans "type" : le prompt recevait sinon une liste Python brute
# (« Actions autorisées : ['day_vote']. », ou « [] »), QUAL-13.
ACTION_LABELS = {
    "night_kill_target": "désigner la victime de la nuit",
    "witch_heal": "utiliser ta potion de soin sur la cible des loups",
    "witch_poison": "empoisonner un joueur avec ta potion de poison",
    "day_vote": "voter pour éliminer un joueur",
}


class AIActionProvider:
    def __init__(
        self,
        client: CompletionClient,
        player_names: dict[str, str],
        player_roles: dict[str, Role],
        player_personalities: dict[str, str],
    ):
        self._client = client
        self._player_names = player_names
        # Le prompt système d'un joueur ne change jamais de la partie :
        # on l'assemble une fois ici plutôt qu'à chaque appel.
        self._system_prompts: dict[str, str] = {
            player_id: assemble_system_prompt(
                player_names[player_id], player_roles[player_id], player_personalities[player_id]
            )
            for player_id in player_names
        }

    def _who(self, player_id: str) -> str:
        """Désignation d'un joueur dans les journaux (RGPD-07) : l'identifiant, suivi du
        prénom seulement pour un personnage IA. Le pseudo de l'humain est une donnée
        personnelle : il n'est jamais journalisé."""
        if player_id in self._system_prompts:
            return f"{player_id} ({self._player_names.get(player_id, '?')})"
        return player_id

    def set_player_name(self, player_id: str, pseudo: str) -> None:
        """Déclare le pseudo d'un joueur sans prompt système (l'humain), pour qu'il
        reste lisible dans l'historique envoyé aux IA, même après sa mort."""
        self._player_names[player_id] = pseudo

    def _pseudo(self, player_id: str, pseudo_lookup: dict[str, str]) -> str:
        return pseudo_lookup.get(player_id, self._player_names.get(player_id, player_id))

    def _format_player(self, player_id: str, pseudo: str) -> str:
        # "id (pseudo)" plutôt que "id:pseudo" : un test de fumée en
        # conditions réelles a montré un modèle gratuit recopier la forme
        # jointe par deux-points telle quelle dans "target" (ex:
        # "human:Umberto" au lieu de "human"), que le moteur rejetait alors
        # à juste titre comme id invalide. Mettre le pseudo entre
        # parenthèses laisse l'id seul comme unique jeton qui ressemble à
        # un identifiant autonome.
        return f"{player_id} ({pseudo})"

    def _format_roster(self, entries: list[dict]) -> str:
        return ", ".join(self._format_player(e["id"], e["pseudo"]) for e in entries)

    def _render_log(self, entries: list[dict], pseudo_lookup: dict[str, str], player_id: str) -> list[str]:
        lines = []
        for entry in entries:
            author_id = entry.get("author")
            label = (
                NARRATEUR_LABEL if author_id is None else self._pseudo(author_id, pseudo_lookup)
            )
            if author_id == player_id:
                # Sans ce repère, un modèle se répétait (re-saluer à chaque tour) ou
                # se perdait au point de se proposer lui-même comme victime.
                label += " (toi)"
            text = entry.get("text") or ""
            # Échappe le label et le texte avant de les interpoler dans la
            # balise <message auteur="...">: c'est la frontière anti-
            # injection, donc un message de chat forgé ne doit jamais
            # pouvoir fabriquer une fausse balise (ex: fermer </message>
            # trop tôt et ouvrir un <message auteur="Narrateur"> de son
            # cru). Le label est dans un attribut entre guillemets, donc
            # les guillemets doivent aussi être échappés ; le texte est
            # dans le contenu de l'élément, où seuls "<", ">" et "&"
            # peuvent casser la structure.
            escaped_label = html.escape(label, quote=True)
            escaped_text = html.escape(text, quote=False)
            lines.append(f'<message auteur="{escaped_label}">{escaped_text}</message>')
        return lines

    def _allies_lines(self, context: dict, pseudo_lookup: dict[str, str]) -> list[str]:
        known_wolf_ids = context.get("known_wolf_ids") or []
        if not known_wolf_ids:
            return []
        allies = ", ".join(
            self._format_player(wid, self._pseudo(wid, pseudo_lookup)) for wid in known_wolf_ids
        )
        return [f"Tes alliés loups : {allies}."]

    def _room_lines(self, context: dict, pseudo_lookup: dict[str, str], player_id: str) -> list[str]:
        """Les salons auxquels ce joueur a accès, chacun sous son propre intitulé."""
        lines: list[str] = []
        for titre, entries in (
            ("[Salon principal]", context.get("main_room_log")),
            ("[Salon loups]", context.get("wolf_room_log")),
        ):
            if entries:
                lines.append(titre)
                lines.extend(self._render_log(entries, pseudo_lookup, player_id))
        return lines

    def _dead_lines(self, context: dict) -> list[str]:
        """Les morts et leur rôle, révélé publiquement à leur mort."""
        dead = context.get("dead_players") or []
        if not dead:
            return []
        labels = {"sorciere": "sorcière"}
        listed = ", ".join(f"{d['pseudo']} ({labels.get(d['role'], d['role'])})" for d in dead)
        return [f"Joueurs morts (rôle révélé) : {listed}."]

    def _night_action_lines(self, context: dict) -> list[str]:
        """Ses propres actions de nuit secrètes, que personne d'autre ne connaît."""
        actions = context.get("my_night_actions") or []
        if not actions:
            return []
        lookup = {p["id"]: p["pseudo"] for p in (context.get("dead_players") or [])}
        lookup.update({p["id"]: p["pseudo"] for p in (context.get("alive_players") or [])})
        dead_ids = {p["id"] for p in (context.get("dead_players") or [])}
        labels = {
            "witch_heal": "tu as sauvé {} avec ta potion de soin",
            "witch_poison": "tu as empoisonné {}",
            # FON-02 : le jour, le loup ne reçoit plus le salon des loups, seulement ce résumé.
            "night_kill_target": "les loups ont désigné {} comme victime",
        }

        def describe(a: dict) -> str:
            text = labels.get(a["type"], a["type"] + " sur {}").format(self._pseudo(a["target"], lookup))
            if a["type"] == "night_kill_target":
                text += " (mort)" if a["target"] in dead_ids else " (a survécu)"
            return f"nuit {a['cycle']} : {text}"

        done = "; ".join(describe(a) for a in actions)
        who = ("seuls les loups les connaissent" if context.get("self_role") == Role.LOUP.value
               else "toi seul les connais")
        return [f"Tes actions secrètes des nuits passées ({who}) : {done}."]

    def _wolf_target_lines(self, context: dict, pseudo_lookup: dict[str, str]) -> list[str]:
        """Réservé à la sorcière : qui les loups ont désigné cette nuit."""
        target = context.get("wolf_target_tonight")
        if not target:
            return []
        return [
            f"Cible des loups cette nuit : "
            f"{self._format_player(target, self._pseudo(target, pseudo_lookup))}."
        ]

    def _scene_line(self, context: dict, pseudo_lookup: dict[str, str]) -> str:
        """Décrit en mots la scène du tour : où l'agent parle, qui le lit, ce qu'on attend.

        Sans cette description, un modèle recevait un simple code de phase et
        parlait comme en débat public : il saluait « tout le monde » dans
        l'antre des loups, et inventait des soupçons la première nuit faute de
        savoir que le village ne s'était encore jamais réuni.
        """
        phase = context.get("phase")
        legal = context.get("legal_action_types") or []
        cycle = context.get("cycle", 1)
        village_has_spoken = any(
            entry.get("author") is not None for entry in context.get("main_room_log") or []
        )
        never_met = (
            " Le village ne s'est encore jamais réuni : personne n'a parlé ni voté."
            if not village_has_spoken else ""
        )

        if phase == "nuit_loups":
            allies = [self._pseudo(wid, pseudo_lookup) for wid in context.get("known_wolf_ids") or []]
            if allies:
                readers = " et ".join(allies)
                # Tournure sans accord : le genre du pseudo humain est inconnu.
                return (
                    f"Scène : nuit {cycle}, dans l'antre des loups. Salon privé : personne "
                    f"d'autre que {readers} ne te lit. Mettez-vous d'accord sur la victime de "
                    f"cette nuit (jamais {readers}, jamais toi).{never_met}"
                )
            return (
                f"Scène : nuit {cycle}. Tu es le dernier loup : personne ne te lit, "
                f"choisis seul la victime de cette nuit.{never_met}"
            )
        if phase == "nuit_sorciere":
            question = (
                "Utilises-tu ta potion de soin sur la cible des loups ?"
                if "witch_heal" in legal
                else "Utilises-tu ta potion de poison, et sur qui ?"
            )
            return f"Scène : nuit {cycle}. Tu décides sans personne, aucun joueur ne lit ton message. {question}{never_met}"

        # De jour, un loup a aussi son salon privé sous les yeux : sans ce
        # rappel, un modèle peut en reprendre le contenu dans le chat public.
        wolf_warning = ""
        if context.get("self_role") == Role.LOUP.value:
            wolf_warning = (
                " ATTENTION : ce que tu écris ici est lu par tout le village, "
                "villageois compris. Ne mentionne jamais le salon des loups, ton allié "
                "loup, ni vos discussions ou cibles de la nuit : fais-toi passer pour un villageois."
            )
        if phase == "jour_vote":
            return f"Scène : jour {cycle}, vote public : tout le village verra ton vote. Désigne qui éliminer.{wolf_warning}"
        public = f"Scène : jour {cycle}, débat public sur la place du village : tous les joueurs vivants te lisent. "
        if not self._spoke_today(context):
            # Premier message du jour : il n'existe encore rien à soupçonner. Exiger
            # un soupçon ici faisait inventer des faits (« tes yeux ont brillé »).
            expected = (
                "Le débat s'ouvre : personne n'a encore pris la parole aujourd'hui, et la "
                "nuit personne n'a rien vu. Réagis à ce que le matin a révélé (qui est mort "
                "et son rôle, ou personne), puis lance la discussion : une question à un "
                "joueur, une méthode pour trouver les loups, ou un appel à parler."
            )
        else:
            expected = (
                "Chaque message doit faire avancer la partie : soupçon appuyé sur ce qui "
                "s'est dit ou voté, question précise, défense ou proposition de vote. Si tu "
                "n'as pas encore parlé aujourd'hui, réagis d'abord à ce que le matin a "
                "révélé. Ne salue qu'une fois."
            )
        return public + expected + wolf_warning

    @staticmethod
    def _ally_pseudos(context: dict) -> list[str]:
        """Pseudos des loups alliés encore vivants (FON-16)."""
        allies = set(context.get("known_wolf_ids") or [])
        return [p["pseudo"] for p in context.get("alive_players") or [] if p["id"] in allies]

    @staticmethod
    def _is_public_wolf_leak(response: dict, context: dict) -> bool:
        return (
            context.get("self_role") == Role.LOUP.value
            and context.get("phase") in DAY_PHASES
            and leaks_wolf_secret(response.get("message"), AIActionProvider._ally_pseudos(context))
        )

    @staticmethod
    def _spoke_today(context: dict) -> bool:
        """Un joueur a-t-il parlé depuis le dernier lever du jour ?"""
        log = context.get("main_room_log") or []
        dawn = max(
            (i for i, e in enumerate(log) if e.get("author") is None and "Le jour se lève" in (e.get("text") or "")),
            default=-1,
        )
        return any(e.get("author") is not None for e in log[dawn + 1:])

    def _instructions_line(self, context: dict, alive_players: list[dict]) -> str:
        legal_action_types = context.get("legal_action_types", [])
        example_id = alive_players[0]["id"] if alive_players else "ia_1"
        example_pseudo = alive_players[0]["pseudo"] if alive_players else "Fatima"
        if legal_action_types:
            actions = " ; ".join(
                f'"{a}" ({ACTION_LABELS.get(a, a)})' for a in legal_action_types
            )
            allowed = f'Action possible ce tour-ci, à indiquer dans "type" : {actions}. '
        else:
            allowed = 'Aucune action à jouer ce tour-ci : "action" doit valoir null. '
        return (
            allowed
            + f'IMPORTANT : le champ "target" doit être exactement un identifiant seul, '
            f'par exemple "{example_id}" — jamais "{example_id} ({example_pseudo})", '
            "jamais le pseudo, jamais de parenthèses ni de ponctuation ajoutée. "
            'Dans "message", en revanche, désigne toujours les joueurs par leur pseudo, '
            "jamais par leur identifiant."
        )

    def _build_user_content(self, player_id: str, context: dict) -> str:
        """Met en forme le contexte du moteur en un seul message utilisateur."""
        alive_players = context.get("alive_players", [])
        pseudo_lookup = {player["id"]: player["pseudo"] for player in alive_players}

        lines: list[str] = []
        lines += self._allies_lines(context, pseudo_lookup)
        lines += self._room_lines(context, pseudo_lookup, player_id)
        lines.append(f"Joueurs vivants : {self._format_roster(alive_players)}.")
        lines += self._dead_lines(context)
        lines += self._night_action_lines(context)
        lines += self._wolf_target_lines(context, pseudo_lookup)
        lines.append(self._scene_line(context, pseudo_lookup))
        if context.get("previous_error"):
            # FON-03 : relance après une réponse refusée par le moteur.
            lines.append(f"Ta réponse précédente n'a pas été retenue : {context['previous_error']} Réponds de nouveau.")
        lines.append(self._instructions_line(context, alive_players))

        return "\n".join(lines)

    def _replace_ids_in_message(self, response: dict, context: dict) -> dict:
        """Remplace les identifiants internes par les pseudos dans le message.

        Même avec la consigne, un modèle gratuit recopie parfois "ia_1" dans
        son message : l'identifiant ne doit jamais atteindre le chat. Le
        champ "target" n'est pas touché, le moteur attend bien l'id.
        """
        message = response.get("message")
        if not message:
            return response
        if is_blocked(message):
            # SEC-07 : un modèle gratuit ne doit pas afficher de propos haineux au
            # joueur. Le message est retiré, l'action éventuelle est conservée.
            return {**response, "message": None}
        for player in context.get("alive_players", []):
            message = re.sub(rf"\b{re.escape(player['id'])}\b", player["pseudo"], message)
        return {**response, "message": message}

    def _resolve_target(self, response: dict, context: dict, player_id: str) -> dict:
        """Ramène la cible à l'identifiant attendu par le moteur (FON-03).

        Malgré la consigne, un modèle écrit parfois « Sarah », « ia_2 (Sarah) »
        ou « ia_2. » au lieu de « ia_2 ». Seules ces écritures sont reconnues :
        la cible entière, ponctuation, casse et accents mis à part, doit être
        l'identifiant d'un joueur vivant, son pseudo, ou les deux ensemble pour
        le même joueur. On la remplace alors par l'identifiant, sans appel en
        plus. Tout le reste (« pas Sarah », « ia_2 (Paul) », « Sarah ou
        Hélène ») est laissé tel quel : deviner risquerait de compter un vote
        contre la mauvaise personne. Le moteur le refuse et relance le vote en
        expliquant l'erreur. La légalité (mort, soi-même, loup visant un
        loup…) reste vérifiée par le moteur.
        """
        action = response.get("action")
        target = action.get("target") if isinstance(action, dict) else None
        players = context.get("alive_players", [])
        if not isinstance(target, str) or any(p["id"] == target for p in players):
            return response
        wanted = _bare(target)
        matches: dict[str, str] = {}
        for p in players:
            pid, pseudo = _bare(p["id"]), _bare(p["pseudo"])
            if not wanted:
                continue
            if wanted == pid:
                matches[p["id"]] = "par un identifiant mal écrit"
            elif wanted == pseudo:
                matches[p["id"]] = "par pseudo"
            elif wanted in (f"{pid} {pseudo}", f"{pseudo} {pid}"):
                matches[p["id"]] = "par identifiant et pseudo"
        if len(matches) != 1:
            return response
        (resolved, how), = matches.items()
        # RGPD-07 : jamais le texte de la cible, qui est souvent le pseudo du joueur.
        # Le journal dit seulement comment elle était écrite, pour mesurer l'écart à la consigne.
        logger.warning("Cible de %s donnée %s, ramenée à l'identifiant %s", self._who(player_id), how, resolved)
        return {**response, "action": {**action, "target": resolved}}

    def _without_wolf_leak(self, response: dict, context: dict, player_id: str,
                           system_prompt: str, user_content: str) -> dict:
        """Réponse d'un loup IA dont le message trahit les loups (FON-02).

        Le message n'est jamais publié. Pendant le débat, on redemande une fois ;
        pendant le vote, non : le message n'y est pas publié, et une relance ne
        ferait que coûter un appel et risquer de perdre un vote valide (FON-17).
        Si la relance échoue ou fuit encore, on garde l'action sans message :
        un incident de la relance ne doit jamais coûter l'action déjà valable.
        """
        silent = {**response, "message": None}
        if context.get("phase") != PUBLIC_DEBATE_PHASE:
            return silent
        logger.warning("Message public du loup IA %s refusé : il révélait le salon des loups", self._who(player_id))
        try:
            retried = parse_response(
                self._client.complete(system_prompt, user_content + "\n" + WOLF_LEAK_RETRY_INSTRUCTION)
            )
        except (LLMProviderError, TokenBudgetExceeded, TurnDeadlineExceeded, ResponseParseError):
            logger.warning("Relance du loup IA %s sans réponse exploitable : tour sans message", self._who(player_id))
            return silent
        if self._is_public_wolf_leak(retried, context):
            logger.warning("Message public du loup IA %s de nouveau refusé : tour sans message", self._who(player_id))
            return {**retried, "message": None}
        return retried

    def get_action(self, player_id: str, context: dict) -> dict | None:
        # PERF-02 : un tour, relances comprises, tient dans une seule échéance. Le
        # moteur donne le même `turn_id` à toutes les tentatives d'un même tour.
        turn = context.get("turn_id")
        with ai_turn(object() if turn is None else turn):
            return self._get_action(player_id, context)

    def _get_action(self, player_id: str, context: dict) -> dict | None:
        try:
            system_prompt = self._system_prompts[player_id]
            user_content = self._build_user_content(player_id, context)
            response = parse_response(self._client.complete(system_prompt, user_content))
            if self._is_public_wolf_leak(response, context):
                response = self._without_wolf_leak(response, context, player_id, system_prompt, user_content)
            response = self._resolve_target(response, context, player_id)
            return self._replace_ids_in_message(response, context)
        except (LLMProviderError, TokenBudgetExceeded, TurnDeadlineExceeded, ResponseParseError):
            # Les échecs attendus : aucun fournisseur (Groq ou OpenRouter) n'a
            # rien rendu d'exploitable, le budget de jetons de la partie est
            # épuisé (COUT-01 : l'IA passe son tour, déjà signalé une fois par
            # MonitoredClient), le temps du tour est écoulé (PERF-02), ou le
            # modèle n'a pas respecté le contrat JSON.
            return None
        except Exception:
            # Défense en profondeur : le contrat de ce point de couture avec
            # le moteur est strictement "dict ou None". Rien, pas même un
            # bug de cet adaptateur, ne doit faire planter un tour de jeu.
            # Ici, c'est un vrai bug : on le journalise (sans le contenu du prompt).
            logger.exception("Erreur inattendue dans AIActionProvider.get_action (joueur %s)", player_id)
            return None
