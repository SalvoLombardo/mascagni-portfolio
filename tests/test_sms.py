import json
import pytest
from unittest.mock import patch, MagicMock

from app import create_app
from app.extension import db, bcrypt
from app.models import Operator, ExtraContact, ActivityLog
from app.service.sms_service import normalize_phone, get_sms_recipients
from tests.factories import make_subscriber, make_campaign, make_operator, make_ticket, make_subscription


# ─────────────────────────────────────────────
# Fixtures locali (app con config SMS inclusa)
# ─────────────────────────────────────────────

@pytest.fixture
def sms_app():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "WTF_CSRF_ENABLED": False,
        "SMSFACTOR_API_KEY": "test-token",
        "SMS_SENDER": "Mascagni",
        "DIRETTIVO_PHONE_NUMBERS": "+39333111222,+39347999888",
    })
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def sms_client(sms_app):
    return sms_app.test_client()


@pytest.fixture
def admin_sms_client(sms_app, sms_client):
    with sms_app.app_context():
        pwd = bcrypt.generate_password_hash("adminpass").decode()
        admin = Operator(
            operator_username="admin_test",
            operator_password=pwd,
            operator_first_name="Admin",
            operator_last_name="Test",
            operator_is_admin=True,
        )
        db.session.add(admin)
        db.session.commit()
    sms_client.post(
        "/login_operator",
        data={"username": "admin_test", "password": "adminpass"},
        follow_redirects=True,
    )
    return sms_client


# ─────────────────────────────────────────────
# normalize_phone
# ─────────────────────────────────────────────

class TestNormalizePhone:

    def test_plain_mobile(self):
        assert normalize_phone("3331234567") == "+393331234567"

    def test_prefix_39(self):
        assert normalize_phone("393331234567") == "+393331234567"

    def test_prefix_0039(self):
        assert normalize_phone("00393331234567") == "+393331234567"

    def test_already_normalized(self):
        assert normalize_phone("+393331234567") == "+393331234567"

    def test_spaces_stripped(self):
        assert normalize_phone("333 123 4567") == "+393331234567"

    def test_dashes_stripped(self):
        assert normalize_phone("333-123-4567") == "+393331234567"

    def test_wrong_leading_zero(self):
        assert normalize_phone("03331234567") == "+393331234567"

    def test_empty_string(self):
        assert normalize_phone("") is None

    def test_none(self):
        assert normalize_phone(None) is None

    def test_whitespace_only(self):
        assert normalize_phone("   ") is None


# ─────────────────────────────────────────────
# get_sms_recipients
# ─────────────────────────────────────────────

def test_get_sms_recipients_includes_subscribers_with_phone(db_session):
    op = make_operator()
    camp = make_campaign()
    ticket = make_ticket(1, op.operator_id, camp.campaign_id, available=False)
    make_subscriber("Mario", "Rossi", "3331234567")
    make_subscription(True, "contanti", "", ticket.physical_ticket_id, 1, camp.campaign_id, op.operator_id)
    db_session.commit()

    result = get_sms_recipients(camp.campaign_year)
    assert "+393331234567" in result


def test_get_sms_recipients_excludes_subscribers_without_phone(db_session):
    op = make_operator()
    camp = make_campaign()
    ticket = make_ticket(1, op.operator_id, camp.campaign_id, available=False)
    make_subscriber("Senza", "Telefono", "")
    make_subscription(True, "contanti", "", ticket.physical_ticket_id, 1, camp.campaign_id, op.operator_id)
    db_session.commit()

    result = get_sms_recipients(camp.campaign_year)
    assert result == []


def test_get_sms_recipients_includes_extra_contacts(db_session):
    extra = ExtraContact(first_name="Extra", last_name="Uno", phone_number="3471112233")
    db_session.add(extra)
    db_session.commit()

    camp = make_campaign()
    result = get_sms_recipients(camp.campaign_year)
    assert "+393471112233" in result


def test_get_sms_recipients_returns_no_duplicates(db_session):
    op = make_operator()
    camp = make_campaign()
    ticket1 = make_ticket(1, op.operator_id, camp.campaign_id, available=False)
    ticket2 = make_ticket(2, op.operator_id, camp.campaign_id, available=False)
    make_subscriber("Mario", "Rossi", "3331234567")
    make_subscriber("Paolo", "Bianchi", "3339876543")
    make_subscription(True, "contanti", "", ticket1.physical_ticket_id, 1, camp.campaign_id, op.operator_id)
    make_subscription(True, "contanti", "", ticket2.physical_ticket_id, 2, camp.campaign_id, op.operator_id)
    db_session.commit()

    result = get_sms_recipients(camp.campaign_year)
    assert len(result) == len(set(result))


# ─────────────────────────────────────────────
# Route: GET /main_admin/sms
# ─────────────────────────────────────────────

def test_sms_page_redirects_without_login(sms_client):
    resp = sms_client.get("/main_admin/sms")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_sms_page_loads_for_admin(admin_sms_client):
    resp = admin_sms_client.get("/main_admin/sms")
    assert resp.status_code == 200
    assert "SMS" in resp.data.decode()


# ─────────────────────────────────────────────
# Route: POST /main_admin/sms/send
# ─────────────────────────────────────────────

def test_sms_send_rejects_empty_message(admin_sms_client):
    resp = admin_sms_client.post(
        "/main_admin/sms/send",
        json={"message": ""},
        content_type="application/json",
    )
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


def test_sms_send_success_calls_api_and_logs(sms_app, admin_sms_client):
    mock_response = MagicMock()
    mock_response.json.return_value = {"status": "OK"}
    mock_response.raise_for_status.return_value = None

    fake_recipients = ["+393331234567", "+39347111222"]
    with patch("app.service.sms_service.get_sms_recipients", return_value=fake_recipients), \
         patch("app.service.sms_service.requests.post", return_value=mock_response):
        resp = admin_sms_client.post(
            "/main_admin/sms/send",
            json={"message": "Concerto domani sera alle 21!"},
            content_type="application/json",
        )

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["recipients_count"] == 2

    with sms_app.app_context():
        log = ActivityLog.query.filter_by(action="SMS_SEND").first()
        assert log is not None
        assert "Concerto domani" in log.description


def test_sms_send_returns_500_on_api_error(admin_sms_client):
    import requests as req
    fake_recipients = ["+393331234567"]
    with patch("app.service.sms_service.get_sms_recipients", return_value=fake_recipients), \
         patch("app.service.sms_service.requests.post", side_effect=req.exceptions.RequestException("timeout")):
        resp = admin_sms_client.post(
            "/main_admin/sms/send",
            json={"message": "Messaggio di prova"},
            content_type="application/json",
        )
    assert resp.status_code == 500
    assert resp.get_json()["success"] is False


# ─────────────────────────────────────────────
# Route: POST /main_admin/sms/send-test
# ─────────────────────────────────────────────

def test_sms_send_test_rejects_empty_message(admin_sms_client):
    resp = admin_sms_client.post(
        "/main_admin/sms/send-test",
        json={"message": ""},
        content_type="application/json",
    )
    assert resp.status_code == 400


def test_sms_send_test_success_sends_only_to_direttivo(sms_app, admin_sms_client):
    mock_response = MagicMock()
    mock_response.json.return_value = {"status": "OK"}
    mock_response.raise_for_status.return_value = None

    with patch("app.service.sms_service.requests.post", return_value=mock_response) as mock_post:
        resp = admin_sms_client.post(
            "/main_admin/sms/send-test",
            json={"message": "Test direttivo"},
            content_type="application/json",
        )

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["recipients_count"] == 2  # 2 numeri in DIRETTIVO_PHONE_NUMBERS

    called_payload = mock_post.call_args.kwargs["json"]
    sent_numbers = {r["value"] for r in called_payload["sms"]["recipients"]["gsm"]}
    assert sent_numbers == {"+39333111222", "+39347999888"}


def test_sms_send_test_logs_as_sms_test(sms_app, admin_sms_client):
    mock_response = MagicMock()
    mock_response.json.return_value = {"status": "OK"}
    mock_response.raise_for_status.return_value = None

    with patch("app.service.sms_service.requests.post", return_value=mock_response):
        admin_sms_client.post(
            "/main_admin/sms/send-test",
            json={"message": "Verifica mittente"},
            content_type="application/json",
        )

    with sms_app.app_context():
        log = ActivityLog.query.filter_by(action="SMS_TEST").first()
        assert log is not None
        assert "Verifica mittente" in log.description


def test_sms_send_test_fails_without_direttivo_config(sms_app, sms_client):
    sms_app.config["DIRETTIVO_PHONE_NUMBERS"] = ""

    with sms_app.app_context():
        pwd = bcrypt.generate_password_hash("pass").decode()
        admin = Operator(
            operator_username="admin2",
            operator_password=pwd,
            operator_first_name="A",
            operator_last_name="B",
            operator_is_admin=True,
        )
        db.session.add(admin)
        db.session.commit()

    sms_client.post("/login_operator", data={"username": "admin2", "password": "pass"}, follow_redirects=True)

    resp = sms_client.post(
        "/main_admin/sms/send-test",
        json={"message": "Test"},
        content_type="application/json",
    )
    assert resp.status_code == 400
    assert "DIRETTIVO_PHONE_NUMBERS" in resp.get_json()["error"]
