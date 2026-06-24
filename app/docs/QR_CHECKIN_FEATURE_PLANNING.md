# Feature Tessera QR + Check-in Eventi — Sessione di Pianificazione

**Data**: 2026-06-24
**Stato**: ✅ Implementata (d1 tessera socio + d2 check-in evento: servizi, route, UI,
migration, test). Scanner via fotocamera nativa + URL firmate `itsdangerous`, come da §3.
**Track portfolio**: D — caso d'uso **fisico-digitale**, ottimo per screenshot/demo.

---

## 1. Cos'è questa feature e perché serve

Due bisogni reali ai concerti dell'associazione:
1. **Verificare i prenotati all'ingresso** — oggi si controlla a mano una lista cartacea di
   prenotazioni (`Reservation`): lento e senza traccia di chi è effettivamente entrato.
2. **Dare al socio una "tessera digitale"** — un'identità verificabile (QR) che attesti
   l'iscrizione dell'anno, invece della tessera cartacea numerata.

La feature genera **QR code** e introduce un **flusso di check-in** che registra le presenze.

---

## 2. ⚠️ Ruga di dominio — la feature sono DUE sotto-feature distinte

Nel modello attuale ([models.py](../models.py)):
- `Subscriber` / `Subscription` = il **socio** abbonato (nome, anno, pagamento, ticket fisico).
- `Reservation` = una **prenotazione a un evento**, con solo `spectator_first_name` /
  `spectator_last_name` / `num_seats`. **Non ha FK verso `Subscriber`**: chi prenota può non
  essere socio, e una prenotazione può valere più posti.

Quindi "QR + check-in" si scompone in:

| Sotto-feature | Entità | QR codifica | Cosa fa il check-in |
|---|---|---|---|
| **d1 — Tessera digitale socio** | `Subscription` (anno corrente) | identità socio | (nessun check-in: è una *carta d'identità* associativa) |
| **d2 — Check-in evento** | `Reservation` | la prenotazione | marca la prenotazione come "presente" |

Sono indipendenti e **possono essere implementate separatamente**.

### ✅ DECISO (2026-06-24): si fanno entrambe, separate

La distinzione concettuale è netta e mappa due figure diverse:

- **Socio (d1)** → ha un rapporto associativo continuativo. Riceve un **QR fisso valido tutto
  l'anno campagna** (la "tessera"): la sua identità di socio non cambia di evento in evento.
- **Spettatore pagante (d2)** → **non è socio**, paga il singolo evento. Riceve un **accesso
  temporaneo via QR** legato a *quella* prenotazione, che vale solo per *quell'* evento.

Questa differenza si riflette direttamente nella **scadenza dei token** (§9): tessera = fine
anno; check-in = fine evento. Le due sotto-feature si implementano in **due PR separate**.

---

## 3. Decisione di design chiave — Come funziona la scansione

**Da evitare**: uno scanner QR JavaScript dentro l'app (libreria tipo `html5-qrcode`, permessi
fotocamera nel browser, fragile in demo).

**Scelta**: il QR **codifica una URL firmata**. L'operatore inquadra il QR con la **fotocamera
nativa del telefono** → si apre l'URL nel browser → pagina di check-in che chiede conferma.
Zero scanner custom, zero dipendenze JS, funziona su qualsiasi telefono.

```
QR  →  https://<host>/events/checkin/<token>
       (token = itsdangerous, firmato, contiene reservation_id, scade dopo l'evento)
```

`itsdangerous` è **già** una dipendenza (arriva con Flask) — la usiamo per firmare i token,
stesso principio dei token self-service del Track C.

---

## 4. Dipendenze nuove

| Pacchetto | Perché | Note |
|---|---|---|
| `qrcode[pil]` | Generazione immagine QR | tira dentro `Pillow` |
| `Pillow` | Backend immagini per `qrcode` | dipendenza transitiva di `qrcode[pil]` |

Da aggiungere a [requirements.txt](../../requirements.txt). `itsdangerous` già presente.

---

## 5. Modello dati / Migration

### d2 — Check-in su `Reservation`
```python
checked_in     = db.Column(db.Boolean, nullable=False, default=False, index=True)
checked_in_at  = db.Column(db.DateTime(timezone=True))
checked_in_seats = db.Column(db.Integer)   # opzionale: presenti < num_seats (parziale)
```

### d1 — Tessera socio
Nessun campo obbligatorio nuovo: il QR della tessera codifica un token firmato che contiene
`subscriber_id` + `campaign_year`. Se in futuro si vuole un identificativo stampabile stabile
(tipo numero tessera), si valuterà allora — per ora il `subscriber_id` basta.

- **1 migration Alembic** per i campi `checked_in*` su `Reservation`.

---

## 6. Service layer

### `app/service/checkin_service.py` (d2)
```
generate_reservation_qr(reservation_id) -> BytesIO        # PNG del QR (URL firmata)
build_checkin_token(reservation_id) -> str                # itsdangerous, con scadenza
verify_checkin_token(token) -> reservation_id | None
do_checkin(reservation_id, seats=None) -> bool            # set checked_in/at, commit
get_event_attendance(event_id) -> {...}                   # prenotati vs presenti, totali posti
```

### `app/service/membership_card_service.py` (d1)
```
build_card_token(subscriber_id, year) -> str
verify_card_token(token) -> (subscriber_id, year) | None
generate_membership_qr(subscriber_id, year) -> BytesIO
```

QR generato in-memory (`BytesIO`) e servito con `send_file` — stesso pattern degli export
esistenti.

---

## 7. Route (blueprint `events` per d2, `main`/`events` per d1)

### d2 — Check-in evento
| Metodo | Path | Auth | Azione |
|---|---|---|---|
| GET | `/events/<id>/reservations/qr` | operatore loggato | Lista prenotazioni con QR stampabili |
| GET | `/events/reservation/<id>/qr.png` | operatore loggato | PNG del singolo QR |
| GET | `/events/checkin/<token>` | operatore loggato | Pagina conferma check-in (apre dal QR) |
| POST | `/events/checkin/<token>` | operatore loggato | Esegue il check-in, logga `EVENT_CHECKIN` |
| GET | `/events/<id>/attendance` | operatore loggato | Report presenze (prenotati vs presenti) |

### d1 — Tessera socio
| Metodo | Path | Auth | Azione |
|---|---|---|---|
| GET | `/subscriber/<id>/card` | admin/operatore | Tessera digitale (QR + dati socio anno corrente) |
| GET | `/subscriber/<id>/card/qr.png` | admin/operatore | PNG del QR tessera |

- Il check-in logga su `ActivityLog` (`EVENT_CHECKIN`) — accountability sulle presenze.
- **Demo mode**: il check-in si può lasciare attivo (è reversibile e non distrugge dati);
  va però gestito il fatto che il QR contiene l'host — in locale punterà a `127.0.0.1`.

---

## 8. UI

- **d2**: pagina "prenotazioni evento" con un QR per prenotazione (stampabile su foglio da
  tenere all'ingresso, oppure inviabile). Pagina di check-in semplice: nome spettatore, posti,
  bottone "Conferma presenza". Report presenze con contatore presenti/prenotati.
- **d1**: pagina tessera con QR grande + nome, cognome, anno, numero ticket fisico; stile
  "card", stampabile / screenshottabile.
- Badge "✓ Presente" sulle prenotazioni già checkate nella `reservation_list.html` esistente.

---

## 9. Sicurezza dei token

- Token firmati con `itsdangerous.URLSafeTimedSerializer` (chiave da `SECRET_KEY`).
- **Scadenza**: il token di check-in scade poco dopo la data evento (es. fine giornata);
  quello tessera scade a fine anno campagna.
- Il token è firmato ma **non segreto** (sta in un QR che chiunque può inquadrare): per questo
  l'azione di check-in resta dietro **login operatore** — il QR identifica *quale* prenotazione,
  non autorizza da solo. (Diverso dal Track C, dove il token È l'autorizzazione del socio.)
- Nessun ID sequenziale grezzo nell'URL: si passa sempre dal token firmato.

---

## 10. Decisioni aperte (da chiudere insieme)

1. ~~**Scope**: solo d2 o d1 + d2?~~ ✅ **DECISO (2026-06-24): entrambe, in due PR separate**
   (vedi §2). Socio = QR fisso annuale; spettatore pagante = accesso temporaneo per evento.
2. **Check-in parziale**: una `Reservation` ha `num_seats` ≥ 1. Gestiamo presenze parziali
   (3 su 4 posti) o solo "presente/assente"? → *proposta: presente/assente ora, parziale dopo.*
3. **Annulla check-in**: serve un "undo" del check-in (errore all'ingresso)? → *proposta: sì,
   semplice toggle, è reversibile e a basso rischio.*
4. **Dove vive la tessera (d1)**: pagina admin/operatore ora; in futuro dentro il **portale
   self-service (Track C)** così il socio se la apre da solo. → da coordinare con il piano C.

---

## 11. Roadmap implementativa

### Parte d2 — Check-in evento (nucleo)
- [ ] Migration: `checked_in`, `checked_in_at` (+ `checked_in_seats` se parziale) su `Reservation`
- [ ] `requirements.txt`: `qrcode[pil]`
- [ ] `checkin_service.py`: token build/verify, `generate_reservation_qr`, `do_checkin`,
      `get_event_attendance`
- [ ] Route: lista QR, qr.png, GET/POST checkin, attendance
- [ ] UI: pagina QR prenotazioni, pagina conferma check-in, report presenze, badge "Presente"
- [ ] Log `EVENT_CHECKIN` su `ActivityLog`
- [ ] Test

### Parte d1 — Tessera digitale socio
- [ ] `membership_card_service.py`: token + `generate_membership_qr`
- [ ] Route: `/subscriber/<id>/card`, `/subscriber/<id>/card/qr.png`
- [ ] UI: pagina tessera stampabile
- [ ] Test

---

## 12. Test (pytest)

- `build_checkin_token` / `verify_checkin_token`: round-trip ok; token scaduto → `None`;
  token manomesso → `None`.
- `do_checkin` setta `checked_in=True` + timestamp; secondo check-in idempotente (o toggle se
  previsto undo).
- `get_event_attendance`: conteggi prenotati/presenti/posti coerenti.
- Route check-in **richiede login operatore** (401/redirect se anonimo).
- `generate_reservation_qr` / `generate_membership_qr` restituiscono un PNG non vuoto.
- Log `EVENT_CHECKIN` scritto dopo il check-in.

---

## 13. Note

- Il QR codifica una **URL assoluta**: serve conoscere l'host. In locale → `127.0.0.1:5000`;
  in prod → dominio reale. Usare `url_for(..., _external=True)` o un `BASE_URL` da config.
- Niente scanner JS custom: si sfrutta la fotocamera nativa → meno superficie, più robusto in demo.
- Collegamento con altri track: la **tessera (d1)** è il candidato naturale da mostrare dentro
  il **portale self-service (Track C)**; il check-in (d2) riusa lo stesso pattern di token
  firmati di C.
