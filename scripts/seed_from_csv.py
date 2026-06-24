import csv
from datetime import datetime, timezone

from flask_bcrypt import Bcrypt

from app import create_app
from app.extension import db
from app.models import (
    Subscriber,
    Subscription,
    SubscriptionCampaign,
    PhysicalTicket,
    Operator
)

app = create_app()
bcrypt = Bcrypt()

CSV_PATH = "scripts/abbonamenti_esempio.csv"

# Base giuridica di default per i dati di esempio (vedi PRIVACY_FEATURE_PLANNING.md).
CONSENT_BASIS = "contratto_associativo"

def get_or_create(model, defaults=None, **kwargs):
    instance = model.query.filter_by(**kwargs).first()
    if instance:
        return instance
    params = dict(kwargs)
    if defaults:
        params.update(defaults)
    instance = model(**params)
    db.session.add(instance)
    db.session.flush()
    return instance


def parse_bool(value):
    """Converte stringhe come '1', '0', 'True', 'False', 'true', 'false' in booleano."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ('1', 'true', 'yes', 'si', 'sì')
    return bool(value)


def find_or_create_subscriber(first_name, last_name, phone, note):
    """
    Cerca un abbonato esistente. Se ci sono omonimi, usa il telefono per distinguerli.
    Se non trova match, crea un nuovo abbonato.
    """
    first_name = first_name.strip().capitalize()
    last_name = last_name.strip().capitalize()
    phone = phone.strip().replace(" ", "") if phone else None

    # Cerca tutti gli omonimi
    omonimi = Subscriber.query.filter_by(
        subscriber_first_name=first_name,
        subscriber_last_name=last_name
    ).all()

    if not omonimi:
        # Nessun omonimo, crea nuovo
        subscriber = Subscriber(
            subscriber_first_name=first_name,
            subscriber_last_name=last_name,
            subscriber_phone_number=phone,
            subscriber_note=note,
            consent_legal_basis=CONSENT_BASIS,
            consent_given_at=datetime.now(timezone.utc)
        )
        db.session.add(subscriber)
        db.session.flush()
        return subscriber

    # Ci sono omonimi - cerca match per telefono
    if phone:
        for s in omonimi:
            if s.subscriber_phone_number and s.subscriber_phone_number.replace(" ", "") == phone:
                return s  # Trovato match per telefono

    # Se c'è un solo omonimo senza telefono specificato nel CSV, usa quello
    if len(omonimi) == 1 and not phone:
        return omonimi[0]

    # Altrimenti crea nuovo (è un omonimo diverso)
    subscriber = Subscriber(
        subscriber_first_name=first_name,
        subscriber_last_name=last_name,
        subscriber_phone_number=phone,
        subscriber_note=note,
        consent_legal_basis=CONSENT_BASIS,
        consent_given_at=datetime.now(timezone.utc)
    )
    db.session.add(subscriber)
    db.session.flush()
    print(f"⚠️  Creato nuovo omonimo: {first_name} {last_name} (tel: {phone or 'N/D'})")
    return subscriber


def main():
    with app.app_context():

        operator = get_or_create(
            Operator,
            operator_username="storico",
            defaults={
                "operator_password": "NO_LOGIN",
                "operator_first_name": "Storico",
                "operator_last_name": "Import",
                "operator_is_admin": True
            }
        )

        # Account demo per l'accesso all'app (vedi app/docs/DEMO CREDENTIAL.md)
        get_or_create(
            Operator,
            operator_username="admin_demo",
            defaults={
                "operator_password": bcrypt.generate_password_hash("demo").decode("utf-8"),
                "operator_first_name": "Admin",
                "operator_last_name": "Demo",
                "operator_is_admin": True
            }
        )

        with open(CSV_PATH, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter=';')

            for row in reader:
                # Salta righe senza nome o cognome (abbonamenti non venduti)
                first_name = row.get("first_name", "").strip()
                last_name = row.get("last_name", "").strip()
                if not first_name or not last_name:
                    print(f"⏭  Riga saltata (vuota): ticket #{row.get('ticket_number', '?')}")
                    continue

                year = int(row["year"])

                campaign = get_or_create(
                    SubscriptionCampaign,
                    campaign_year=year
                )

                subscriber = find_or_create_subscriber(
                    first_name=first_name,
                    last_name=last_name,
                    phone=row.get("phone", ""),
                    note=row.get("note", "")
                )

                ticket = get_or_create(
                    PhysicalTicket,
                    physical_ticket_number=int(row["ticket_number"]),
                    campaign_id=campaign.campaign_id,
                    defaults={
                        "physical_ticket_is_available": False,
                        "operator_id": operator.operator_id,
                        "assigned_to_operator_id": operator.operator_id
                    }
                )

                exists = Subscription.query.filter_by(
                    subscriber_id=subscriber.subscriber_id,
                    campaign_id=campaign.campaign_id
                ).first()

                if exists:
                    print(f"⏭  Già presente: {subscriber.subscriber_first_name} {year}")
                    continue

                subscription = Subscription(
                    subscription_is_paid=parse_bool(row["is_paid"]),
                    subscription_payment_method=row.get("payment_method"),
                    subscription_note=row.get("note"),
                    physical_ticket_id=ticket.physical_ticket_id,
                    subscriber_id=subscriber.subscriber_id,
                    campaign_id=campaign.campaign_id,
                    operator_id=operator.operator_id,
                    subscription_assigned_at=datetime.fromisoformat(
                        row["assigned_at"]
                    ).replace(tzinfo=timezone.utc)
                )

                ticket.physical_ticket_is_available = False
                db.session.add(subscription)

            db.session.commit()
            print("✅ Import completato")


if __name__ == "__main__":
    main()