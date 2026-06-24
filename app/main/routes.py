from datetime import datetime, timezone

from flask import Blueprint, render_template, send_file, abort, request
from flask_login import login_required

from app.extension import db
from app.models import Subscriber, Subscription, SubscriptionCampaign
from app.service import membership_card_service

main_bp = Blueprint('main', __name__)


@main_bp.get('/')
def home():
    return render_template('home.html')


# ---------------------------------------------------------------------------
# Tessera digitale socio (Track D - d1)
# ---------------------------------------------------------------------------
def _has_subscription_for_year(subscriber_id, year):
    return db.session.query(Subscription.subscription_id)\
        .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
        .filter(Subscription.subscriber_id == subscriber_id,
                SubscriptionCampaign.campaign_year == year)\
        .first() is not None


def _default_card_year(subscriber_id):
    """Anno di default della tessera: l'ultimo anno di abbonamento del socio.

    Se il socio non ha abbonamenti, ripiega sull'anno solare corrente.
    """
    latest = db.session.query(db.func.max(SubscriptionCampaign.campaign_year))\
        .join(Subscription, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
        .filter(Subscription.subscriber_id == subscriber_id)\
        .scalar()
    return latest or datetime.now(timezone.utc).year


@main_bp.route('/subscriber/<int:subscriber_id>/card', methods=['GET'])
@login_required
def subscriber_card(subscriber_id):
    """Tessera digitale stampabile del socio (default: ultimo anno di abbonamento)."""
    subscriber = db.session.get(Subscriber, subscriber_id)
    if subscriber is None or subscriber.is_anonymized:
        abort(404)

    year = request.args.get('year', None, type=int) or _default_card_year(subscriber_id)
    is_valid = _has_subscription_for_year(subscriber_id, year)
    return render_template('card.html', subscriber=subscriber, year=year, is_valid=is_valid)


@main_bp.route('/subscriber/<int:subscriber_id>/card/qr.png', methods=['GET'])
@login_required
def subscriber_card_qr(subscriber_id):
    """PNG del QR della tessera (codifica l'URL di verifica firmato)."""
    subscriber = db.session.get(Subscriber, subscriber_id)
    if subscriber is None or subscriber.is_anonymized:
        abort(404)

    year = request.args.get('year', None, type=int) or _default_card_year(subscriber_id)
    return send_file(
        membership_card_service.generate_membership_qr(subscriber_id, year),
        mimetype='image/png',
        download_name=f'tessera_{subscriber_id}_{year}.png'
    )


@main_bp.route('/card/verify/<token>', methods=['GET'])
def card_verify(token):
    """Verifica pubblica della tessera: chi inquadra il QR vede se l'abbonamento è valido.

    È pubblica per definizione (una tessera si verifica al volo), ma mostra solo nome e anno.
    """
    decoded = membership_card_service.verify_card_token(token)
    if decoded is None:
        return render_template('card_verify.html', status='invalid'), 400

    subscriber_id, year = decoded
    subscriber = db.session.get(Subscriber, subscriber_id)
    if subscriber is None or subscriber.is_anonymized:
        return render_template('card_verify.html', status='invalid')

    valid = _has_subscription_for_year(subscriber_id, year)
    return render_template(
        'card_verify.html',
        status='valid' if valid else 'not_subscribed',
        subscriber=subscriber,
        year=year,
    )
