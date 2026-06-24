from datetime import date

from app.extension import db
from app.models import Event, Reservation
from app.service import checkin_service
from tests.factories import make_operator


def _event_with_reservations(app):
    op = make_operator(username="op_ck")
    event = Event(event_name="Concerto", event_date=date(2026, 12, 1))
    db.session.add(event)
    db.session.flush()
    r1 = Reservation(spectator_first_name="Anna", spectator_last_name="Bianchi",
                     num_seats=2, event_id=event.event_id, operator_id=op.operator_id)
    r2 = Reservation(spectator_first_name="Luca", spectator_last_name="Verdi",
                     num_seats=3, event_id=event.event_id, operator_id=op.operator_id)
    db.session.add_all([r1, r2])
    db.session.commit()
    return event, r1, r2


def test_checkin_token_roundtrip(db_session, app):
    with app.test_request_context():
        token = checkin_service.build_checkin_token(42)
        assert checkin_service.verify_checkin_token(token) == 42


def test_checkin_token_tampered_returns_none(db_session, app):
    with app.test_request_context():
        token = checkin_service.build_checkin_token(42)
        assert checkin_service.verify_checkin_token(token + "x") is None


def test_checkin_token_expired_returns_none(db_session, app):
    with app.test_request_context():
        token = checkin_service.build_checkin_token(42)
        # max_age=-1 forza la scadenza immediata.
        assert checkin_service.verify_checkin_token(token, max_age=-1) is None


def test_do_checkin_sets_flag_and_timestamp(db_session, app):
    _, r1, _ = _event_with_reservations(app)

    assert checkin_service.do_checkin(r1.reservation_id) is True

    refreshed = db.session.get(Reservation, r1.reservation_id)
    assert refreshed.checked_in is True
    assert refreshed.checked_in_at is not None


def test_do_checkin_idempotent_and_undo(db_session, app):
    _, r1, _ = _event_with_reservations(app)

    checkin_service.do_checkin(r1.reservation_id)
    checkin_service.do_checkin(r1.reservation_id)  # secondo check-in: nessun errore
    assert db.session.get(Reservation, r1.reservation_id).checked_in is True

    assert checkin_service.undo_checkin(r1.reservation_id) is True
    refreshed = db.session.get(Reservation, r1.reservation_id)
    assert refreshed.checked_in is False
    assert refreshed.checked_in_at is None


def test_do_checkin_nonexistent_returns_false(db_session, app):
    assert checkin_service.do_checkin(99999) is False


def test_get_event_attendance_counts(db_session, app):
    event, r1, r2 = _event_with_reservations(app)
    checkin_service.do_checkin(r1.reservation_id)  # 2 posti presenti

    data = checkin_service.get_event_attendance(event.event_id)
    assert data["total_reservations"] == 2
    assert data["checked_in_reservations"] == 1
    assert data["total_seats"] == 5
    assert data["checked_in_seats"] == 2


def test_generate_reservation_qr_returns_png(db_session, app):
    _, r1, _ = _event_with_reservations(app)
    with app.test_request_context():
        stream = checkin_service.generate_reservation_qr(r1.reservation_id)
    head = stream.read(8)
    assert head.startswith(b"\x89PNG")
