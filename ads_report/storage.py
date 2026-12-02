"""Lettura e scrittura del report Excel."""
import os
from pathlib import Path

import pandas as pd

from .transform import COLONNE, riepilogo_mensile

FOGLIO_DATI = "Dati"
FOGLIO_RIEPILOGO = "Riepilogo mensile"


def leggi_storico(percorso: Path) -> pd.DataFrame:
    """Dati già salvati; DataFrame vuoto se il file non esiste ancora."""
    if not percorso.exists():
        return pd.DataFrame(columns=COLONNE)
    df = pd.read_excel(percorso, sheet_name=FOGLIO_DATI)
    df["data"] = pd.to_datetime(df["data"], errors="coerce").dt.date
    return df[df["data"].notna()][COLONNE]


def scrivi_report(dati: pd.DataFrame, percorso: Path) -> None:
    """Scrive su un file temporaneo e poi lo sostituisce a quello vero.

    Se la scrittura si interrompe a metà, o il file è aperto in Excel, il report precedente
    resta com'era.
    """
    percorso.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = percorso.with_name(percorso.stem + ".tmp.xlsx")
    try:
        with pd.ExcelWriter(temporaneo, engine="openpyxl") as writer:
            dati.to_excel(writer, index=False, sheet_name=FOGLIO_DATI)
            riepilogo_mensile(dati).to_excel(writer, index=False, sheet_name=FOGLIO_RIEPILOGO)
            foglio = writer.sheets[FOGLIO_DATI]
            for riga in range(2, len(dati) + 2):
                foglio.cell(row=riga, column=COLONNE.index("data") + 1).number_format = "yyyy-mm-dd"
                foglio.cell(row=riga, column=COLONNE.index("costo") + 1).number_format = "0.00"
            foglio.freeze_panes = "A2"
        os.replace(temporaneo, percorso)
    finally:
        temporaneo.unlink(missing_ok=True)
