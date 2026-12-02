from datetime import date

import pytest

from ads_report.client import ErroreApi, estrai_righe
from conftest import RIGA, TOKEN, TOKEN_2, RispostaFinta

DAL, AL = date(2026, 6, 1), date(2026, 6, 30)


def test_risposta_al_primo_tentativo(crea_client):
    client, sessione, attese = crea_client([TOKEN, RispostaFinta(200, {"Rows": [RIGA]})])
    assert client.statistiche("1001", DAL, AL) == [RIGA]
    assert sessione.percorsi() == ["token", "report"]
    assert attese == []


def test_il_504_viene_ritentato_con_attese_crescenti(crea_client):
    client, _, attese = crea_client([TOKEN, RispostaFinta(504), RispostaFinta(504), RispostaFinta(200, [RIGA])])
    assert client.statistiche("1001", DAL, AL) == [RIGA]
    assert attese == [5, 15]


def test_anche_un_errore_di_rete_viene_ritentato(crea_client, errore_di_rete):
    client, _, attese = crea_client([TOKEN, errore_di_rete, RispostaFinta(200, [RIGA])])
    assert client.statistiche("1001", DAL, AL) == [RIGA]
    assert attese == [5]


def test_token_scaduto_rinnovo_e_nuovo_tentativo_senza_attesa(crea_client):
    client, sessione, attese = crea_client([TOKEN, RispostaFinta(401), TOKEN_2, RispostaFinta(200, [RIGA])])
    assert client.statistiche("1001", DAL, AL) == [RIGA]
    assert sessione.percorsi() == ["token", "report", "token", "report"]
    assert attese == []
    assert sessione.chiamate[-1][1]["headers"]["Authorization"] == "Bearer t2"


def test_il_token_si_rinnova_al_massimo_due_volte(crea_client):
    risposte = [TOKEN, RispostaFinta(401), TOKEN, RispostaFinta(401), TOKEN, RispostaFinta(401)]
    client, _, _ = crea_client(risposte)
    with pytest.raises(ErroreApi, match="HTTP 401"):
        client.statistiche("1001", DAL, AL)


def test_un_400_non_viene_ritentato(crea_client):
    client, sessione, attese = crea_client([TOKEN, RispostaFinta(400, {"error": "advertiserId non valido"})])
    with pytest.raises(ErroreApi, match="non recuperabile"):
        client.statistiche("1001", DAL, AL)
    assert sessione.percorsi() == ["token", "report"]
    assert attese == []


def test_tentativi_esauriti(crea_client):
    client, sessione, attese = crea_client([TOKEN] + [RispostaFinta(503)] * 4)
    with pytest.raises(ErroreApi, match="dopo 4 tentativi"):
        client.statistiche("1001", DAL, AL)
    assert attese == [5, 15, 30]             # un primo tentativo più uno per ogni attesa


def test_autenticazione_fallita(crea_client):
    client, _, _ = crea_client([RispostaFinta(401)])
    with pytest.raises(ErroreApi, match="autenticazione fallita"):
        client.statistiche("1001", DAL, AL)


def test_il_token_viene_riusato_tra_una_chiamata_e_la_successiva(crea_client):
    client, sessione, _ = crea_client([TOKEN, RispostaFinta(200, [RIGA]), RispostaFinta(200, [RIGA])])
    client.statistiche("1001", DAL, AL)
    client.statistiche("1001", DAL, AL)
    assert sessione.percorsi() == ["token", "report", "report"]


def test_il_segreto_non_finisce_nei_messaggi_di_errore(crea_client):
    client, _, _ = crea_client([RispostaFinta(401)])
    with pytest.raises(ErroreApi) as errore:
        client.statistiche("1001", DAL, AL)
    assert "segreto" not in str(errore.value)


@pytest.mark.parametrize("payload", [[RIGA], {"Rows": [RIGA]}, {"rows": [RIGA]}, {"data": [RIGA]}])
def test_estrai_righe_accetta_le_forme_note(payload):
    assert estrai_righe(payload) == [RIGA]


def test_estrai_righe_forma_sconosciuta():
    assert estrai_righe({"risultato": "ok"}) == []
