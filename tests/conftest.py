import sys
from pathlib import Path

import pytest
import requests

# Permette ai test di importare il pacchetto "ads_report" dalla radice del progetto
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ads_report.client import AdsClient  # noqa: E402


class RispostaFinta:
    def __init__(self, status_code, corpo=None):
        self.status_code = status_code
        self._corpo = corpo if corpo is not None else {}
        self.text = str(self._corpo)

    def json(self):
        return self._corpo


class SessioneFinta:
    """Restituisce in ordine le risposte preparate dal test e registra le chiamate ricevute."""

    def __init__(self, risposte):
        self.risposte = list(risposte)
        self.chiamate = []

    def post(self, url, **parametri):
        self.chiamate.append((url, parametri))
        risposta = self.risposte.pop(0)
        if isinstance(risposta, Exception):
            raise risposta
        return risposta

    def percorsi(self):
        return [url.rsplit("/", 1)[-1] for url, _ in self.chiamate]


TOKEN = RispostaFinta(200, {"access_token": "t1"})
TOKEN_2 = RispostaFinta(200, {"access_token": "t2"})
RIGA = {"Campaign": "Brand", "Day": "2026-06-01", "Clicks": 10, "Displays": 1000, "Cost": 4.5}


@pytest.fixture
def crea_client():
    """Client con sessione finta e attese registrate invece che eseguite."""
    def _crea(risposte, attese=(5, 15, 30)):
        sessione, attese_fatte = SessioneFinta(risposte), []
        client = AdsClient("http://api.test", "id", "segreto", session=sessione, attese=attese,
                           sleep=attese_fatte.append, log=lambda _: None)
        return client, sessione, attese_fatte
    return _crea


@pytest.fixture
def errore_di_rete():
    return requests.ConnectionError("connessione caduta")
