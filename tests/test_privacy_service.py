import json

from app.extension import db
from app.models import Subscriber, Subscription
from app.service.privacy_service import (
    collect_subscriber_data,
    export_subscriber_json,
    anonymize_subscriber,
    ANONYMIZED_FIRST_NAME,
)
from app.service.subscriber_service import find_duplicates, find_subscriber_by_operator
from tests.factories import (
    make_operator,
    make_campaign,
    make_ticket,
    make_subscriber,
    make_subscription,
)


def _subscriber_with_subscription(first="Mario", last="Rossi", phone="3331112222"):
    op = make_operator(username=f"op_{first}{last}")
    camp = make_campaign()
    sub = make_subscriber(first, last, phone, note="il barbiere")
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
    return sub, op


def test_collect_subscriber_data_includes_pii_and_subscriptions(db_session):
    sub, _ = _subscriber_with_subscription()

    data = collect_subscriber_data(sub.subscriber_id)

    assert data["subscriber"]["first_name"] == "Mario"
    assert data["subscriber"]["phone_number"] == "3331112222"
    assert len(data["subscriptions"]) == 1
    assert data["subscriptions"][0]["payment_method"] == "contanti"
    assert data["subscriptions"][0]["physical_ticket_number"] == 1


def test_collect_subscriber_data_nonexistent_returns_none(db_session):
    assert collect_subscriber_data(99999) is None


def test_export_subscriber_json_is_valid_json_with_all_data(db_session):
    sub, _ = _subscriber_with_subscription()

    stream = export_subscriber_json(sub.subscriber_id)
    payload = json.loads(stream.read().decode("utf-8"))

    assert payload["subscriber"]["last_name"] == "Rossi"
    assert payload["subscriber"]["note"] == "il barbiere"
    assert len(payload["subscriptions"]) == 1


def test_anonymize_subscriber_removes_pii_but_keeps_subscriptions(db_session):
    sub, _ = _subscriber_with_subscription()
    sub_id = sub.subscriber_id

    subscriptions_before = Subscription.query.filter_by(subscriber_id=sub_id).count()

    assert anonymize_subscriber(sub_id) is True

    refreshed = db.session.get(Subscriber, sub_id)
    assert refreshed.is_anonymized is True
    assert refreshed.anonymized_at is not None
    assert refreshed.subscriber_first_name == ANONYMIZED_FIRST_NAME
    assert refreshed.subscriber_last_name == f"#{sub_id}"
    assert refreshed.subscriber_phone_number is None
    assert refreshed.subscriber_note is None

    # Le statistiche aggregate restano intatte: le Subscription non vengono toccate.
    assert Subscription.query.filter_by(subscriber_id=sub_id).count() == subscriptions_before


def test_anonymize_subscriber_is_idempotent(db_session):
    sub, _ = _subscriber_with_subscription()

    assert anonymize_subscriber(sub.subscriber_id) is True
    # Seconda chiamata: già anonimizzato → nessun effetto.
    assert anonymize_subscriber(sub.subscriber_id) is False


def test_anonymize_subscriber_nonexistent_returns_false(db_session):
    assert anonymize_subscriber(99999) is False


def test_anonymized_subscriber_excluded_from_duplicates(db_session):
    make_subscriber("Mario", "Rossi", "0000")
    to_hide = make_subscriber("Mario", "Rossi", "1111")
    db_session.commit()

    anonymize_subscriber(to_hide.subscriber_id)

    results = find_duplicates("Mario", "Rossi")
    ids = {r.subscriber_id for r in results}
    assert to_hide.subscriber_id not in ids


def test_anonymized_subscriber_excluded_from_operator_search(db_session):
    sub, op = _subscriber_with_subscription(first="Anna", last="Bianchi")

    # Prima dell'anonimizzazione è trovabile.
    assert len(find_subscriber_by_operator("Anna", "Bianchi", op.operator_id)) == 1

    anonymize_subscriber(sub.subscriber_id)

    # Dopo, sparisce dalle ricerche operative.
    assert find_subscriber_by_operator("Anna", "Bianchi", op.operator_id) == []
