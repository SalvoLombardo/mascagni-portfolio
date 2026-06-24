"""Service per la tessera digitale del socio (Track D — sotto-feature d1).

Il socio ha un rapporto associativo continuativo: riceve un QR fisso valido per tutto l'anno
campagna. Il QR codifica un URL di verifica firmato; chi lo inquadra vede se l'abbonamento è
valido per quell'anno. Vedi app/docs/QR_CHECKIN_FEATURE_PLANNING.md.
"""
from flask import current_app, url_for
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

from app.service.qr_utils import qr_png

CARD_SALT = "membership-card"
# La tessera vale una stagione: scadenza a ~1 anno.
CARD_TOKEN_MAX_AGE = 60 * 60 * 24 * 366


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def build_card_token(subscriber_id, year):
    return _serializer().dumps({"sid": subscriber_id, "year": year}, salt=CARD_SALT)


def verify_card_token(token, max_age=CARD_TOKEN_MAX_AGE):
    """Ritorna (subscriber_id, year) se il token è valido e non scaduto, altrimenti None."""
    try:
        data = _serializer().loads(token, salt=CARD_SALT, max_age=max_age)
        return data["sid"], data["year"]
    except (BadSignature, SignatureExpired, KeyError, TypeError):
        return None


def generate_membership_qr(subscriber_id, year):
    """PNG del QR che codifica l'URL di verifica firmato della tessera."""
    token = build_card_token(subscriber_id, year)
    url = url_for("main.card_verify", token=token, _external=True)
    return qr_png(url)
