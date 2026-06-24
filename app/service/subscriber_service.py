from datetime import datetime, timezone
from difflib import SequenceMatcher
from flask import session,flash
from app.extension import db
from app.models import (Subscriber, Subscription,SubscriptionCampaign,PhysicalTicket, Operator)
from sqlalchemy import exists, and_, or_
from wtforms import ValidationError

SIMILARITY_THRESHOLD = 0.75

def get_available_tickets_for_operator(operator_id):
    return PhysicalTicket.query.filter(
            PhysicalTicket.physical_ticket_is_available == True,
            PhysicalTicket.assigned_to_operator_id == operator_id
        ).all()

def build_name_filter(first_name, last_name):
    """Builds a flexible name filter: ILIKE for partial matching + swapped name/surname."""
    return or_(
        and_(
            Subscriber.subscriber_first_name.ilike(f'%{first_name}%'),
            Subscriber.subscriber_last_name.ilike(f'%{last_name}%')
        ),
        and_(
            Subscriber.subscriber_first_name.ilike(f'%{last_name}%'),
            Subscriber.subscriber_last_name.ilike(f'%{first_name}%')
        )
    )

def find_duplicates(first_name,last_name):
    """Broader search for duplicate detection using fuzzy matching on last name.
    Catches similar names like Perotti/Pierotti, Pellegrino/Pellegrini.
    The operator will then manually confirm if it's the same person."""
    # Gli abbonati anonimizzati (diritto all'oblio) non devono comparire tra i duplicati.
    all_subscribers = Subscriber.query.filter(Subscriber.is_anonymized == False).all()
    matches = []
    first_lower = first_name.lower()
    last_lower = last_name.lower()

    for sub in all_subscribers:
        sub_last = sub.subscriber_last_name.lower()
        if (SequenceMatcher(None, last_lower, sub_last).ratio() >= SIMILARITY_THRESHOLD or
                SequenceMatcher(None, first_lower, sub_last).ratio() >= SIMILARITY_THRESHOLD):
            matches.append(sub)

    return matches

def build_pending_subscribers_data(form, operator_id, campaign_id):#passing operator_id and campaign_id, the only variables that doesn't exists in form
    return {
                'first_name': form.first_name.data.strip().capitalize(),#Pass the data direct trough the form "form = AddSubscriberForm()""
                'last_name': form.last_name.data.strip().capitalize(),
                'phone_number': form.phone_number.data.replace(" ",""),
                'note': form.note.data,
                'is_paid': form.is_paid.data,
                'payment_method': form.payment_method.data,
                'subscription_note': form.subscription_note.data,
                'ticket_id': form.ticket_id.data,
                'campaign_id':campaign_id,
                'operator_id':operator_id,
                'subscription_assigned_at':datetime.now(timezone.utc)
            }
        
def get_subscription_this_year(subscriber_id :int): #This gives me a boolean result to just know if it's true or not
    current_year = datetime.now(timezone.utc).year
    return db.session.query(
        exists().where(
            and_(Subscription.subscriber_id == subscriber_id,
                 Subscription.campaign_id == SubscriptionCampaign.campaign_id,
                 SubscriptionCampaign.campaign_year == current_year)
        )
    ).scalar() #Using scalar for boolean result

def save_new_subscriber_and_subscription(data, is_new_subscriber):
    
    if is_new_subscriber:
        
        #I use the boolean variable is_new_subscriber to create a diffrent way to add an existing subscriber
        #with a new subscription
        #and an already subscriber with a new subscription
        new_subscriber=Subscriber(
            subscriber_first_name=data['first_name'],
            subscriber_last_name=data['last_name'],
            subscriber_phone_number=data['phone_number'],
            subscriber_note=data['note']
        )
        db.session.add(new_subscriber)
        db.session.flush() #Using 'flush' to be sure that there will not be a problem with the second commit(in new subscription section)

        subscriber_id= new_subscriber.subscriber_id # An important aspect is that a new subscriber got a new id and
                                                    # this variable is passed on new subscription section(down below)

    else:
        subscriber_id= data['existing_subscriber_id']# but the id in this case is different beacuse it already exist

    
    is_subscribed_this_year=get_subscription_this_year(subscriber_id)

    if not is_subscribed_this_year:
        
        new_subscription= Subscription( 
            subscription_is_paid=data.get('is_paid', False),
            subscription_payment_method=data.get('payment_method', None),
            subscription_note=data.get('subscription_note', ''),
            physical_ticket_id=data['ticket_id'],
            subscriber_id=subscriber_id, # so this variable depends on result of the previous situation 
            campaign_id=data['campaign_id'],
            operator_id=data['operator_id'],
            subscription_assigned_at=data['subscription_assigned_at']
        )
        
        db.session.add(new_subscription)

        physical_ticket = db.session.get(PhysicalTicket, data['ticket_id'])
        if not physical_ticket:
            db.session.rollback()
            return False

        physical_ticket.physical_ticket_is_available = False

        db.session.commit()
        return True
    
    else:
        flash("Abbonato già iscritto per l'anno corrente", "warning")
        return False

def get_subscriber_not_paid_by_operator(operator_id):
    current_year = datetime.now(timezone.utc).year
    query = (
        Subscription.query
        .join(PhysicalTicket)
        .join(SubscriptionCampaign,
              Subscription.campaign_id == SubscriptionCampaign.campaign_id)
        .filter(
            Subscription.subscription_is_paid == False,
            PhysicalTicket.physical_ticket_is_available == False,
            SubscriptionCampaign.campaign_year == current_year
        )
    )
    if operator_id is not None:
        query = query.filter(Subscription.operator_id == operator_id)
    return query.all()

def find_subscriber_by_operator(subscriber_first_name,subscriber_last_name,operator_id):
    if operator_id is not None:#if operator_id=None means he's an Admin so we can search every subscriber 

        return db.session.query(
                Subscriber.subscriber_id,
                Subscriber.subscriber_first_name,
                Subscriber.subscriber_last_name,
                PhysicalTicket.physical_ticket_number
            )\
            .join(Subscription, Subscriber.subscriber_id == Subscription.subscriber_id)\
            .join(PhysicalTicket, Subscription.physical_ticket_id == PhysicalTicket.physical_ticket_id)\
            .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
            .filter(
                build_name_filter(subscriber_first_name, subscriber_last_name),
                Subscriber.is_anonymized == False,
                Subscription.operator_id == operator_id,
                SubscriptionCampaign.campaign_year == datetime.now(timezone.utc).year
            )\
            .all()
    else:
        return db.session.query(
                Subscriber.subscriber_id,
                Subscriber.subscriber_first_name,
                Subscriber.subscriber_last_name,
                PhysicalTicket.physical_ticket_number
            )\
            .join(Subscription, Subscriber.subscriber_id == Subscription.subscriber_id)\
            .join(PhysicalTicket, Subscription.physical_ticket_id == PhysicalTicket.physical_ticket_id)\
            .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
            .filter(
                build_name_filter(subscriber_first_name, subscriber_last_name),
                Subscriber.is_anonymized == False,
                SubscriptionCampaign.campaign_year == datetime.now(timezone.utc).year
            )\
            .all()

def get_subscriber_and_current_physical_ticket(subscriber_id):
    return db.session.query(
        Subscriber.subscriber_first_name,
        Subscriber.subscriber_last_name,
        Subscriber.subscriber_phone_number,
        Subscriber.subscriber_note,
        PhysicalTicket.physical_ticket_number,
        PhysicalTicket.physical_ticket_id,
        Subscription.subscription_is_paid,
        Subscription.subscription_payment_method,
    )\
    .join(Subscription, Subscriber.subscriber_id == Subscription.subscriber_id)\
    .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
    .join(PhysicalTicket, Subscription.physical_ticket_id == PhysicalTicket.physical_ticket_id)\
    .filter(
        Subscriber.subscriber_id == subscriber_id,
        SubscriptionCampaign.campaign_year == datetime.now(timezone.utc).year
    )\
    .first()
