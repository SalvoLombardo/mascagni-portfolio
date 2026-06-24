"""Service per il check-in degli eventi (Track D — sotto-feature d2).

Lo spettatore pagante (non socio) riceve un QR legato alla sua prenotazione, valido per
quell'evento. L'operatore lo inquadra con la fotocamera nativa → si apre l'URL di check-in
firmato → conferma la presenza. Vedi app/docs/QR_CHECKIN_FEATURE_PLANNING.md.
"""
from datetime import datetime, timezone

from flask import current_app, url_for
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

from app.extension import db
from app.models import Reservation, Event
from app.service.qr_utils import qr_png

CHECKIN_SALT = "event-checkin"
# Il QR si genera a ridosso dell'evento: una finestra di 7 giorni lo mantiene "temporaneo".
CHECKIN_TOKEN_MAX_AGE = 60 * 60 * 24 * 7


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def build_checkin_token(reservation_id):
    return _serializer().dumps(reservation_id, salt=CHECKIN_SALT)


def verify_checkin_token(token, max_age=CHECKIN_TOKEN_MAX_AGE):
    """Ritorna il reservation_id se il token è valido e non scaduto, altrimenti None."""
    try:
        return _serializer().loads(token, salt=CHECKIN_SALT, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def generate_reservation_qr(reservation_id):
    """PNG del QR che codifica l'URL di check-in firmato per la prenotazione."""
    token = build_checkin_token(reservation_id)
    url = url_for("events.checkin", token=token, _external=True)
    return qr_png(url)


def do_checkin(reservation_id):
    """Marca la prenotazione come presente. Idempotente. Ritorna False se inesistente."""
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None:
        return False
    reservation.checked_in = True
    reservation.checked_in_at = datetime.now(timezone.utc)
    db.session.commit()
    return True


def undo_checkin(reservation_id):
    """Annulla un check-in (errore all'ingresso). Ritorna False se inesistente."""
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None:
        return False
    reservation.checked_in = False
    reservation.checked_in_at = None
    db.session.commit()
    return True


def get_event_attendance(event_id):
    """Conteggi presenze per un evento: prenotazioni vs presenti, posti vs posti presenti."""
    event = db.session.get(Event, event_id)
    if event is None:
        return None
    reservations = event.reservations
    return {
        "event": event,
        "total_reservations": len(reservations),
        "checked_in_reservations": sum(1 for r in reservations if r.checked_in),
        "total_seats": sum(r.num_seats for r in reservations),
        "checked_in_seats": sum(r.num_seats for r in reservations if r.checked_in),
    }
