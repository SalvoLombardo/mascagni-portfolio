from app.service import dashboard_service
from tests.factories import make_campaign, make_subscriber, make_subscription


def test_get_available_years(db_session):
    make_campaign(2023)
    make_campaign(2024)

    years = dashboard_service.get_available_years()

    assert years == [2023, 2024]


def test_get_subscriptions_trend(db_session):
    make_campaign(2023)  # campaign_id=1
    make_subscriber('Mario', 'Rossi', '123')   # subscriber_id=1
    make_subscriber('Paolo', 'Gallo', '456')   # subscriber_id=2
    make_subscription(True, 'contanti', '', 1, 1, 1, 1)
    make_subscription(False, 'non_pagato', '', 2, 2, 1, 1)

    make_campaign(2024)  # campaign_id=2
    make_subscriber('Anna', 'Bianchi', '789')  # subscriber_id=3
    make_subscription(True, 'bonifico', '', 3, 3, 2, 1)

    trend = dashboard_service.get_subscriptions_trend()

    assert trend == [
        {"year": 2023, "total": 2, "paid": 1, "unpaid": 1},
        {"year": 2024, "total": 1, "paid": 1, "unpaid": 0},
    ]


def test_get_payment_distribution(db_session):
    make_campaign(2023)  # campaign_id=1
    make_subscriber('Mario', 'Rossi', '123')
    make_subscriber('Paolo', 'Gallo', '456')
    make_subscriber('Anna', 'Bianchi', '789')
    make_subscription(True, 'contanti', '', 1, 1, 1, 1)
    make_subscription(True, 'bonifico', '', 2, 2, 1, 1)
    make_subscription(False, 'non_pagato', '', 3, 3, 1, 1)

    stats = dashboard_service.get_payment_distribution(2023)

    assert stats["total"] == 3
    assert stats["paid"] == 2
    assert stats["unpaid"] == 1
    assert stats["methods"] == {"contanti": 1, "bonifico": 1, "non_pagato": 1}


def test_get_payment_distribution_no_campaign(db_session):
    stats = dashboard_service.get_payment_distribution(2099)

    assert stats == {"total": 0, "paid": 0, "unpaid": 0, "methods": {}}


def test_get_historical_members(db_session):
    make_campaign(2023)  # campaign_id=1
    make_campaign(2024)  # campaign_id=2

    make_subscriber('Mario', 'Rossi', '123')  # subscriber_id=1, abbonato entrambi gli anni
    make_subscriber('Paolo', 'Gallo', '456')  # subscriber_id=2, solo 2023

    make_subscription(True, 'contanti', '', 1, 1, 1, 1)
    make_subscription(True, 'contanti', '', 2, 1, 2, 1)
    make_subscription(True, 'contanti', '', 3, 2, 1, 1)

    members = dashboard_service.get_historical_members()
    members_by_id = {m["subscriber_id"]: m for m in members}

    assert members_by_id[1]["years"] == [2023, 2024]
    assert members_by_id[2]["years"] == [2023]


def test_get_non_renewed(db_session):
    make_campaign(2023)  # campaign_id=1
    make_campaign(2024)  # campaign_id=2

    make_subscriber('Mario', 'Rossi', '123')   # subscriber_id=1, si rinnova
    make_subscriber('Paolo', 'Gallo', '456')   # subscriber_id=2, non si rinnova

    make_subscription(True, 'contanti', '', 1, 1, 1, 1)
    make_subscription(True, 'contanti', '', 2, 1, 2, 1)
    make_subscription(True, 'contanti', '', 3, 2, 1, 1)

    non_renewed = dashboard_service.get_non_renewed(2024)

    assert len(non_renewed) == 1
    assert non_renewed[0].subscriber_last_name == 'Gallo'


def test_get_non_renewed_no_previous_campaign(db_session):
    make_campaign(2024)

    non_renewed = dashboard_service.get_non_renewed(2024)

    assert non_renewed == []
