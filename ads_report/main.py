"""Scarica le statistiche degli ultimi giorni e aggiorna il report Excel.

Uso:  python -m ads_report.main [--giorni 30]
"""
import argparse
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

from .client import AdsClient, ErroreApi
from .storage import leggi_storico, scrivi_report
from .transform import normalizza, unisci_con_storico

RADICE = Path(__file__).resolve().parents[1]
VARIABILI = ("ADS_API_URL", "ADS_CLIENT_ID", "ADS_CLIENT_SECRET", "ADS_ADVERTISER_ID")


def aggiorna(client: AdsClient, advertiser_id: str, percorso: Path, giorni: int, oggi: date) -> int:
    """Restituisce 0 se il report è aggiornato (o non c'era nulla da aggiornare), 1 in caso di errore."""
    inizio = oggi - timedelta(days=giorni)
    print(f"Estrazione dal {inizio} al {oggi}...")
    try:
        righe = client.statistiche(advertiser_id, inizio, oggi)
    except ErroreApi as errore:
        print(f"ERRORE: {errore}")
        print("Il report esistente non è stato modificato.")
        return 1
    if not righe:
        print(f"Nessun dato negli ultimi {giorni} giorni: report non modificato.")
        return 0

    nuovi = normalizza(righe)
    completo = unisci_con_storico(leggi_storico(percorso), nuovi, inizio)
    try:
        scrivi_report(completo, percorso)
    except PermissionError:
        print(f"ERRORE: {percorso.name} è aperto in Excel, chiudilo e rilancia.")
        return 1
    print(f"Report aggiornato: {len(nuovi)} righe nella finestra, {len(completo)} in totale ({percorso})")
    return 0


def main(argomenti: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--giorni", type=int, default=30, help="giorni da riscaricare a ogni esecuzione")
    parser.add_argument("--output", type=Path, default=RADICE / "output" / "report_advertising.xlsx")
    args = parser.parse_args(argomenti)

    load_dotenv(RADICE / ".env")
    mancanti = [v for v in VARIABILI if not os.getenv(v)]
    if mancanti:
        print(f"ERRORE: variabili mancanti nel file .env: {', '.join(mancanti)}")
        return 1

    client = AdsClient(os.environ["ADS_API_URL"], os.environ["ADS_CLIENT_ID"], os.environ["ADS_CLIENT_SECRET"])
    return aggiorna(client, os.environ["ADS_ADVERTISER_ID"], args.output, args.giorni, date.today())


if __name__ == "__main__":
    sys.exit(main())
