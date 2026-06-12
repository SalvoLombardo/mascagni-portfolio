# tests/test_return_tickets.py
from datetime import datetime

from app.extension import db, bcrypt
from app.models import Operator, PhysicalTicket, ActivityLog, SubscriptionCampaign
from app.admin.utils import return_ticket
from tests.factories import make_operator, make_campaign, make_ticket


# --------------------------------------------------------
# 1) UNIT TESTS – return_ticket()
# --------------------------------------------------------

def test_return_ticket_happy_path(db_session):
    """Un biglietto assegnato e non venduto viene restituito con successo."""
    op = make_operator(username="op1")
    camp = make_campaign()
    ticket = make_ticket(1, operator_id=op.operator_id, campaign_id=camp.campaign_id, available=True)
    db_session.commit()

    result = return_ticket(1, op.operator_id)

    assert result is True
    refreshed = db.session.get(PhysicalTicket, ticket.physical_ticket_id)
    assert refreshed.assigned_to_operator_id is None


def test_return_ticket_sold_ticket_fails(db_session):
    """Un biglietto già venduto (available=False) non può essere restituito."""
    op = make_operator(username="op1")
    camp = make_campaign()
    make_ticket(1, operator_id=op.operator_id, campaign_id=camp.campaign_id, available=False)
    db_session.commit()

    result = return_ticket(1, op.operator_id)

    assert result is False


def test_return_ticket_assigned_to_different_operator_fails(db_session):
    """Non si può restituire un biglietto assegnato ad un altro operatore."""
    op1 = make_operator(username="op1")
    op2 = make_operator(username="op2")
    camp = make_campaign()
    make_ticket(1, operator_id=op1.operator_id, campaign_id=camp.campaign_id, available=True)
    db_session.commit()

    result = return_ticket(1, op2.operator_id)

    assert result is False
    # il biglietto resta assegnato a op1
    ticket = PhysicalTicket.query.filter_by(physical_ticket_number=1).first()
    assert ticket.assigned_to_operator_id == op1.operator_id


def test_return_ticket_not_assigned_to_anyone_fails(db_session):
    """Un biglietto non assegnato a nessun operatore non può essere restituito."""
    op = make_operator(username="op1")
    camp = make_campaign()
    t = PhysicalTicket(
        physical_ticket_number=1,
        physical_ticket_is_available=True,
        assigned_to_operator_id=None,
        operator_id=op.operator_id,
        campaign_id=camp.campaign_id,
    )
    db.session.add(t)
    db_session.commit()

    result = return_ticket(1, op.operator_id)

    assert result is False


def test_return_ticket_nonexistent_ticket_fails(db_session):
    """Un numero di biglietto inesistente restituisce False."""
    op = make_operator(username="op1")
    make_campaign()
    db_session.commit()

    result = return_ticket(999, op.operator_id)

    assert result is False


def test_return_ticket_no_active_campaign_fails(db_session):
    """Senza campagna attiva per l'anno corrente, la restituzione fallisce."""
    op = make_operator(username="op1")
    # creo una campagna per un anno diverso
    make_campaign(year=1999)
    db_session.commit()

    result = return_ticket(1, op.operator_id)

    assert result is False


def test_return_ticket_does_not_affect_other_tickets(db_session):
    """Restituire un biglietto non deve toccare gli altri biglietti dello stesso operatore."""
    op = make_operator(username="op1")
    camp = make_campaign()
    make_ticket(1, operator_id=op.operator_id, campaign_id=camp.campaign_id, available=True)
    ticket2 = make_ticket(2, operator_id=op.operator_id, campaign_id=camp.campaign_id, available=True)
    make_ticket(3, operator_id=op.operator_id, campaign_id=camp.campaign_id, available=True)
    db_session.commit()

    return_ticket(1, op.operator_id)
    return_ticket(3, op.operator_id)

    # biglietto 2 deve restare assegnato
    refreshed = db.session.get(PhysicalTicket, ticket2.physical_ticket_id)
    assert refreshed.assigned_to_operator_id == op.operator_id


# --------------------------------------------------------
# 2) ROUTE TESTS – restituzione biglietti
# --------------------------------------------------------

def _login_admin(client, app, username="admin1", password="secret"):
    """Helper: crea un admin e fa login."""
    with app.app_context():
        pwd_hash = bcrypt.generate_password_hash(password).decode()
        op = Operator(
            operator_username=username,
            operator_password=pwd_hash,
            operator_first_name="Admin",
            operator_last_name="Test",
            operator_is_admin=True,
        )
        db.session.add(op)
        db.session.commit()
        op_id = op.operator_id

    client.post(
        "/login_admin",
        data={"username": username, "password": password},
        follow_redirects=True,
    )
    return op_id


def test_choose_operator_for_return_requires_admin(client, app):
    """Un utente non loggato viene rediretto al login."""
    resp = client.get("/main_admin/choose_operator_for_return")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_choose_operator_for_return_accessible_by_admin(client, app):
    """Un admin loggato può accedere alla pagina di scelta operatore."""
    _login_admin(client, app)

    resp = client.get("/main_admin/choose_operator_for_return")
    assert resp.status_code == 200
    assert "operatore" in resp.data.decode().lower()


def test_return_page_shows_unsold_tickets(client, app):
    """La pagina mostra i biglietti non venduti dell'operatore selezionato."""
    admin_id = _login_admin(client, app)

    with app.app_context():
        op = Operator(
            operator_username="op1",
            operator_password="x",
            operator_first_name="Mario",
            operator_last_name="Rossi",
        )
        db.session.add(op)
        db.session.flush()
        op_id = op.operator_id

        camp = SubscriptionCampaign(campaign_year=datetime.now().year)
        db.session.add(camp)
        db.session.flush()

        # 2 biglietti non venduti, 1 venduto
        for num, avail in [(10, True), (11, True), (12, False)]:
            t = PhysicalTicket(
                physical_ticket_number=num,
                physical_ticket_is_available=avail,
                assigned_to_operator_id=op_id,
                operator_id=op_id,
                campaign_id=camp.campaign_id,
            )
            db.session.add(t)
        db.session.commit()

    resp = client.get(f"/main_admin/return_physical_tickets/{op_id}")
    html = resp.data.decode()

    assert resp.status_code == 200
    # devono apparire biglietto 10 e 11, non il 12
    assert "10" in html
    assert "11" in html


def test_return_page_shows_empty_message_when_no_unsold(client, app):
    """Se l'operatore non ha biglietti non venduti, mostra messaggio informativo."""
    _login_admin(client, app)

    with app.app_context():
        op = Operator(
            operator_username="op1",
            operator_password="x",
            operator_first_name="Mario",
            operator_last_name="Rossi",
        )
        db.session.add(op)
        db.session.flush()
        op_id = op.operator_id

        camp = SubscriptionCampaign(campaign_year=datetime.now().year)
        db.session.add(camp)
        db.session.flush()

        # solo biglietti venduti
        t = PhysicalTicket(
            physical_ticket_number=1,
            physical_ticket_is_available=False,
            assigned_to_operator_id=op_id,
            operator_id=op_id,
            campaign_id=camp.campaign_id,
        )
        db.session.add(t)
        db.session.commit()

    resp = client.get(f"/main_admin/return_physical_tickets/{op_id}")
    html = resp.data.decode().lower()

    assert resp.status_code == 200
    assert "non ha biglietti non venduti" in html


def test_return_tickets_post_success(client, app):
    """POST con biglietti selezionati restituisce i biglietti e crea log attività."""
    admin_id = _login_admin(client, app)

    with app.app_context():
        op = Operator(
            operator_username="op1",
            operator_password="x",
            operator_first_name="Mario",
            operator_last_name="Rossi",
        )
        db.session.add(op)
        db.session.flush()
        op_id = op.operator_id

        camp = SubscriptionCampaign(campaign_year=datetime.now().year)
        db.session.add(camp)
        db.session.flush()

        for num in [10, 11, 12]:
            t = PhysicalTicket(
                physical_ticket_number=num,
                physical_ticket_is_available=True,
                assigned_to_operator_id=op_id,
                operator_id=op_id,
                campaign_id=camp.campaign_id,
            )
            db.session.add(t)
        db.session.commit()

    # restituisco biglietti 10 e 12
    resp = client.post(
        f"/main_admin/return_physical_tickets/{op_id}",
        data={"ticket_numbers": ["10", "12"]},
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert "/main_admin" in resp.headers["Location"]

    with app.app_context():
        t10 = PhysicalTicket.query.filter_by(physical_ticket_number=10).first()
        t11 = PhysicalTicket.query.filter_by(physical_ticket_number=11).first()
        t12 = PhysicalTicket.query.filter_by(physical_ticket_number=12).first()

        assert t10.assigned_to_operator_id is None  # restituito
        assert t11.assigned_to_operator_id == op_id  # non toccato
        assert t12.assigned_to_operator_id is None  # restituito

        # verifica log attività
        log = ActivityLog.query.filter_by(action='RETURN_TICKETS').first()
        assert log is not None
        assert log.target_id == op_id


def test_return_tickets_post_no_selection_redirects(client, app):
    """POST senza biglietti selezionati redirige con messaggio di errore."""
    _login_admin(client, app)

    with app.app_context():
        op = Operator(
            operator_username="op1",
            operator_password="x",
            operator_first_name="Mario",
            operator_last_name="Rossi",
        )
        db.session.add(op)
        db.session.flush()
        op_id = op.operator_id

        camp = SubscriptionCampaign(campaign_year=datetime.now().year)
        db.session.add(camp)
        db.session.commit()

    resp = client.post(
        f"/main_admin/return_physical_tickets/{op_id}",
        data={},
        follow_redirects=False,
    )

    assert resp.status_code == 302
    assert f"/return_physical_tickets/{op_id}" in resp.headers["Location"]

