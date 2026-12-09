"""QUAL-09 : export du suivi des coûts avant l'expiration de la base gratuite."""

import csv
import io
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from monitoring.models import Game, RoundCost


class ExportCoutsTests(TestCase):
    def setUp(self):
        game = Game.objects.create(game_id="partie-1", started_at="2026-11-05T12:00:00Z")
        RoundCost.objects.create(game=game, round=2, calls=1, prompt_tokens=10, completion_tokens=1, total_tokens=11)
        RoundCost.objects.create(game=game, round=1, calls=2, prompt_tokens=100, completion_tokens=20, total_tokens=120)

    def test_exports_one_line_per_round_in_order(self):
        out = io.StringIO()
        call_command("export_couts", stdout=out)
        rows = list(csv.reader(io.StringIO(out.getvalue())))
        self.assertEqual(rows[0][:3], ["partie", "debut", "manche"])
        self.assertEqual([r[2] for r in rows[1:]], ["1", "2"])
        self.assertEqual(rows[1][-1], "120")

    def test_exports_to_a_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "couts.csv"
            call_command("export_couts", output=str(path), stderr=io.StringIO())
            self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 3)
