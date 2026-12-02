"""Server di prova che imita un'API pubblicitaria, per far girare il progetto senza credenziali.

Uso:  python mock_api.py [--porta 8765] [--errori 1] [--scadenza-token 3]

Riproduce i due comportamenti che il client deve saper gestire: le prime chiamate alle
statistiche rispondono 504, e il token scade dopo poche richieste. I numeri sono generati a
partire dalla data, quindi la stessa giornata restituisce sempre gli stessi valori.
"""
import argparse
import json
import random
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

CAMPAGNE = ["Brand", "Prospecting", "Retargeting"]
stato = {"errori_rimasti": 0, "scadenza_token": 0, "token": None, "usi_token": 0, "emessi": 0}


def righe_del_periodo(dal: date, al: date) -> list[dict]:
    righe = []
    giorno = dal
    while giorno <= al:
        for campagna in CAMPAGNE:
            rnd = random.Random(f"{giorno}{campagna}")
            impression = rnd.randint(4_000, 30_000)
            click = round(impression * rnd.uniform(0.004, 0.02))
            righe.append({"Campaign": campagna, "Day": giorno.isoformat(), "Clicks": click,
                          "Displays": impression, "Cost": round(click * rnd.uniform(0.25, 0.9), 2)})
        giorno += timedelta(days=1)
    return righe


class Gestore(BaseHTTPRequestHandler):
    def _rispondi(self, codice: int, corpo) -> None:
        dati = json.dumps(corpo).encode()
        self.send_response(codice)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)

    def do_POST(self):
        corpo = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()

        if self.path == "/oauth2/token":
            campi = parse_qs(corpo)
            if campi.get("client_id") != ["demo-client"] or campi.get("client_secret") != ["demo-secret"]:
                return self._rispondi(401, {"error": "invalid_client"})
            stato["emessi"] += 1
            stato["token"], stato["usi_token"] = f"token-{stato['emessi']}", 0
            return self._rispondi(200, {"access_token": stato["token"], "expires_in": 900})

        if self.path == "/statistics/report":
            if self.headers.get("Authorization") != f"Bearer {stato['token']}":
                return self._rispondi(401, {"error": "invalid_token"})
            stato["usi_token"] += 1
            if stato["scadenza_token"] and stato["usi_token"] > stato["scadenza_token"]:
                stato["token"] = None
                return self._rispondi(401, {"error": "token_expired"})
            if stato["errori_rimasti"] > 0:
                stato["errori_rimasti"] -= 1
                return self._rispondi(504, {"error": "gateway_timeout"})
            richiesta = json.loads(corpo)
            dal, al = date.fromisoformat(richiesta["startDate"]), date.fromisoformat(richiesta["endDate"])
            return self._rispondi(200, {"Rows": righe_del_periodo(dal, al)})

        self._rispondi(404, {"error": "not_found"})

    def log_message(self, formato, *argomenti):
        print(f"[mock] {self.command} {self.path} -> {argomenti[1]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--porta", type=int, default=8765)
    parser.add_argument("--errori", type=int, default=1, help="quante chiamate alle statistiche falliscono con 504")
    parser.add_argument("--scadenza-token", type=int, default=0, help="richieste dopo cui il token scade (0 = mai)")
    args = parser.parse_args()
    stato["errori_rimasti"], stato["scadenza_token"] = args.errori, args.scadenza_token
    print(f"Server di prova su http://127.0.0.1:{args.porta} (Ctrl+C per fermarlo)")
    HTTPServer(("127.0.0.1", args.porta), Gestore).serve_forever()


if __name__ == "__main__":
    main()
