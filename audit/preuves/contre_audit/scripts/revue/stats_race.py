"""reset() remplace _stats_lock et ai_stats sans prendre le verrou : un appel IA de
l'ancienne partie, déjà passé le contrôle `gen`, écrit dans les compteurs de la nouvelle."""
import os, sys, threading, time
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test", FAKE_AI="1", FAKE_AI_DELAY_S="5", IDLE_ABANDON_S="600")
sys.path.insert(0, os.getcwd())
import django; django.setup()
import game.session as gs
s = gs.GameSession()
s.start("owner", "Joueur")
old_gen = s._gen
orig, inside, go = gs._add_call, threading.Event(), threading.Event()
def slow_add(stats, model, tokens):          # simule une préemption juste après le contrôle `gen`
    inside.set(); go.wait(); return orig(stats, model, tokens)
gs._add_call = slow_add
t = threading.Thread(target=s._record_ai_call, args=(old_gen, "ancien-modele", {"total_tokens": 1234}))
t.start(); inside.wait()
s.start("owner", "Joueur")                   # le même joueur relance une partie
go.set(); t.join(); gs._add_call = orig
print("compteurs de la NOUVELLE partie :", s.ai_stats, "| badge de jour :", s._day_ai_stats)
s.abandon()
