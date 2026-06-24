from sqlalchemy import case, func

from app.extension import db
from app.models import Subscriber, Subscription, SubscriptionCampaign


def get_available_years():
    """Lista degli anni per cui esiste una campagna, in ordine crescente."""
    rows = SubscriptionCampaign.query.order_by(SubscriptionCampaign.campaign_year).all()
    return [c.campaign_year for c in rows]


def get_subscriptions_trend():
    """Numero di abbonamenti per anno di campagna, con suddivisione pagato/non pagato."""
    rows = (
        db.session.query(
            SubscriptionCampaign.campaign_year,
            func.count(Subscription.subscription_id),
            func.sum(case((Subscription.subscription_is_paid.is_(True), 1), else_=0)),
        )
        .outerjoin(Subscription, Subscription.campaign_id == SubscriptionCampaign.campaign_id)
        .group_by(SubscriptionCampaign.campaign_year)
        .order_by(SubscriptionCampaign.campaign_year)
        .all()
    )

    trend = []
    for year, total, paid in rows:
        total = total or 0
        paid = paid or 0
        trend.append({
            "year": year,
            "total": total,
            "paid": paid,
            "unpaid": total - paid,
        })
    return trend


def get_payment_distribution(year):
    """Pagato vs non pagato e distribuzione dei metodi di pagamento per l'anno indicato."""
    campaign = SubscriptionCampaign.query.filter_by(campaign_year=year).first()
    if not campaign:
        return {"total": 0, "paid": 0, "unpaid": 0, "methods": {}}

    subscriptions = Subscription.query.filter_by(campaign_id=campaign.campaign_id)
    total = subscriptions.count()
    paid = subscriptions.filter_by(subscription_is_paid=True).count()

    method_rows = (
        db.session.query(Subscription.subscription_payment_method, func.count(Subscription.subscription_id))
        .filter(Subscription.campaign_id == campaign.campaign_id)
        .group_by(Subscription.subscription_payment_method)
        .all()
    )
    methods = {(method or "non specificato"): count for method, count in method_rows}

    return {
        "total": total,
        "paid": paid,
        "unpaid": total - paid,
        "methods": methods,
    }


def get_historical_members():
    """Tutti gli abbonati di sempre, con l'elenco degli anni in cui si sono abbonati."""
    rows = (
        db.session.query(
            Subscriber.subscriber_id,
            Subscriber.subscriber_first_name,
            Subscriber.subscriber_last_name,
            SubscriptionCampaign.campaign_year,
        )
        .join(Subscription, Subscription.subscriber_id == Subscriber.subscriber_id)
        .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)
        .order_by(Subscriber.subscriber_last_name, Subscriber.subscriber_first_name, SubscriptionCampaign.campaign_year)
        .all()
    )

    members = {}
    for subscriber_id, first_name, last_name, year in rows:
        member = members.setdefault(subscriber_id, {
            "subscriber_id": subscriber_id,
            "full_name": f"{first_name} {last_name}",
            "years": [],
        })
        member["years"].append(year)

    return list(members.values())


def get_non_renewed(year):
    """Abbonati presenti nell'anno precedente ma non nell'anno indicato (churn)."""
    previous_campaign = SubscriptionCampaign.query.filter_by(campaign_year=year - 1).first()
    if not previous_campaign:
        return []

    current_campaign = SubscriptionCampaign.query.filter_by(campaign_year=year).first()

    previous_subscriber_ids = {
        s.subscriber_id for s in Subscription.query.filter_by(campaign_id=previous_campaign.campaign_id).all()
    }

    current_subscriber_ids = set()
    if current_campaign:
        current_subscriber_ids = {
            s.subscriber_id for s in Subscription.query.filter_by(campaign_id=current_campaign.campaign_id).all()
        }

    churned_ids = previous_subscriber_ids - current_subscriber_ids
    if not churned_ids:
        return []

    return (
        Subscriber.query.filter(Subscriber.subscriber_id.in_(churned_ids))
        .order_by(Subscriber.subscriber_last_name, Subscriber.subscriber_first_name)
        .all()
    )
