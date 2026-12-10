"""RGPD-01 / privacy.html:36 et 62 : l'adresse IP est-elle oubliée au bout d'une heure ?"""
import os, sys
sys.path.insert(0, ".")
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test")
import django; django.setup()
from unittest import mock
from game import session as s

lim = s.StartLimiter()
now = [1000.0]
with mock.patch.object(s.time, "monotonic", lambda: now[0]):
    lim.record("198.51.100.23")          # joueur A lance une partie
    now[0] += 3 * 3600                  # trois heures plus tard
    lim.record("203.0.113.9")           # un autre joueur lance une partie
    lim.allowed("203.0.113.9", 3)
print("adresses en mémoire 3 h après :", list(lim._starts))
