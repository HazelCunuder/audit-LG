"""Contre-audit PERF-01 : l'échéance de 20 s d'un tour tient-elle face à une réponse HTTP
envoyée au compte-gouttes ? Serveur LOCAL (127.0.0.1), aucun appel vers un fournisseur réel.
Le délai `requests` (8 s) porte sur chaque lecture, pas sur la durée totale.
"""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.getcwd())
from agents.client import GroqClient, TurnDeadlineClient  # noqa: E402

DRIP_S = float(sys.argv[1]) if len(sys.argv) > 1 else 4.0
DRIPS = int(sys.argv[2]) if len(sys.argv) > 2 else 10
BODY = json.dumps({
    "choices": [{"message": {"content": json.dumps({"message": "Bonjour.", "action": None})},
                 "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
}).encode()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(BODY)))
        self.end_headers()
        for i in range(DRIPS):  # un octet toutes les DRIP_S secondes, sous le délai de lecture de 8 s
            self.wfile.write(BODY[i:i + 1])
            self.wfile.flush()
            time.sleep(DRIP_S)
        self.wfile.write(BODY[DRIPS:])

    def log_message(self, *a):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()


class LocalGroq(GroqClient):
    URL = f"http://127.0.0.1:{server.server_address[1]}/v1/chat/completions"


client = TurnDeadlineClient(LocalGroq(api_key="cle-factice", models=["openai/gpt-oss-20b"]))
start = time.monotonic()
try:
    out = client.complete("system", "user")
except Exception as exc:  # noqa: BLE001
    out = f"échec {type(exc).__name__}"
elapsed = time.monotonic() - start
print(f"Tour d'IA avec réponse au compte-gouttes ({DRIPS} octets toutes les {DRIP_S:.0f} s) : "
      f"{elapsed:.1f} s (échéance annoncée : 20 s) ; résultat : {out!r:.60}")
server.shutdown()
