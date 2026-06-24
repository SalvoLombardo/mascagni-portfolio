"""Service layer per la privacy / GDPR.

Copre i diritti dell'interessato applicabili al dominio:
- accesso/portabilità (art. 15, 20): export di tutti i dati del socio in JSON;
- cancellazione/oblio (art. 17): anonimizzazione irreversibile dei PII.

Vedi app/docs/PRIVACY_FEATURE_PLANNING.md per le decisioni di design (in particolare
perché si anonimizza invece di cancellare: preservare le Subscription per non falsare
le statistiche aggregate della dashboard).
"""
import json
from datetime import datetime, timezone
from io import BytesIO

from app.extension import db
from app.models import (
    Subscriber,
    Subscription,
    SubscriptionCampaign,
    PhysicalTicket,
    Operator,
)

# Valori usati per sostituire i PII al momento dell'anonimizzazione.
ANONYMIZED_FIRST_NAME = "Anonimizzato"


def _iso(value):
    """Serializza un datetime in ISO 8601, gestendo i None."""
    return value.isoformat() if value else None


def collect_subscriber_data(subscriber_id):
    """Raccoglie tutti i dati personali di un socio + tutte le sue Subscription.

    Ritorna un dict serializzabile (nessun I/O su file qui) o None se il socio non esiste.
    """
    subscriber = db.session.get(Subscriber, subscriber_id)
    if subscriber is None:
        return None

    rows = (
        db.session.query(
            SubscriptionCampaign.campaign_year,
            Subscription.subscription_is_paid,
            Subscription.subscription_payment_method,
            Subscription.subscription_assigned_at,
            Subscription.subscription_note,
            PhysicalTicket.physical_ticket_number,
            Operator.operator_username,
        )
        .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)
        .join(PhysicalTicket, Subscription.physical_ticket_id == PhysicalTicket.physical_ticket_id)
        .join(Operator, Subscription.operator_id == Operator.operator_id)
        .filter(Subscription.subscriber_id == subscriber_id)
        .order_by(SubscriptionCampaign.campaign_year)
        .all()
    )

    subscriptions = [
        {
            "year": year,
            "is_paid": is_paid,
            "payment_method": payment_method,
            "assigned_at": _iso(assigned_at),
            "note": note,
            "physical_ticket_number": ticket_number,
            "registered_by_operator": operator_username,
        }
        for (year, is_paid, payment_method, assigned_at, note, ticket_number, operator_username) in rows
    ]

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "subscriber": {
            "id": subscriber.subscriber_id,
            "first_name": subscriber.subscriber_first_name,
            "last_name": subscriber.subscriber_last_name,
            "phone_number": subscriber.subscriber_phone_number,
            "note": subscriber.subscriber_note,
            "consent_legal_basis": subscriber.consent_legal_basis,
            "consent_given_at": _iso(subscriber.consent_given_at),
            "is_anonymized": subscriber.is_anonymized,
            "anonymized_at": _iso(subscriber.anonymized_at),
        },
        "subscriptions": subscriptions,
    }


def export_subscriber_json(subscriber_id):
    """Serializza i dati del socio in un BytesIO JSON pronto per send_file.

    Ritorna None se il socio non esiste.
    """
    data = collect_subscriber_data(subscriber_id)
    if data is None:
        return None

    output = BytesIO()
    output.write(json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8"))
    output.seek(0)
    return output


def anonymize_subscriber(subscriber_id):
    """Anonimizza irreversibilmente i PII di un socio (diritto all'oblio).

    Azzera nome/telefono/note ma mantiene la riga Subscriber e tutte le Subscription,
    così i conteggi storici e la dashboard restano intatti.

    Ritorna False se il socio non esiste o è già anonimizzato (operazione idempotente).
    """
    subscriber = db.session.get(Subscriber, subscriber_id)
    if subscriber is None or subscriber.is_anonymized:
        return False

    subscriber.subscriber_first_name = ANONYMIZED_FIRST_NAME
    subscriber.subscriber_last_name = f"#{subscriber.subscriber_id}"
    subscriber.subscriber_phone_number = None
    subscriber.subscriber_note = None
    subscriber.is_anonymized = True
    subscriber.anonymized_at = datetime.now(timezone.utc)

    db.session.commit()
    return True
