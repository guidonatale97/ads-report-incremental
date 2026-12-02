# ads-report-incremental

Estrazione giornaliera delle **statistiche di una piattaforma pubblicitaria via API** e aggiornamento incrementale di un report Excel: autenticazione OAuth2, tentativi ripetuti con attese crescenti, rinnovo del token scaduto e sostituzione della sola finestra di giorni riscaricata.

> Il progetto gira senza credenziali: `mock_api.py` è un server di prova che imita l'API, errori compresi.

## Il problema

Un report di advertising alimentato a mano con gli export della piattaforma si rompe in tre modi:

- **l'API non risponde**: gli endpoint di statistiche sono lenti e sotto carico restituiscono 504. Uno script che si ferma al primo errore lascia il report fermo a ieri;
- **i dati recenti cambiano**: click non validi e conversioni in ritardo vengono corretti per giorni. Aggiungere ogni mattina solo la giornata nuova lascia nel report numeri superati;
- **il file si rovina**: se la scrittura si interrompe a metà, o il file è aperto in Excel, si perde lo storico.

## Come funziona

```
 API (ADS_API_URL)
        │
  AdsClient.statistiche()      token OAuth2, retry su 408/429/5xx con attese 5-15-30-60-120 s,
        │                      rinnovo del token su 401, stop immediato sugli altri 4xx
        ▼
   normalizza()                nomi di colonna, tipi, righe senza data scartate
        │
 unisci_con_storico()          gli ultimi N giorni vengono sostituiti per intero,
        │                      tutto ciò che viene prima resta com'era
        ▼
  scrivi_report()              file temporaneo e poi sostituzione: fogli "Dati" e "Riepilogo mensile"
```

| File | Ruolo |
|---|---|
| `ads_report/client.py` | Client dell'API: autenticazione, tentativi, classificazione degli errori |
| `ads_report/transform.py` | Normalizzazione, unione con lo storico, riepilogo con CTR e CPC |
| `ads_report/storage.py` | Lettura dello storico e scrittura sicura del file Excel |
| `ads_report/main.py` | Punto di ingresso da riga di comando |
| `mock_api.py` | Server di prova con 504 iniziali e token a scadenza |
| `tests/` | Test con pytest: sessione HTTP finta, nessuna chiamata di rete |

## Come eseguirlo

Con Python 3.11, in due terminali:

```bash
pip install -r requirements.txt
cp .env.example .env
python mock_api.py --errori 1
```

```bash
python -m ads_report.main --giorni 30
```

Il report viene salvato in `output/report_advertising.xlsx`. La prima chiamata riceve un 504 e viene ritentata dopo 5 secondi; rilanciando il comando il report non cambia. I test si lanciano con `pytest`.

Per collegarlo a un'API vera vanno impostati nel file `.env` l'indirizzo e le credenziali, e adattati in `client.py` i percorsi e i nomi dei campi della richiesta.

## Scelte tecniche

- **Errori divisi in tre famiglie**: temporanei (408, 429, 5xx, rete) da ritentare con attesa; 401 da risolvere rinnovando il token e riprovando subito; gli altri 4xx sono errori della richiesta e fermano tutto al primo colpo, perché ritentare non cambierebbe la risposta.
- **Finestra sostituita per intero**: gli ultimi 30 giorni vengono cancellati e ricaricati. Così le correzioni della piattaforma entrano nel report e rilanciare lo script due volte dà lo stesso risultato.
- **Il report si tocca solo a estrazione riuscita**: se l'API fallisce o non restituisce righe il file resta identico, e un test lo verifica byte per byte.
- **Scrittura su file temporaneo**: il report vero viene sostituito solo quando quello nuovo è completo.
- **Attese e sessione HTTP iniettate**: nei test le attese vengono registrate invece che eseguite e le risposte dell'API sono preparate a mano. I 25 test girano in meno di un secondo e coprono i casi difficili da riprodurre dal vivo, come il token che scade a metà dei tentativi.
- **Credenziali solo da variabili d'ambiente**: nessun valore predefinito nel codice, e un test controlla che il segreto non compaia nei messaggi di errore.

## Possibili miglioramenti

- Più piattaforme con la stessa interfaccia, per avere un solo report di costo.
- Salvataggio su database al posto di Excel, con la stessa logica di sostituzione della finestra.
- Rispetto dell'intestazione `Retry-After` quando l'API la invia.
- Notifica via email quando i tentativi si esauriscono.
