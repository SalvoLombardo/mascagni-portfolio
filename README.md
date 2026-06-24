# Mascagni — Gestione Abbonamenti

Applicazione web per la gestione della campagna abbonamenti di un'associazione musicale: anagrafica soci, biglietti fisici, pagamenti, rubrica telefonica, eventi/prenotazioni e log delle attività.

> ℹ️ **Nota**: questo progetto è basato su un'applicazione realmente in uso da
> un'associazione culturale. Questa repository è una versione **demo per
> portfolio**: non contiene dati reali di soci né segreti — tutti i dati di
> esempio sono generati con [Faker](https://faker.readthedocs.io/).

---

## Panoramica

Applicazione Flask per gestire la **campagna abbonamenti** di un'associazione musicale. Ogni anno viene creata una campagna, si distribuiscono i biglietti fisici agli operatori, e gli operatori raccolgono abbonamenti dai soci.

**Concetto chiave**: un `Subscriber` (abbonato) è **unico e persistente** negli anni. Per ogni anno in cui si abbona, viene creata una `Subscription` separata. Un abbonato può saltare anni e tornare: si riusa il record esistente con una nuova sottoscrizione.

---

## Avvio rapido (locale, con dati finti)

```bash
# 1. clona il repo e crea/attiva un virtualenv
python -m venv venv
source venv/bin/activate     # su Windows: .\venv\Scripts\activate

# 2. installa le dipendenze
pip install -r requirements.txt

# 3. crea il file .env a partire dall'esempio
cp .env.example .env
# apri .env e personalizza SECRET_KEY (vedi commenti nel file)

# 4. applica le migrazioni (crea lo schema su SQLite o sul DB configurato)
flask db upgrade

# 5. (opzionale) genera un nuovo CSV di abbonati finti con Faker
python scripts/generate_fake_subscribers_csv.py

# 6. popola il database con i dati di esempio + account demo
python scripts/seed_from_csv.py

# 7. avvia l'app
python run.py
```

L'app sarà disponibile su `http://127.0.0.1:5000/`.

**Credenziali demo** (creato automaticamente dal seed):
- username: `admin_demo`
- password: `demo`

(vedi anche [`app/docs/DEMO CREDENTIAL.md`](app/docs/DEMO%20CREDENTIAL.md))

---

## Stack Tecnico

| Layer | Tecnologia |
|---|---|
| Framework | Flask 3.1.1 |
| ORM | Flask-SQLAlchemy 3.1.1 + SQLAlchemy 2.0 |
| Migrations | Flask-Migrate / Alembic |
| Auth | Flask-Login + Flask-Bcrypt |
| Forms | Flask-WTF + WTForms |
| Database | PostgreSQL (prod) / SQLite (fallback) |
| Export | Pandas + OpenPyXL + XlsxWriter |
| Grafici | Chart.js (via CDN) |
| Server | Gunicorn (prod), Flask dev server (dev) |
| Test | pytest + pytest-flask + pytest-mock |

---

## Struttura Directory

```
mascagni_demo/
├── app/
│   ├── __init__.py          # create_app(), registra blueprints
│   ├── models.py            # Tutti i modelli SQLAlchemy
│   ├── forms.py             # Definizioni WTForms
│   ├── extension.py         # Inizializzazione estensioni Flask (db, login_manager, bcrypt)
│   ├── decorators.py        # @admin_required
│   ├── admin/               # Blueprint admin (campanagna, ticket, operatori, log)
│   │   ├── routes.py
│   │   └── utils.py
│   ├── auth/                # Blueprint autenticazione + operatori
│   │   └── routes.py
│   ├── main/                # Blueprint principale (ricerca, lista abbonati, rubrica)
│   │   └── routes.py
│   ├── events/              # Blueprint eventi e prenotazioni
│   │   └── routes.py
│   ├── service/             # Logica di business (service layer)
│   │   ├── subscriber_service.py
│   │   ├── subscription_service.py
│   │   ├── admin_service.py
│   │   ├── activity_log.py
│   │   └── dashboard_service.py
│   ├── exporter/            # Esportazione Excel/CSV/VCF
│   │   └── export_utils.py
│   └── templates/           # Jinja2 HTML templates
├── migrations/              # Alembic migration files
├── tests/                   # Pytest test suite
├── scripts/                 # Script di utilità
├── config.py                # Config classes (Base, Development, Production)
├── run.py                   # Entry point sviluppo
├── requirements.txt
└── .env                     # Variabili d'ambiente (non committare)
```

---

## Modelli Database (`app/models.py`)

### `Operator` — Utenti del sistema
```
operator_id         PK
operator_username   unique
operator_password   bcrypt hash
operator_first_name
operator_last_name
operator_is_admin   Boolean  ← discrimina admin vs operatore normale
```
- Implementa `UserMixin` per Flask-Login
- Admin vede tutto; operatore normale vede solo i propri dati

### `Subscriber` — Abbonato (record anagrafico permanente)
```
subscriber_id
subscriber_first_name
subscriber_last_name
subscriber_phone_number   indexed
subscriber_note
```
- Relazione 1-a-molti con `Subscription`
- **Non si duplica**: se un abbonato torna in un anno successivo, si riusa questo record

### `SubscriptionCampaign` — Campagna annuale
```
campaign_id
campaign_year    Integer, unique  ← una sola campagna per anno
```
- Alla creazione auto-genera 300 `PhysicalTicket` (numerati 1-300)
- Ancora temporale per tutto il sistema

### `Subscription` — Sottoscrizione (abbonato × anno)
```
subscription_id
subscription_is_paid          Boolean
subscription_payment_method   'contanti' | 'bonifico' | 'non_pagato'
subscription_assigned_at      DateTime UTC
subscription_note
physical_ticket_id    FK → PhysicalTicket (nullable)
subscriber_id         FK → Subscriber
campaign_id           FK → SubscriptionCampaign
operator_id           FK → Operator (chi ha registrato)
```
- Vincolo unique su `(subscriber_id, campaign_id)`: un abbonato per campagna
- Questo è il record "di anno": contiene pagamento, ticket, operatore

### `PhysicalTicket` — Biglietto fisico cartaceo
```
physical_ticket_id
physical_ticket_number        Integer (1-300 per campagna)
physical_ticket_is_available  Boolean
assigned_to_operator_id       FK → Operator (nullable, chi lo ha in mano)
operator_id                   FK → Operator (chi lo ha creato/possiede)
campaign_id                   FK → SubscriptionCampaign
```
- Ciclo di vita: creato (disponibile) → assegnato a operatore → venduto (linked a Subscription, non disponibile) → restituito (disponibile di nuovo)

### `ActivityLog` — Audit trail
```
log_id
operator_id    FK → Operator
action         String (es. ADD_SUBSCRIBER, UPDATE_PAYMENT, ASSIGN_TICKETS...)
description    Text
target_id      Integer nullable (ID risorsa modificata)
target_type    String (es. 'Subscriber', 'Campaign', 'Event')
created_at     DateTime UTC
```

### `Event` e `Reservation` — Gestione concerti
```
Event:        event_id, event_name, event_date, created_at
Reservation:  reservation_id, spectator_first_name, spectator_last_name,
              num_seats, created_at, event_id FK, operator_id FK
```
- Delete su Event fa cascade su Reservation

---

## Funzionalità Principali

### 1. Aggiunta Abbonato (`auth/routes.py`)
**Flusso in due passi con sessione Flask:**
1. Operatore compila form → dati salvati in `session['pending_subscriber']`
2. Sistema controlla duplicati con fuzzy matching (SequenceMatcher, soglia 75%)
3. Se duplicati → pagina di conferma
4. Conferma → `save_new_subscriber_and_subscription()` in `subscriber_service.py`

**Sottoflussi:**
- *Nuovo abbonato*: crea `Subscriber` + `Subscription` in un'unica transazione
- *Abbonato esistente*: riusa `Subscriber`, crea solo nuova `Subscription`
- Se c'è un ticket disponibile assegnato all'operatore, lo collega subito

### 2. Gestione Pagamenti (`auth/routes.py`)
- Lista abbonati non pagati per anno corrente
- Admin vede tutti gli operatori; operatore vede solo i propri
- Aggiornamento: is_paid + metodo; validazione: se pagato → metodo ≠ 'non_pagato'

### 3. Gestione Campagna (`admin/routes.py`) — Solo Admin
- Crea campagna per anno corrente (genera automaticamente 300 ticket)
- Elimina campagna (disabilitato in DEMO_MODE; fa cascade su subscriptions e tickets)

### 4. Distribuzione Ticket (`admin/routes.py`) — Solo Admin
- Assegna range/singoli ticket a operatori (`assigned_to_operator_id`)
- Ritira ticket non venduti (libera `assigned_to_operator_id`)
- Vista riepilogativa tutti ticket per anno corrente

### 5. Ricerca Abbonati (`main/routes.py`)
- Ricerca per nome/cognome (gestisce inversioni nome-cognome)
- Operatore vede solo i propri; admin vede tutti
- Mostra dati subscription anno corrente

### 6. Report e Liste (`main/routes.py`)
- Lista abbonati per anno selezionato → esportabile in Excel
- Rubrica telefonica: abbonati con telefono per anno corrente
- Export: Excel, CSV WhatsApp (Google Contacts format), VCF nativo Android

### 7. Log Attività (`admin/routes.py`) — Solo Admin
- Lista paginata di tutte le azioni
- Filtrabile per operatore

### 8. Gestione Operatori (`admin/routes.py`) — Solo Admin
- Crea/elimina operatori
- Cambio password operatore

### 9. Eventi e Prenotazioni (`events/routes.py`)
- Admin crea/elimina eventi (nome + data)
- Tutti gli operatori possono fare prenotazioni (spettatori + posti)

### 10. Dashboard / Analytics (`admin/routes.py`) — Solo Admin
- Trend abbonamenti anno su anno (totale/pagati/non pagati)
- Pagato vs non pagato e distribuzione metodi di pagamento per anno selezionato
- Vista "soci storici": tutti gli abbonati di sempre + anni di abbonamento
- Vista "soci non rinnovati": confronto con l'anno precedente (retention/churn)
- Grafici realizzati con [Chart.js](https://www.chartjs.org/) (via CDN)

### 11. Privacy / GDPR (`admin/routes.py`) — Solo Admin
- **Export dati socio** (diritto di accesso, art. 15/20): scarica tutti i dati personali e lo
  storico abbonamenti di un socio in JSON
- **Anonimizzazione** (diritto all'oblio, art. 17): rimuove in modo irreversibile nome,
  telefono e note, **mantenendo** le `Subscription` per non falsare le statistiche aggregate
- Ogni accesso/export/anonimizzazione è tracciato su `ActivityLog` (`PII_VIEW`, `PII_EXPORT`,
  `PII_ERASURE`) — principio di accountability
- I soci anonimizzati sono esclusi da ricerca, duplicati e rubrica/SMS
- Anonimizzazione disabilitata in `DEMO_MODE`
- Dettagli di design: [`app/docs/PRIVACY_FEATURE_PLANNING.md`](app/docs/PRIVACY_FEATURE_PLANNING.md)

### 12. Tessera digitale QR + Check-in eventi (`main/routes.py`, `events/routes.py`)
- **Tessera socio (d1)**: pagina stampabile con QR fisso annuale; il QR codifica un URL di
  **verifica pubblica** firmato che mostra se l'abbonamento è valido per l'anno
- **Check-in evento (d2)**: ogni `Reservation` ha un QR; l'operatore lo inquadra con la
  fotocamera nativa → pagina di conferma → marca la presenza (con annulla); report presenze
- QR generati con [`qrcode`](https://pypi.org/project/qrcode/); token firmati con
  `itsdangerous` (`URLSafeTimedSerializer`) — **niente scanner JS**, nessuna libreria lato client
- Scadenze diverse per i due casi d'uso: tessera = fine anno; check-in = finestra evento
- Check-in tracciato su `ActivityLog` (`EVENT_CHECKIN` / `EVENT_CHECKIN_UNDO`)
- Dettagli di design: [`app/docs/QR_CHECKIN_FEATURE_PLANNING.md`](app/docs/QR_CHECKIN_FEATURE_PLANNING.md)

---

## Logiche di Business Chiave

### Scoping per Anno
La maggior parte delle query filtra per `datetime.now(timezone.utc).year`. Il campo `campaign_year` è il pivot.

### Controllo Accessi
```python
if not current_user.operator_is_admin:
    # filtra per current_user.operator_id
else:
    # vede tutto
```
Il decoratore `@admin_required` su route sensibili.

### Normalizzazione Input
- Nomi: `.strip().capitalize()`
- Telefono: `.replace(" ", "")` (rimuove spazi)
- Tutti i timestamp: `datetime.now(timezone.utc)` (sempre UTC, mai naive)

### Validazione Pagamento
Validatore custom in `AddSubscriberForm`:
- `is_paid=True` + `payment_method='non_pagato'` → errore form
- `is_paid=False` → forza automaticamente `'non_pagato'`

### Demo Mode
Flag `DEMO_MODE=true` in `.env` disabilita:
- Signup admin
- Eliminazione campagne
Utile per ambienti demo/presentazione.

---

## Configurazione e Variabili d'Ambiente

Tutte le variabili sono documentate con placeholder in [`.env.example`](.env.example). Copia il file in `.env` (ignorato da git) e personalizzalo.

| Variabile | Descrizione |
|---|---|
| `FLASK_ENV` | `development` o `production` |
| `SECRET_KEY` | Chiave sessione Flask (obbligatoria in prod) |
| `DATABASE_URL` | URI PostgreSQL o SQLite |
| `DEMO_MODE` | `true`/`false` — disabilita signup admin e cancellazione campagne |
| `SMSFACTOR_API_KEY` | Token API per invio SMS (opzionale, vedi [`app/docs/SMS_FEATURE_PLANNING.md`](app/docs/SMS_FEATURE_PLANNING.md)) |
| `SMS_SENDER` | Mittente SMS (opzionale) |
| `DIRETTIVO_PHONE_NUMBERS` | Numeri di test per invii SMS, separati da virgola (opzionale) |

Database sviluppo default: `postgresql://localhost:5432/mascagni_db`
Fallback: `sqlite:///app.db`

---

## Pattern di Codice Ricorrenti

### Service Layer
Le funzioni business logic stanno in `app/service/`. Le routes chiamano i service, mai la DB direttamente per logiche complesse.

```python
# Esempio in subscriber_service.py
def save_new_subscriber_and_subscription(data, is_new_subscriber):
    ...
    db.session.add(...)
    db.session.flush()   # ottieni ID prima del commit
    db.session.commit()
```

### Activity Logging (sempre nelle routes dopo commit)
```python
activity_log.log_activity(
    operator_id=current_user.operator_id,
    action="ADD_SUBSCRIBER",
    description="...",
    target_id=subscriber.subscriber_id,
    target_type="Subscriber"
)
```

### Export File (streaming da BytesIO)
```python
output = BytesIO()
df.to_excel(output, ...)
output.seek(0)
return send_file(output, as_attachment=True, download_name="file.xlsx")
```

---

## Export Formati Rubrica

| Formato | Uso | Note |
|---|---|---|
| Excel (.xlsx) | Archivio | Numero, Nome, Cognome |
| CSV WhatsApp | Import Google Contacts | Header Google, nome prefissato `Mascagni{anno} - Cognome Nome` |
| VCF | Import diretto Android | vCard 3.0, una card per abbonato |

---

## Test

```bash
pytest tests/
```
Test in `tests/` usano fixture Flask con database SQLite in-memory. Mock via `pytest-mock`.

---

## Comandi utili

```bash
python run.py     # avvia l'app (oppure: flask run)

flask db upgrade   # applica migrazioni
flask db migrate   # genera nuova migrazione dopo modifica modelli
```

## Dati di Esempio

I dati di test (abbonati, numeri di telefono, ecc.) sono **generati interamente con Faker**, non sono dati reali.

- [`scripts/generate_fake_subscribers_csv.py`](scripts/generate_fake_subscribers_csv.py) genera `scripts/abbonamenti_esempio.csv` con abbonati finti (nome, cognome, telefono, stato pagamento)
- [`scripts/seed_from_csv.py`](scripts/seed_from_csv.py) legge quel CSV e popola il database, creando anche l'account demo `admin_demo`

```bash
python scripts/generate_fake_subscribers_csv.py   # rigenera il CSV con nuovi dati finti
python scripts/seed_from_csv.py                   # popola il database
```

---

## Licenza

Distribuito sotto licenza MIT — vedi [LICENSE](LICENSE).
