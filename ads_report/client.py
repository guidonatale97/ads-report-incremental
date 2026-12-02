"""Client per un'API di statistiche pubblicitarie con autenticazione OAuth2 (client credentials).

L'endpoint delle statistiche è sincrono e sotto carico risponde spesso con 504: ogni chiamata
viene quindi ritentata con attese crescenti. Il token ha una scadenza breve e può scadere
proprio durante i tentativi: in quel caso viene rinnovato e la chiamata riparte subito.
"""
import time
from datetime import date

import requests

ATTESE_PREDEFINITE = (5, 15, 30, 60, 120)        # secondi prima di ogni nuovo tentativo
STATI_TEMPORANEI = {408, 429, 500, 502, 503, 504}
MAX_RINNOVI_TOKEN = 2


class ErroreApi(RuntimeError):
    """L'API non ha restituito i dati: errore definitivo oppure tentativi esauriti."""


class AdsClient:
    def __init__(self, base_url: str, client_id: str, client_secret: str, *,
                 session: requests.Session | None = None, attese=ATTESE_PREDEFINITE,
                 sleep=time.sleep, timeout: int = 120, log=print):
        self.base_url = base_url.rstrip("/")
        self._client_id = client_id
        self._client_secret = client_secret
        self._session = session or requests.Session()
        self._attese = tuple(attese)
        self._sleep = sleep
        self._timeout = timeout
        self._log = log
        self._token: str | None = None

    def _rinnova_token(self) -> None:
        risposta = self._session.post(
            f"{self.base_url}/oauth2/token",
            data={"client_id": self._client_id, "client_secret": self._client_secret,
                  "grant_type": "client_credentials"},
            timeout=self._timeout,
        )
        if risposta.status_code != 200:
            raise ErroreApi(f"autenticazione fallita (HTTP {risposta.status_code})")
        token = risposta.json().get("access_token")
        if not token:
            raise ErroreApi("la risposta di autenticazione non contiene access_token")
        self._token = token

    def statistiche(self, advertiser_id: str, dal: date, al: date) -> list[dict]:
        """Statistiche giornaliere per campagna nel periodo, estremi inclusi."""
        corpo = {
            "advertiserId": advertiser_id,
            "startDate": dal.isoformat(),
            "endDate": al.isoformat(),
            "dimensions": ["Campaign", "Day"],
            "metrics": ["Clicks", "Displays", "Cost"],
            "currency": "EUR",
        }
        if self._token is None:
            self._rinnova_token()

        ultimo_errore = "nessuna risposta"
        rinnovi = 0
        attese = iter(self._attese)
        tentativo = 0
        while True:
            tentativo += 1
            try:
                risposta = self._session.post(
                    f"{self.base_url}/statistics/report", json=corpo,
                    headers={"Authorization": f"Bearer {self._token}"}, timeout=self._timeout,
                )
            except requests.RequestException as errore:
                ultimo_errore = f"errore di rete ({type(errore).__name__})"
            else:
                if risposta.status_code == 200:
                    return estrai_righe(risposta.json())
                ultimo_errore = f"HTTP {risposta.status_code}"
                if risposta.status_code == 401 and rinnovi < MAX_RINNOVI_TOKEN:
                    rinnovi += 1
                    self._log(f"  tentativo {tentativo}: token scaduto, lo rinnovo")
                    self._rinnova_token()
                    continue                       # il token nuovo si prova subito, senza attesa
                if risposta.status_code not in STATI_TEMPORANEI:
                    # Richiesta sbagliata o permessi mancanti: ritentare non cambia la risposta.
                    raise ErroreApi(f"errore non recuperabile: {ultimo_errore} {risposta.text[:200]}".strip())

            attesa = next(attese, None)
            if attesa is None:
                raise ErroreApi(f"nessun dato dopo {tentativo} tentativi, ultimo errore: {ultimo_errore}")
            self._log(f"  tentativo {tentativo}: {ultimo_errore}, riprovo tra {attesa}s")
            self._sleep(attesa)


def estrai_righe(payload) -> list[dict]:
    """Le versioni dell'API restituiscono le righe in forme diverse: lista, {"Rows": [...]}, {"data": [...]}."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for chiave in ("Rows", "rows", "Data", "data"):
            if isinstance(payload.get(chiave), list):
                return payload[chiave]
    return []
