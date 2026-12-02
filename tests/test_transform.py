from datetime import date

import pandas as pd
import pytest

from ads_report.main import aggiorna
from ads_report.storage import leggi_storico, scrivi_report
from ads_report.transform import COLONNE, normalizza, riepilogo_mensile, unisci_con_storico
from conftest import TOKEN, RispostaFinta


def riga(campagna, giorno, click=10, impression=1000, costo=5.0):
    return {"Campaign": campagna, "Day": giorno, "Clicks": click, "Displays": impression, "Cost": costo}


def tabella(*righe):
    return pd.DataFrame(righe, columns=COLONNE)


def test_normalizza_rinomina_e_converte():
    df = normalizza([riga("Brand", "2026-06-01T00:00:00", click="12", costo="4.567")])
    assert df.columns.tolist() == COLONNE
    assert df.loc[0, "data"] == date(2026, 6, 1)
    assert df.loc[0, "click"] == 12
    assert df.loc[0, "costo"] == pytest.approx(4.57)


def test_normalizza_scarta_date_non_valide_e_azzera_i_numeri_mancanti():
    df = normalizza([riga("Brand", "non una data"), riga("Brand", "2026-06-02", click=None)])
    assert len(df) == 1
    assert df.loc[0, "click"] == 0


def test_normalizza_colonna_mancante():
    with pytest.raises(ValueError, match="Displays"):
        normalizza([{"Campaign": "Brand", "Day": "2026-06-01", "Clicks": 1, "Cost": 1}])


def test_unione_sostituisce_la_finestra_e_conserva_il_resto():
    storico = tabella(
        ("Brand", date(2026, 5, 20), 1, 100, 1.0),      # prima della finestra: resta
        ("Brand", date(2026, 6, 1), 10, 1000, 5.0),     # nella finestra: sostituita
        ("Vecchia", date(2026, 6, 2), 7, 700, 3.0),     # nella finestra e non più nell'API: sparisce
    )
    nuovi = tabella(("Brand", date(2026, 6, 1), 8, 1000, 4.0))
    unito = unisci_con_storico(storico, nuovi, inizio_finestra=date(2026, 6, 1))
    assert unito[["campagna", "data", "click"]].values.tolist() == [
        ["Brand", date(2026, 5, 20), 1],
        ["Brand", date(2026, 6, 1), 8],
    ]


def test_unione_eseguita_due_volte_non_duplica():
    nuovi = tabella(("Brand", date(2026, 6, 1), 8, 1000, 4.0), ("Brand", date(2026, 6, 2), 9, 900, 4.5))
    una_volta = unisci_con_storico(tabella(), nuovi, date(2026, 6, 1))
    due_volte = unisci_con_storico(una_volta, nuovi, date(2026, 6, 1))
    pd.testing.assert_frame_equal(una_volta, due_volte)


def test_riepilogo_mensile_ctr_e_cpc():
    dati = tabella(
        ("Brand", date(2026, 6, 1), 10, 1000, 5.0),
        ("Brand", date(2026, 6, 2), 30, 1000, 15.0),
        ("Ferma", date(2026, 6, 1), 0, 0, 0.0),
    )
    riepilogo = riepilogo_mensile(dati).set_index("campagna")
    assert riepilogo.loc["Brand", "ctr_pct"] == pytest.approx(2.0)     # 40 click su 2.000 impression
    assert riepilogo.loc["Brand", "cpc"] == pytest.approx(0.5)         # 20 euro per 40 click
    assert pd.isna(riepilogo.loc["Ferma", "cpc"])                      # nessun click: niente divisione per zero


def test_scrittura_e_rilettura(tmp_path):
    percorso = tmp_path / "report.xlsx"
    dati = tabella(("Brand", date(2026, 6, 1), 10, 1000, 5.0))
    scrivi_report(dati, percorso)
    pd.testing.assert_frame_equal(leggi_storico(percorso).reset_index(drop=True), dati, check_dtype=False)
    assert not list(tmp_path.glob("*.tmp.xlsx"))


def test_storico_assente(tmp_path):
    assert leggi_storico(tmp_path / "manca.xlsx").empty


def test_se_api_fallisce_il_report_resta_intatto(tmp_path, crea_client):
    percorso = tmp_path / "report.xlsx"
    scrivi_report(tabella(("Brand", date(2026, 5, 1), 10, 1000, 5.0)), percorso)
    prima = percorso.read_bytes()

    client, _, _ = crea_client([TOKEN, RispostaFinta(400)])
    assert aggiorna(client, "1001", percorso, giorni=30, oggi=date(2026, 6, 30)) == 1
    assert percorso.read_bytes() == prima


def test_aggiornamento_completo(tmp_path, crea_client):
    percorso = tmp_path / "report.xlsx"
    scrivi_report(tabella(("Brand", date(2026, 5, 1), 10, 1000, 5.0),
                          ("Brand", date(2026, 6, 10), 1, 100, 1.0)), percorso)

    client, _, _ = crea_client([TOKEN, RispostaFinta(200, {"Rows": [riga("Brand", "2026-06-10", click=4)]})])
    assert aggiorna(client, "1001", percorso, giorni=30, oggi=date(2026, 6, 30)) == 0

    letto = leggi_storico(percorso)
    assert letto["data"].tolist() == [date(2026, 5, 1), date(2026, 6, 10)]
    assert letto["click"].tolist() == [10, 4]
