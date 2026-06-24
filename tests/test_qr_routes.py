from datetime import date

from app.extension import bcrypt, db
from app.models import Operator, Event, Reservation, ActivityLog
from app.service import checkin_service, membership_card_service
from tests.factories import (
    make_operator,
    make_campaign,
    make_ticket,
    make_subscriber,
    make_subscription,
)


def _make_admin(app, username="admin_qr", password="secret"):
    with app.app_context():
        admin = Operator(
            operator_username=username,
            operator_password=bcrypt.generate_password_hash(password).decode(),
            operator_first_name="Admin", operator_last_name="Qr", operator_is_admin=True,
        )
        db.session.add(admin)
        db.session.commit()


def _login(client, username="admin_qr", password="secret"):
    return client.post("/login_admin", data={"username": username, "password": password},
                       follow_redirects=True)


def _event_with_reservation(app):
    with app.app_context():
        op = make_operator(username="op_qr")
        event = Event(event_name="Concerto", event_date=date(2026, 12, 1))
        db.session.add(event); db.session.flush()
        res = Reservation(spectator_first_name="Anna", spectator_last_name="Bianchi",
                          num_seats=2, event_id=event.event_id, operator_id=op.operator_id)
        db.session.add(res); db.session.commit()
        return event.event_id, res.reservation_id


def _subscriber_with_subscription(app, year=2026):
    with app.app_context():
        op = make_operator(username="op_card")
        camp = make_campaign(year=year)
        sub = make_subscriber("Mario", "Rossi", "333")
        ticket = make_ticket(1, operator_id=op.operator_id, campaign_id=camp.campaign_id, available=False)
        make_subscription(
            subscription_is_paid=True, subscription_payment_method="contanti",
            subscription_note="", physical_ticket_id=ticket.physical_ticket_id,
            subscriber_id=sub.subscriber_id, campaign_id=camp.campaign_id, operator_id=op.operator_id,
        )
        return sub.subscriber_id


# --- d2: check-in ---------------------------------------------------------
def test_checkin_requires_login(client, app):
    _, res_id = _event_with_reservation(app)
    with app.app_context(), app.test_request_context():
        token = checkin_service.build_checkin_token(res_id)
    resp = client.get(f"/events/checkin/{token}")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_checkin_flow_marks_present_and_logs(client, app):
    _make_admin(app)
    event_id, res_id = _event_with_reservation(app)
    _login(client)

    with app.app_context(), app.test_request_context():
        token = checkin_service.build_checkin_token(res_id)

    assert client.get(f"/events/checkin/{token}").status_code == 200

    resp = client.post(f"/events/checkin/{token}", data={"action": "checkin"}, follow_redirects=True)
    assert resp.status_code == 200

    with app.app_context():
        assert db.session.get(Reservation, res_id).checked_in is True
        assert ActivityLog.query.filter_by(action="EVENT_CHECKIN", target_id=res_id).count() == 1


def test_checkin_invalid_token_redirects(client, app):
    _make_admin(app)
    _login(client)
    resp = client.get("/events/checkin/not-a-real-token", follow_redirects=False)
    assert resp.status_code == 302


def test_attendance_page_renders(client, app):
    _make_admin(app)
    event_id, res_id = _event_with_reservation(app)
    _login(client)
    with app.app_context():
        checkin_service.do_checkin(res_id)
    resp = client.get(f"/events/{event_id}/attendance")
    assert resp.status_code == 200
    assert b"Report presenze" in resp.data


def test_reservation_qr_png(client, app):
    _make_admin(app)
    _, res_id = _event_with_reservation(app)
    _login(client)
    resp = client.get(f"/events/reservation/{res_id}/qr.png")
    assert resp.status_code == 200
    assert resp.mimetype == "image/png"
    assert resp.data[:8].startswith(b"\x89PNG")


# --- d1: membership card --------------------------------------------------
def test_subscriber_card_requires_login(client, app):
    sub_id = _subscriber_with_subscription(app)
    resp = client.get(f"/subscriber/{sub_id}/card")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_subscriber_card_renders_for_subscribed_year(client, app):
    _make_admin(app)
    sub_id = _subscriber_with_subscription(app, year=2026)
    _login(client)
    resp = client.get(f"/subscriber/{sub_id}/card?year=2026")
    assert resp.status_code == 200
    assert b"Abbonamento valido" in resp.data


def test_card_qr_png(client, app):
    _make_admin(app)
    sub_id = _subscriber_with_subscription(app)
    _login(client)
    resp = client.get(f"/subscriber/{sub_id}/card/qr.png?year=2026")
    assert resp.status_code == 200
    assert resp.mimetype == "image/png"


def test_card_verify_public_valid(client, app):
    sub_id = _subscriber_with_subscription(app, year=2026)
    with app.app_context(), app.test_request_context():
        token = membership_card_service.build_card_token(sub_id, 2026)
    # nessun login: la verifica è pubblica
    resp = client.get(f"/card/verify/{token}")
    assert resp.status_code == 200
    assert b"Tessera valida" in resp.data


def test_card_verify_invalid_token(client, app):
    resp = client.get("/card/verify/garbage-token")
    assert resp.status_code == 400
    assert b"non valido" in resp.data.lower()
