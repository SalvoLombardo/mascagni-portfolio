# tests/test_routes.py
from flask import url_for
from app.models import Operator, PhysicalTicket, Subscriber, Subscription, SubscriptionCampaign
from app.extension import bcrypt, db
from datetime import datetime, timezone

# --------------------------------------------------------
# 1) LOGIN OPERATOR
# --------------------------------------------------------

def test_login_operator_get(client):
    """La GET deve restituire la pagina di login."""
    resp= client.get("/login_operator")
    assert resp.status_code==200
    assert b"username" in resp.data.lower()   # nel form c'è il campo username


def test_login_operator_post_success(client, app):
    """POST con credenziali corrette deve fare redirect a /main_operator."""
    
    with app.app_context():
        pwd_hash= bcrypt.generate_password_hash("secret").decode()
        op= Operator(
            operator_username="testuser",
            operator_password=pwd_hash,
            operator_first_name="Test",
            operator_last_name="User",
        )
        db.session.add(op)
        db.session.commit()

    # POST
    resp = client.post(
        "/login_operator",
        data={"username": "testuser", "password": "secret"},
        follow_redirects=False,
    )

    
    assert resp.status_code == 302
    assert "/main_operator" in resp.headers["Location"]



def test_add_subscriber_requires_login(client):
    """Senza login, /add_subscriber deve reindirizzare al login."""
    resp= client.get("/main_operator/add_subscriber")
    
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def login(client, username, password):
    """Helper per effettuare il login nel test‐client."""
    return client.post(
        "/login_operator",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def test_add_subscriber_get_ok(client, app):
    """Con operatore loggato e almeno 1 biglietto disponibile la pagina deve aprirsi."""
    with app.app_context():
        
        pwd_hash= bcrypt.generate_password_hash("secret").decode()
        op = Operator(
            operator_username="op1",
            operator_password=pwd_hash,
            operator_first_name="Mario",
            operator_last_name="Rossi",
        )
        db.session.add(op)
        db.session.flush()   

        
        ticket= PhysicalTicket(
            physical_ticket_number="001",
            physical_ticket_is_available=True,
            assigned_to_operator_id=op.operator_id,
            operator_id=op.operator_id,
            campaign_id=1,          
        )
        db.session.add(ticket)
        db.session.commit()

    
    login(client, "op1", "secret")

    # GET
    resp = client.get("/main_operator/add_subscriber")
    assert resp.status_code == 200
    assert b"Biglietto" in resp.data


# --------------------------------------------------------
# 2) EDIT SUBSCRIBER - PAYMENT STATUS
# --------------------------------------------------------

def _setup_operator_with_subscriber(app, is_paid=True, payment_method='contanti'):
    """Helper: crea operatore, campagna, abbonato, subscription e ticket. Restituisce (subscriber_id, ticket_id)."""
    with app.app_context():
        pwd_hash = bcrypt.generate_password_hash("secret").decode()
        op = Operator(
            operator_username="op1",
            operator_password=pwd_hash,
            operator_first_name="Mario",
            operator_last_name="Rossi",
        )
        db.session.add(op)
        db.session.flush()

        camp = SubscriptionCampaign(campaign_year=datetime.now(timezone.utc).year)
        db.session.add(camp)
        db.session.flush()

        sub = Subscriber(
            subscriber_first_name="Paolo",
            subscriber_last_name="Bianchi",
            subscriber_phone_number="333",
            subscriber_note="",
        )
        db.session.add(sub)
        db.session.flush()

        ticket = PhysicalTicket(
            physical_ticket_number=1,
            physical_ticket_is_available=False,
            assigned_to_operator_id=op.operator_id,
            operator_id=op.operator_id,
            campaign_id=camp.campaign_id,
        )
        db.session.add(ticket)
        db.session.flush()

        subscription = Subscription(
            subscription_is_paid=is_paid,
            subscription_payment_method=payment_method,
            subscription_note="",
            physical_ticket_id=ticket.physical_ticket_id,
            subscriber_id=sub.subscriber_id,
            campaign_id=camp.campaign_id,
            operator_id=op.operator_id,
        )
        db.session.add(subscription)
        db.session.commit()

        # save IDs before leaving context (objects get detached after commit)
        return sub.subscriber_id, ticket.physical_ticket_id


def test_edit_subscriber_change_paid_to_not_paid(client, app):
    """Modifica abbonato: da pagato a non pagato."""
    subscriber_id, ticket_id = _setup_operator_with_subscriber(app, is_paid=True, payment_method='contanti')

    login(client, "op1", "secret")

    resp = client.post(
        f"/main_operator/edit_subscriber/{subscriber_id}",
        data={
            "subscriber_first_name": "Paolo",
            "subscriber_last_name": "Bianchi",
            "subscriber_phone_number": "333",
            "subscriber_note": "",
            "new_physical_ticket_number": ticket_id,
            "is_paid": "",  # unchecked = False
            "payment_method": "non_pagato",
        },
        follow_redirects=False,
    )

    assert resp.status_code == 302  # redirect to main_operator

    with app.app_context():
        subscription = Subscription.query.first()
        assert subscription.subscription_is_paid is False
        assert subscription.subscription_payment_method == "non_pagato"


def test_edit_subscriber_change_not_paid_to_paid(client, app):
    """Modifica abbonato: da non pagato a pagato con bonifico."""
    subscriber_id, ticket_id = _setup_operator_with_subscriber(app, is_paid=False, payment_method='non_pagato')

    login(client, "op1", "secret")

    resp = client.post(
        f"/main_operator/edit_subscriber/{subscriber_id}",
        data={
            "subscriber_first_name": "Paolo",
            "subscriber_last_name": "Bianchi",
            "subscriber_phone_number": "333",
            "subscriber_note": "",
            "new_physical_ticket_number": ticket_id,
            "is_paid": "y",  # checked = True
            "payment_method": "bonifico",
        },
        follow_redirects=False,
    )

    assert resp.status_code == 302

    with app.app_context():
        subscription = Subscription.query.first()
        assert subscription.subscription_is_paid is True
        assert subscription.subscription_payment_method == "bonifico"


def test_edit_subscriber_paid_without_valid_method_rejected(client, app):
    """Se segni pagato ma lasci 'non_pagato' come metodo, il form deve rifiutare."""
    subscriber_id, ticket_id = _setup_operator_with_subscriber(app, is_paid=False, payment_method='non_pagato')

    login(client, "op1", "secret")

    resp = client.post(
        f"/main_operator/edit_subscriber/{subscriber_id}",
        data={
            "subscriber_first_name": "Paolo",
            "subscriber_last_name": "Bianchi",
            "subscriber_phone_number": "333",
            "subscriber_note": "",
            "new_physical_ticket_number": ticket_id,
            "is_paid": "y",
            "payment_method": "non_pagato",  # invalid combination
        },
        follow_redirects=True,
    )

    # should stay on the edit page (200), not redirect
    assert resp.status_code == 200
    assert "metodo di pagamento valido" in resp.data.decode().lower()

    with app.app_context():
        subscription = Subscription.query.first()
        # payment should NOT have changed
        assert subscription.subscription_is_paid is False
        assert subscription.subscription_payment_method == "non_pagato"


# --------------------------------------------------------
# 3) CONFIRM NEW SUBSCRIBER (no duplicates)
# --------------------------------------------------------

def _setup_operator_with_ticket(app):
    """Helper: crea operatore, campagna e biglietto disponibile. Restituisce (operator_id, ticket_id, campaign_id)."""
    with app.app_context():
        pwd_hash = bcrypt.generate_password_hash("secret").decode()
        op = Operator(
            operator_username="op1",
            operator_password=pwd_hash,
            operator_first_name="Mario",
            operator_last_name="Rossi",
        )
        db.session.add(op)
        db.session.flush()

        camp = SubscriptionCampaign(campaign_year=datetime.now(timezone.utc).year)
        db.session.add(camp)
        db.session.flush()

        ticket = PhysicalTicket(
            physical_ticket_number=1,
            physical_ticket_is_available=True,
            assigned_to_operator_id=op.operator_id,
            operator_id=op.operator_id,
            campaign_id=camp.campaign_id,
        )
        db.session.add(ticket)
        db.session.commit()

        return op.operator_id, ticket.physical_ticket_id, camp.campaign_id


def test_add_subscriber_no_duplicates_shows_confirmation_page(client, app):
    """Quando non ci sono duplicati, il POST deve fare redirect alla pagina di conferma."""
    op_id, ticket_id, camp_id = _setup_operator_with_ticket(app)
    login(client, "op1", "secret")

    resp = client.post(
        "/main_operator/add_subscriber",
        data={
            "first_name": "Filomeno",
            "last_name": "Carrisi",
            "phone_number": "3331234567",
            "note": "Test note",
            "is_paid": "",
            "payment_method": "non_pagato",
            "subscription_note": "",
            "ticket_id": ticket_id,
        },
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert "/confirm_new" in resp.headers["Location"]


def test_confirm_new_subscriber_get_shows_summary(client, app):
    """La GET su confirm_new deve mostrare il riepilogo dei dati inseriti."""
    op_id, ticket_id, camp_id = _setup_operator_with_ticket(app)
    login(client, "op1", "secret")

    # Simula il POST del form per popolare la sessione
    client.post(
        "/main_operator/add_subscriber",
        data={
            "first_name": "Filomeno",
            "last_name": "Carrisi",
            "phone_number": "3331234567",
            "note": "Nota di prova",
            "is_paid": "",
            "payment_method": "non_pagato",
            "subscription_note": "",
            "ticket_id": ticket_id,
        },
        follow_redirects=False,
    )

    # Segui il redirect manualmente con GET
    resp = client.get("/main_operator/add_subscriber/confirm_new")
    assert resp.status_code == 200

    body = resp.data.decode()
    assert "Filomeno" in body
    assert "Carrisi" in body
    assert "3331234567" in body
    assert "Conferma" in body


def test_confirm_new_subscriber_post_creates_subscriber(client, app):
    """Dopo la conferma (POST), l'abbonato deve essere salvato nel DB."""
    op_id, ticket_id, camp_id = _setup_operator_with_ticket(app)
    login(client, "op1", "secret")

    # Step 1: POST form → redirect a confirm_new
    client.post(
        "/main_operator/add_subscriber",
        data={
            "first_name": "Filomeno",
            "last_name": "Carrisi",
            "phone_number": "3331234567",
            "note": "",
            "is_paid": "",
            "payment_method": "non_pagato",
            "subscription_note": "",
            "ticket_id": ticket_id,
        },
        follow_redirects=False,
    )

    # Step 2: POST conferma
    resp = client.post(
        "/main_operator/add_subscriber/confirm_new",
        follow_redirects=True,
    )

    assert resp.status_code == 200

    with app.app_context():
        sub = Subscriber.query.filter_by(subscriber_first_name="Filomeno").first()
        assert sub is not None
        assert sub.subscriber_last_name == "Carrisi"

        subscription = Subscription.query.filter_by(subscriber_id=sub.subscriber_id).first()
        assert subscription is not None


def test_confirm_new_subscriber_without_session_redirects(client, app):
    """Se non c'è nulla in sessione, deve fare redirect al form."""
    op_id, ticket_id, camp_id = _setup_operator_with_ticket(app)
    login(client, "op1", "secret")

    resp = client.get(
        "/main_operator/add_subscriber/confirm_new",
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert "/add_subscriber" in resp.headers["Location"]


def test_add_subscriber_with_duplicates_skips_confirm_new(client, app):
    """Se ci sono duplicati, deve mostrare confirm_existing, non redirect a confirm_new."""
    op_id, ticket_id, camp_id = _setup_operator_with_ticket(app)

    # Crea un abbonato esistente con cognome simile
    with app.app_context():
        existing = Subscriber(
            subscriber_first_name="Paolo",
            subscriber_last_name="Carrisi",
            subscriber_phone_number="000",
        )
        db.session.add(existing)
        db.session.commit()

    login(client, "op1", "secret")

    resp = client.post(
        "/main_operator/add_subscriber",
        data={
            "first_name": "Filomeno",
            "last_name": "Carrisi",
            "phone_number": "3331234567",
            "note": "",
            "is_paid": "",
            "payment_method": "non_pagato",
            "subscription_note": "",
            "ticket_id": ticket_id,
        },
        follow_redirects=False,
    )

    # Non deve fare redirect, deve renderizzare la pagina dei duplicati
    assert resp.status_code == 200
    body = resp.data.decode()
    assert "Paolo" in body
    assert "questa persona" in body.lower() or "già" in body