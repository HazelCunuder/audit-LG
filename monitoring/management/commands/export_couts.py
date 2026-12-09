"""Exporte le suivi des coûts en CSV (QUAL-09).

La base PostgreSQL gratuite de Render est supprimée 30 jours après sa création :
cette commande sauvegarde l'historique dans un fichier lisible par un tableur.
Pour une sauvegarde restaurable telle quelle, voir docs/exploitation.md
(`dumpdata` / `loaddata`).

    python manage.py export_couts                      # sur la sortie standard
    python manage.py export_couts -o couts-2026-12.csv
"""

import csv
import io

from django.core.management.base import BaseCommand

from monitoring.models import RoundCost

COLUMNS = ("partie", "debut", "manche", "appels", "jetons_prompt", "jetons_reponse", "jetons_total")


class Command(BaseCommand):
    help = "Exporte les coûts en jetons par partie et par manche au format CSV."

    def add_arguments(self, parser):
        parser.add_argument("-o", "--output", help="Fichier de sortie (par défaut : sortie standard).")

    def handle(self, *args, output=None, **options):
        rows = (
            RoundCost.objects.select_related("game")
            .order_by("game__started_at", "game__game_id", "round")
        )
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(COLUMNS)
        count = 0
        for r in rows.iterator():
            writer.writerow((r.game.game_id, r.game.started_at.isoformat(), r.round, r.calls,
                             r.prompt_tokens, r.completion_tokens, r.total_tokens))
            count += 1
        if output:
            with open(output, "w", newline="", encoding="utf-8") as stream:
                stream.write(buffer.getvalue())
            self.stderr.write(f"export_couts : {count} ligne(s) écrite(s) dans {output}")
        else:
            self.stdout.write(buffer.getvalue(), ending="")
