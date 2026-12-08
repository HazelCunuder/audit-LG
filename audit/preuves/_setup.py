"""Initialisation commune des preuves : Django en mode IA scriptée, délais courts."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("FAKE_AI", "1")
os.environ.setdefault("FAKE_AI_DELAY_S", "0.01")
os.environ.setdefault("PHASE_PAUSE_S", "0.05")
os.environ.setdefault("HUMAN_TIMEOUT_S", "2")
os.environ.setdefault("IDLE_ABANDON_S", "1")

import django  # noqa: E402

django.setup()
