# Feature SMS — Sessione di Pianificazione

**Data**: 2026-06-04  
**Stato**: Implementazione completata. In attesa di primo test su account SMSFactor reale.  
**Provider scelto**: SMSFactor

---

## 1. Cos'è questa feature e perché serve

L'associazione musicale Mascagni vuole poter inviare SMS a tutti gli abbonati direttamente dall'applicazione, senza dover usare strumenti esterni. I messaggi tipici sono promemoria concerti e comunicazioni varie.

In passato l'associazione usava già un servizio SMS esterno (ehiweb.it), ma non integrato nell'app — era uno strumento separato.

---

## 2. Requisiti raccolti

### Funzionalità principale
- Endpoint per inviare un messaggio SMS a **tutti gli abbonati** dell'anno corrente + ExtraContact

### Funzionalità parallela di test
- Endpoint separato (o funzione separata) per inviare lo **stesso messaggio solo ai numeri del direttivo** dell'associazione
- Serve per verificare testo e mittente prima di fare l'invio reale a tutti
- **Decisione aperta**: dove sono salvati i numeri del direttivo? Non è ancora chiaro se siano già nel sistema (es. come `Operator`) o vadano gestiti separatamente

### Volume
- ~170 abbonati con numero di telefono + ExtraContact ≈ **~172 destinatari per invio**
- Frequenza: 1 SMS per concerto + 2-3 comunicazioni fuori stagione = **13-15 invii/anno**
- **Totale stimato: ~2.500 SMS/anno**

### Priorità di assistenza cliente
- Non è una priorità assoluta, ma avere un supporto decente è un plus

---

## 3. Infrastruttura esistente rilevante

La logica per recuperare i numeri di telefono **esiste già** in [phone_book_service.py](../service/phone_book_service.py):

- `get_sub_for_telephone_book(current_year)` — restituisce abbonati dell'anno + ExtraContact
- `get_extra_contacts()` — restituisce solo gli ExtraContact
- `get_phonebook_subscribers(current_year)` — versione filtrata (solo chi ha numero)

Modelli coinvolti: `Subscriber`, `Subscription`, `SubscriptionCampaign`, `ExtraContact`, `Operator`

`ActivityLog` esiste già ed è usato per tracciare le azioni nel sistema — potrebbe tornare utile per loggare gli invii SMS.

**Nota**: i numeri nel DB non sono in formato internazionale garantito. Andrà gestita la normalizzazione in `+39XXXXXXXXXX` al momento dell'invio.

---

## 4. Tema AGCOM — Mittente Personalizzato

### Cos'è
Dal 2023 (Delibera AGCOM 12/23/CIR), per inviare SMS con un **mittente alfanumerico** (es. "Mascagni") verso numeri italiani è obbligatoria la registrazione dell'alias nel database AGCOM. L'enforcement effettivo è scattato da marzo 2025.

### Come funziona in pratica
L'obbligo **non ricade direttamente sull'associazione**. Il meccanismo è:
1. Il provider SMS si iscrive come operatore autorizzato (ROC) presso AGCOM
2. L'associazione fornisce al provider i propri dati (P.IVA, codice fiscale, PEC, indirizzo) **una volta sola**
3. Il provider registra l'alias nel database AGCOM per conto dell'associazione (~2 giorni lavorativi)
4. L'associazione non interagisce mai direttamente con AGCOM

### Perché in passato con ehiweb funzionava senza fare nulla
Ci sono due spiegazioni plausibili:
- Si usava un **mittente numerico** (un numero di telefono, non un nome) → per i mittenti numerici non serve nessuna registrazione AGCOM
- ehiweb gestiva la registrazione automaticamente all'apertura dell'account senza che l'associazione se ne accorgesse (lo dicono esplicitamente nel loro Codice di Condotta)

### Le due opzioni per il mittente
| Opzione | Cosa vede il destinatario | Registrazione AGCOM |
|---|---|---|
| **Mittente alfanumerico** (es. "Mascagni") | Il nome dell'associazione | Sì — dati a ehiweb una volta, ci pensano loro (~2 gg) |
| **Mittente numerico** (numero assegnato dal provider) | Un numero di telefono | No — zero burocrazia |

**Decisione aperta**: quale mittente si vuole usare? Non è stata ancora presa questa scelta.

---

## 5. Confronto Provider SMS

Tutti i provider qui sotto **gestiscono la registrazione AGCOM per conto del cliente** (non devi farlo tu direttamente). Differiscono per costo, supporto e qualità dell'integrazione tecnica.

| Provider | Prezzo/SMS | Costo ~2.500 SMS/anno | Pacchetti | Assistenza | API / Docs |
|---|---|---|---|---|---|
| **ehiweb** | €0.062 (pack 2.500) | **~€155** | Da 200 a 100k crediti, nessuna scadenza, 25 SMS gratis per test | Italiana | API HTTP semplice, docs in italiano; no SDK Python ufficiale (~10 righe con `requests`) |
| **SMSFactor** | €0.046 | **~€115** | Da 1.000 SMS (€46), nessuna scadenza | Italiana + francese | REST API con esempi Python in docs; no SDK ufficiale ma ben documentata |
| **Esendex IT** | ~€0.048 | **~€120** | Prepagati, dettagli da richiedere | Italiana (ufficio in IT) | REST API, alcune librerie disponibili, documentazione discreta |
| **Skebby** | €0.087–€0.093 | **~€231** | Vari pack, nessuna scadenza, 100 SMS gratis per test API | Italiana | REST HTTP, docs in italiano; no SDK ufficiale (~10 righe con `requests`) |
| **Brevo** | ~€0.09–€0.10 | **~€225–€250** | Crediti da 100 in su, nessuna scadenza | Multi-lingua | **SDK Python ufficiale**, ottima documentazione |
| **Twilio** | ~€0.086 | **~€215** | Pay-as-you-go puro (nessun pacchetto) | Solo inglese | **SDK Python ufficiale**, la migliore documentazione in assoluto |

### Osservazioni emerse durante la discussione
- **ehiweb**: già usato dall'associazione in passato, zero attrito, il pacchetto da 2.500 SMS corrisponde quasi esattamente al volume annuo stimato
- **SMSFactor**: il più economico (~€40/anno in meno di ehiweb), provider francese ma con localizzazione italiana
- **Skebby**: italiano ma il più caro tra i provider italiani, nessun vantaggio evidente rispetto a ehiweb o Esendex
- **Brevo e Twilio**: i migliori lato codice/documentazione, ma più costosi per l'Italia; Twilio è solo in inglese
- **Infobip e Bird (MessageBird)**: scartati — enterprise-oriented, prezzi opachi, inadatti a questo volume

### Provider non ancora scelto
La scelta finale tra i provider non è stata fatta. I candidati principali emersi sono:
- **ehiweb** (continuità, italiano, prezzo medio)
- **SMSFactor** (più economico, buona API)

---

## 6. Decisioni architettonali prese

| Decisione | Scelta | Motivazione |
|---|---|---|
| **Provider** | SMSFactor | Più economico (~€115/anno), pacchetti senza scadenza, buona API, assistenza italiana |
| **Mittente** | Da decidere con l'associazione | Alfanumerico "Mascagni" (richiede AGCOM, più professionale) o numerico (zero burocrazia) |
| **Numeri direttivo** | Variabile d'ambiente `.env` | `Operator` non ha campo phone — nessuna migration necessaria |
| **Collocazione endpoint** | Blueprint `admin` esistente | Già protetta con `admin_required`, coerente con il resto |
| **Invio bulk** | Sincrono con API multi-recipient SMSFactor | SMSFactor accetta lista di destinatari in un'unica chiamata — nessun problema di latenza |

---

## 7. Note tecniche

- I numeri nel DB potrebbero non essere in formato internazionale — serve normalizzazione in `+39XXXXXXXXXX` prima dell'invio
- Un SMS standard è 160 caratteri; oltre si conta come 2 SMS (costo doppio) — l'UI dovrà avvisare
- `ActivityLog` già esistente con `log_activity()` — si usa per tracciare ogni invio (messaggio, numero destinatari, esito)
- `phone_book_service.py` già ha tutta la logica per recuperare i destinatari — il sms_service la riutilizzerà

---

## 8. Roadmap implementativa

### Step 1 — Configurazione variabili d'ambiente ✅
- [x] Aggiungere a `config.py`: `SMSFACTOR_API_KEY`, `SMS_SENDER`, `DIRETTIVO_PHONE_NUMBERS`

### Step 2 — `sms_service.py` ✅
- [x] Funzione `normalize_phone(number)` → converte in `+39XXXXXXXXXX`
- [x] Funzione `get_sms_recipients(current_year)` → riutilizza `phone_book_service`, applica normalizzazione
- [x] Funzione `send_sms(recipients, message)` → chiama API SMSFactor, gestisce errori

### Step 3 — Endpoint invio reale ✅
- [x] `POST /admin/main_admin/sms/send` — solo admin, riceve `message` via JSON
- [x] Logga su `ActivityLog` con action `SMS_SEND`

### Step 4 — Endpoint invio test (direttivo) ✅
- [x] `POST /admin/main_admin/sms/send-test` — legge numeri da `DIRETTIVO_PHONE_NUMBERS`
- [x] Logga su `ActivityLog` con action `SMS_TEST`

### Step 5 — UI ✅
- [x] Pagina dedicata `GET /admin/main_admin/sms` → `sms.html`
- [x] Link nella dashboard admin (`main_admin.html`)
- [x] Form con textarea per il messaggio
- [x] Contatore caratteri in tempo reale (avviso oltre 160)
- [x] Numero destinatari mostrato a pagina e sul bottone
- [x] Due bottoni: "Invia al direttivo (test)" e "Invia a tutti"
- [x] Feedback visivo AJAX (successo / errore) senza ricaricare la pagina
- [x] Conferma prima di ogni invio

---

## 9. Guida all'attivazione SMSFactor — cosa fare prima del primo test

### Nessuna carta di credito per iniziare

SMSFactor dà **10 SMS gratuiti** alla registrazione, senza richiedere una carta di credito. Sono sufficienti per il primo test via API.

### Passi nell'ordine

**1. Crea l'account**
- Vai su https://www.smsfactor.it/iscriviti
- Registrati con i dati dell'associazione
- Ricevi i 10 SMS gratuiti direttamente sull'account

**2. Genera il token API**
- Accedi alla dashboard su https://my.smsfactor.com
- Vai in **Sviluppatori → API Token** (https://my.smsfactor.com/developers/api-tokens)
- Crea un nuovo token e copialo
- Incollalo nel `.env` come `SMSFACTOR_API_KEY=<il token>`

**3. Il mittente durante i test**
- SMSFactor non assegna un numero di telefono fisso dedicato
- Finché non si registra il mittente alfanumerico "Mascagni" (vedi sotto), gli SMS escono con un **mittente numerico generico** assegnato dal sistema
- Per i test va benissimo così — lascia `SMS_SENDER=Mascagni` nel `.env` (verrà ignorato o usato come stringa se non ancora registrato; se dà errore, mettilo vuoto)
- La funzione "SMS TEST" della piattaforma web permette anche di inviare un SMS di anteprima al proprio numero **senza consumare crediti** — utile per verificare il testo prima di inviarlo via API

**4. Primo test via app**
- Con il token nel `.env` e i numeri del direttivo in `DIRETTIVO_PHONE_NUMBERS`, avvia l'app e vai su `/admin/main_admin/sms`
- Scrivi un messaggio di prova e clicca **"Invia al direttivo (test)"**
- Se arriva l'SMS, tutto funziona

**5. Acquisto crediti (quando pronti per il vero)**
- Pacchetto consigliato: **1.000 SMS a €46** per iniziare (poi 2.500 a €115 per la stagione)
- Si paga con carta di credito, PayPal o bonifico
- I crediti non scadono mai

**6. Registrazione mittente "Mascagni" (quando pronti)**
- Dashboard → **Account → International → Italy → Set up sender**
- Fornisci: P.IVA, codice fiscale, PEC e il nome "Mascagni" (max 11 caratteri)
- SMSFactor registra l'alias in AGCOM in ~48 ore lavorative e ti avvisa via email
- Aggiorna `SMS_SENDER=Mascagni` nel `.env` (probabilmente è già così)

### Riepilogo variabili `.env` da configurare

```
SMSFACTOR_API_KEY=<token da my.smsfactor.com/developers/api-tokens>
SMS_SENDER=Mascagni
DIRETTIVO_PHONE_NUMBERS=+39333...,+39347...
```
