# Feature Privacy / GDPR — Sessione di Pianificazione

**Data**: 2026-06-24
**Stato**: ✅ Implementata (export JSON + anonimizzazione + logging PII + filtri a valle +
test). Roadmap step 1–5 completati; PDF (step 6) non fatto, come da decisione "solo JSON".
**Track portfolio**: A — "compliance & maturità operativa" (differenzia Mascagni dai due
progetti AI del portfolio, allineandolo al pivot verso cloud security / conformità EU).

---

## 1. Cos'è questa feature e perché serve

Mascagni tratta **dati personali di soci reali**: nome, cognome, numero di telefono e una
nota in testo libero (`subscriber_note`) usata per disambiguare omonimi — che può contenere
dettagli sensibili ("il barbiere", "quello malato", ecc.). Oggi l'app **non ha nessuna
funzione di privacy**: non c'è modo di esportare i dati di un socio su richiesta, non c'è un
diritto all'oblio, non c'è traccia di una base giuridica del trattamento.

Un'associazione che gestisce questi dati è **titolare del trattamento** ai sensi del GDPR e
deve poter rispondere alle richieste degli interessati. Questa feature copre i diritti
dell'interessato applicabili al dominio:

| Diritto GDPR | Articolo | Cosa implementiamo |
|---|---|---|
| Accesso / Portabilità | Art. 15, 20 | Export di **tutti** i dati di un socio (JSON; PDF opzionale) |
| Cancellazione / Oblio | Art. 17 | **Anonimizzazione** del socio (non hard-delete — vedi §4) |
| Limitazione conservazione | Art. 5(1)(e) | Anonimizzazione automatica per retention → **rimandata al Track B** (scheduler) |
| Accountability | Art. 5(2) | Log di ogni accesso/export/cancellazione PII su `ActivityLog` |

> **Nota onestà**: in demo (repo pubblico) i dati sono finti (Faker). La feature ha comunque
> senso reale perché è pensata per il **pilota di produzione** dove i dati sono veri. In demo
> dimostra la competenza, in prod serve davvero.

---

## 2. Requisiti raccolti

### Funzionalità principali
- **Export dati socio**: dato un `subscriber_id`, raccogliere e restituire tutti i dati
  personali e tutte le `Subscription` collegate, in formato leggibile/macchina (JSON).
- **Anonimizzazione socio** ("diritto all'oblio"): rimuovere i PII del socio mantenendo
  l'integrità referenziale e le statistiche aggregate (conteggi abbonamenti per anno).
- **Base giuridica / consenso**: campo sul `Subscriber` che registra su quale base si tratta
  il dato (es. consenso, esecuzione di un contratto associativo) e quando.
- **Accountability**: ogni operazione PII (visualizzazione export, export, anonimizzazione)
  va loggata su `ActivityLog`.

### Vincoli
- Solo **Admin** può esportare/anonimizzare (decoratore `@admin_required` già esistente).
- L'anonimizzazione è **irreversibile** e in **DEMO_MODE va disabilitata** (come la
  cancellazione campagna), per non rovinare il dataset demo.
- Non deve rompere: vincolo unique `(subscriber_id, campaign_id)` su `Subscription`, il fatto
  che `Subscription.physical_ticket_id` è `NOT NULL`, e le viste dashboard (soci storici,
  retention/churn) che contano le subscription.

---

## 3. Infrastruttura esistente rilevante

- [activity_log_service.py](../service/activity_log_service.py) — `log_activity(operator_id,
  action, description, target_id, target_type)`. **Non committa**: lo fa la route dopo
  l'operazione (pattern già usato ovunque).
- [subscriber_service.py](../service/subscriber_service.py) — già contiene query per
  recuperare un socio e le sue subscription (`get_subscriber_and_current_physical_ticket`,
  ecc.). Punto naturale dove agganciare il recupero dati per l'export.
- [exporter/subscriber_exporter.py](../exporter/subscriber_exporter.py) — pattern di export
  file via `BytesIO` + `send_file` già consolidato (Excel/CSV/VCF). Lo riusiamo per il JSON
  scaricabile (e per il PDF se lo facciamo).
- Decoratore [`@admin_required`](../decorators.py) e guardia `DEMO_MODE`
  (`current_app.config["DEMO_MODE"]`) già in uso in [admin/routes.py](../admin/routes.py).

Modelli coinvolti: `Subscriber`, `Subscription`, `SubscriptionCampaign`, `PhysicalTicket`,
`ActivityLog`.

---

## 4. Decisione di design chiave — Anonimizzazione vs Cancellazione

Questo è il cuore della feature ed è anche il talking point più forte.

**Problema**: un hard-delete del `Subscriber` (e a cascata delle sue `Subscription`)
distruggerebbe le statistiche storiche ("nel 2023 abbiamo avuto 187 abbonati") e
falserebbe retention/churn. Ma il GDPR chiede che il dato personale non sia più
attribuibile all'interessato.

**Soluzione scelta — Anonimizzazione (pseudo-cancellazione)**:
- Si **mantengono** le righe `Subscriber` e `Subscription` (così i conteggi restano corretti).
- Si **azzerano i PII** sul `Subscriber`:
  - `subscriber_first_name` → `"Anonimizzato"`
  - `subscriber_last_name` → `"#<subscriber_id>"` (mantiene unicità visiva, nessun PII)
  - `subscriber_phone_number` → `NULL`
  - `subscriber_note` → `NULL`
- Si imposta un flag **`is_anonymized = True`** + `anonymized_at` (timestamp UTC).
- Le `Subscription` restano (conteggi, ticket, metodo di pagamento) — il pagamento non è un
  PII direttamente identificante una volta staccato nome/telefono.
- Effetti a valle: il socio anonimizzato **sparisce da rubrica/export SMS** (niente telefono)
  e va **escluso dalle ricerche per nome** e dai destinatari (filtro `is_anonymized == False`).

**Perché è un buon punto a CV**: dimostra di aver capito la differenza tra *cancellazione* e
*anonimizzazione*, e il trade-off tra diritto all'oblio e integrità statistica — non un banale
`DELETE`.

---

## 5. Modello dati / Migration

Aggiunte a `Subscriber` (in [models.py](../models.py)):

```python
# Base giuridica del trattamento
consent_legal_basis = db.Column(db.String(50))      # es. 'consenso' | 'contratto_associativo'
consent_given_at    = db.Column(db.DateTime(timezone=True))

# Anonimizzazione (diritto all'oblio)
is_anonymized = db.Column(db.Boolean, nullable=False, default=False, index=True)
anonymized_at = db.Column(db.DateTime(timezone=True))
```

- **1 migration Alembic** (`flask db migrate -m "privacy: consent + anonymization fields"`).
- `is_anonymized` indicizzato perché entra in molti filtri WHERE.
- Default `False` retro-compatibile con i record esistenti.

Nessuna modifica a `Subscription`/`PhysicalTicket`.

---

## 6. Service layer — nuovo `privacy_service.py`

```
app/service/privacy_service.py
├── collect_subscriber_data(subscriber_id) -> dict
│     # raccoglie Subscriber + tutte le Subscription (con anno campagna, pagamento,
│     # ticket number, operatore) in un dict serializzabile. NIENTE I/O di file qui.
│
├── export_subscriber_json(subscriber_id) -> BytesIO
│     # serializza collect_subscriber_data() in JSON indentato, pronto per send_file.
│
└── anonymize_subscriber(subscriber_id) -> bool
      # applica §4: azzera PII, set is_anonymized/anonymized_at, db.session.commit().
      # ritorna False se subscriber inesistente o già anonimizzato.
```

Il PDF (opzionale) sta in `exporter/` per coerenza, non nel service.

---

## 7. Route (blueprint `admin`)

Tutte protette `@admin_required` + guardia `DEMO_MODE` sulle operazioni distruttive.

| Metodo | Path | Azione | Log action |
|---|---|---|---|
| GET | `/admin/privacy/subscriber/<id>` | Pagina riepilogo dati socio + bottoni | `PII_VIEW` |
| GET | `/admin/privacy/subscriber/<id>/export.json` | Download JSON dati socio | `PII_EXPORT` |
| POST | `/admin/privacy/subscriber/<id>/anonymize` | Anonimizza (conferma obbligatoria) | `PII_ERASURE` |

- L'anonimizzazione richiede conferma esplicita (pagina di conferma, come il flusso duplicati).
- Logging **dopo** l'operazione, poi `db.session.commit()` (pattern esistente).

---

## 8. UI

- Una pagina `privacy_subscriber.html`: dati del socio, elenco anni di abbonamento, due
  bottoni — "Esporta dati (JSON)" e "Anonimizza (irreversibile)".
- Bottone "Anonimizza" disabilitato/grigio se `DEMO_MODE` o se già anonimizzato, con avviso.
- Link d'ingresso dai risultati di ricerca socio e/o dalla scheda socio (admin).
- Badge "Anonimizzato" sui soci già trattati, ovunque compaiano in liste admin.

---

## 9. Filtri da aggiornare (effetti a valle dell'anonimizzazione)

Punti del codice esistente da rivedere per escludere i soci anonimizzati:
- Ricerca per nome ([subscriber_service.py](../service/subscriber_service.py)
  `find_subscriber_by_operator`, `build_name_filter`).
- Destinatari rubrica/SMS ([phone_book_service.py](../service/phone_book_service.py)) — già
  filtrano per "ha telefono", e l'anonimizzazione mette il telefono a `NULL`, quindi cadono
  fuori in automatico (da verificare con un test).
- Find duplicates: i record anonimizzati non devono comparire come possibili duplicati.

---

## 10. Decisioni aperte (da chiudere insieme)

1. ~~**Formato export**: JSON o anche PDF?~~ ✅ **DECISO (2026-06-24): solo JSON per ora.**
   Nessuna dipendenza nuova; il PDF resta un possibile step futuro.
2. **Base giuridica**: la mettiamo retroattivamente sui soci esistenti (valore di default) o
   solo sui nuovi inserimenti? → *proposta: default `contratto_associativo` sui nuovi, campo
   editabile.*
3. **Granularità del consenso**: un singolo campo base-giuridica basta, o serve distinguere
   consensi separati (es. invio SMS vs trattamento ordinario)? Il consenso SMS si lega al
   Track B (reminder automatici). → *proposta: campo singolo ora, granularità dopo se serve.*

---

## 11. Roadmap implementativa

### Step 1 — Modello + migration
- [ ] Aggiungere i 4 campi a `Subscriber`
- [ ] `flask db migrate` + `flask db upgrade`

### Step 2 — `privacy_service.py`
- [ ] `collect_subscriber_data()`
- [ ] `export_subscriber_json()`
- [ ] `anonymize_subscriber()`

### Step 3 — Route admin + logging
- [ ] GET riepilogo, GET export.json, POST anonymize (con conferma + DEMO_MODE guard)
- [ ] `log_activity` con `PII_VIEW` / `PII_EXPORT` / `PII_ERASURE`

### Step 4 — UI
- [ ] `privacy_subscriber.html` + link d'ingresso + badge "Anonimizzato"

### Step 5 — Filtri a valle
- [ ] Escludere `is_anonymized == True` da ricerca, duplicati, destinatari

### Step 6 — (opzionale) PDF export

---

## 12. Test (pytest, come la suite esistente)

- `export_subscriber_json` contiene tutte le subscription del socio e nessun campo mancante.
- `anonymize_subscriber` azzera i PII, setta il flag, **preserva** numero e dati delle
  `Subscription` (conteggio invariato).
- Un socio anonimizzato **non** compare nella ricerca per nome né tra i destinatari SMS.
- Anonimizzazione bloccata in `DEMO_MODE` (route ritorna redirect + flash, nessuna modifica).
- `ActivityLog` registra l'azione corretta dopo ogni operazione.
- Doppia anonimizzazione → `anonymize_subscriber` ritorna `False`, nessun effetto.

---

## 13. Note

- L'anonimizzazione è irreversibile **by design** (è il punto): nessun "undo".
- In `DEMO_MODE` l'operazione è disabilitata ma la **pagina e l'export restano visitabili**
  (utili per la demo/screenshot).
- Collegamento con altri track: la **retention automatica** (anonimizzazione dopo N anni di
  inattività) è un job schedulato → vive nel **Track B**. Il **portale self-service** (Track C)
  potrà in futuro permettere al socio di richiedere export/cancellazione da sé via token.
