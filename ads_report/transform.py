"""Pulizia delle righe dell'API e unione con lo storico già salvato."""
from datetime import date

import pandas as pd

COLONNE = ["campagna", "data", "click", "impression", "costo"]
DA_API = {"Campaign": "campagna", "Day": "data", "Clicks": "click", "Displays": "impression", "Cost": "costo"}


def normalizza(righe: list[dict]) -> pd.DataFrame:
    """Rinomina le colonne, converte i tipi e scarta le righe senza una data valida."""
    df = pd.DataFrame(righe)
    mancanti = [c for c in DA_API if c not in df.columns]
    if mancanti:
        raise ValueError(f"colonne mancanti nella risposta dell'API: {mancanti}")

    df = df.rename(columns=DA_API)[COLONNE].copy()
    df["data"] = pd.to_datetime(df["data"], format="ISO8601", errors="coerce").dt.date
    df = df[df["data"].notna()]
    df["click"] = pd.to_numeric(df["click"], errors="coerce").fillna(0).astype(int)
    df["impression"] = pd.to_numeric(df["impression"], errors="coerce").fillna(0).astype(int)
    df["costo"] = pd.to_numeric(df["costo"], errors="coerce").fillna(0).round(2)
    return df.reset_index(drop=True)


def unisci_con_storico(storico: pd.DataFrame, nuovi: pd.DataFrame, inizio_finestra: date) -> pd.DataFrame:
    """Sostituisce per intero la finestra riscaricata e lascia intatto tutto ciò che viene prima.

    Le piattaforme pubblicitarie correggono i dati dei giorni recenti (click non validi,
    conversioni attribuite in ritardo): per questo la finestra non si aggiorna riga per riga ma
    si butta e si ricarica. Una campagna sparita dall'API in quei giorni sparisce anche dal report.
    """
    vecchi = storico[storico["data"] < inizio_finestra]
    parti = [df for df in (vecchi, nuovi) if not df.empty]     # pandas non vuole tabelle vuote nel concat
    unito = pd.concat(parti, ignore_index=True) if parti else nuovi.copy()
    unito = unito.drop_duplicates(subset=["campagna", "data"], keep="last")
    return unito.sort_values(["data", "campagna"]).reset_index(drop=True)


def riepilogo_mensile(dati: pd.DataFrame) -> pd.DataFrame:
    """Totali per mese e campagna con CTR (click su impression) e CPC (costo per click)."""
    df = dati.assign(mese=pd.to_datetime(dati["data"]).dt.strftime("%Y-%m"))
    riepilogo = df.groupby(["mese", "campagna"], as_index=False)[["click", "impression", "costo"]].sum()
    riepilogo["ctr_pct"] = (riepilogo["click"] / riepilogo["impression"].where(riepilogo["impression"] > 0) * 100).round(2)
    riepilogo["cpc"] = (riepilogo["costo"] / riepilogo["click"].where(riepilogo["click"] > 0)).round(2)
    return riepilogo
