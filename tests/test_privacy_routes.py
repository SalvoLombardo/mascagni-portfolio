from app.extension import bcrypt, db
from app.models import Operator, ActivityLog, Subscriber
from tests.factories import (
    make_operator,
    make_campaign,
    make_ticket,
    make_subscriber,
    make_subscription,
)


def _make_admin(app, username="admin_t", password="secret"):
    with app.app_context():
        admin = Operator(
            operator_username=username,
            operator_password=bcrypt.generate_password_hash(password).decode(),
            operator_first_name="Admin",
            operator_last_name="Test",
            operator_is_admin=True,
        )
        db.session.add(admin)
        db.session.commit()


def _login_admin(client, username="admin_t", password="secret"):
    return client.post(
        "/login_admin",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def _seed_subscriber(app):
    with app.app_context():
        op = make_operator(username="op_seed")
        camp = make_campaign()
        sub = make_subscriber("Mario", "Rossi", "3331112222", note="il barbiere")
        ticket = make_ticket(1, operator_id=op.operator_id, campaign_id=camp.campaign_id, available=False)
        make_subscription(
            subscription_is_paid=True,
            subscription_payment_method="contanti",
            subscription_note="",
            physical_ticket_id=ticket.physical_ticket_id,
            subscriber_id=sub.subscriber_id,
            campaign_id=camp.campaign_id,
            operator_id=op.operator_id,
        )
        return sub.subscriber_id


def test_privacy_search_requires_admin(client):
    resp = client.get("/main_admin/privacy/search")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_privacy_subscriber_page_renders_and_logs_view(client, app):
    _make_admin(app)
    sub_id = _seed_subscriber(app)
    _login_admin(client)

    resp = client.get(f"/main_admin/privacy/subscriber/{sub_id}")
    assert resp.status_code == 200
    assert b"Rossi" in resp.data

    with app.app_context():
        assert ActivityLog.query.filter_by(action="PII_VIEW", target_id=sub_id).count() == 1


def test_privacy_export_returns_json_and_logs(client, app):
    _make_admin(app)
    sub_id = _seed_subscriber(app)
    _login_admin(client)

    resp = client.get(f"/main_admin/privacy/subscriber/{sub_id}/export.json")
    assert resp.status_code == 200
    assert resp.mimetype == "application/json"
    assert b"Mario" in resp.data

    with app.app_context():
        assert ActivityLog.query.filter_by(action="PII_EXPORT", target_id=sub_id).count() == 1


def test_privacy_anonymize_removes_pii_and_logs(client, app):
    _make_admin(app)
    sub_id = _seed_subscriber(app)
    _login_admin(client)

    resp = client.post(
        f"/main_admin/privacy/subscriber/{sub_id}/anonymize",
        follow_redirects=True,
    )
    assert resp.status_code == 200

    with app.app_context():
        refreshed = db.session.get(Subscriber, sub_id)
        assert refreshed.is_anonymized is True
        assert refreshed.subscriber_phone_number is None
        assert ActivityLog.query.filter_by(action="PII_ERASURE", target_id=sub_id).count() == 1


def test_privacy_anonymize_blocked_in_demo_mode(client, app):
    app.config["DEMO_MODE"] = True
    _make_admin(app)
    sub_id = _seed_subscriber(app)
    _login_admin(client)

    client.post(f"/main_admin/privacy/subscriber/{sub_id}/anonymize", follow_redirects=True)

    with app.app_context():
        refreshed = db.session.get(Subscriber, sub_id)
        assert refreshed.is_anonymized is False  # nessuna modifica in demo
