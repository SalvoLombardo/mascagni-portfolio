from app.service import membership_card_service as card


def test_card_token_roundtrip(db_session, app):
    with app.test_request_context():
        token = card.build_card_token(7, 2026)
        assert card.verify_card_token(token) == (7, 2026)


def test_card_token_tampered_returns_none(db_session, app):
    with app.test_request_context():
        token = card.build_card_token(7, 2026)
        assert card.verify_card_token(token + "x") is None


def test_card_token_expired_returns_none(db_session, app):
    with app.test_request_context():
        token = card.build_card_token(7, 2026)
        assert card.verify_card_token(token, max_age=-1) is None


def test_generate_membership_qr_returns_png(db_session, app):
    with app.test_request_context():
        stream = card.generate_membership_qr(7, 2026)
    assert stream.read(8).startswith(b"\x89PNG")
