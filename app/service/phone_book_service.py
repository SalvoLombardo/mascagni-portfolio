from app.extension import db
from app.models import SubscriptionCampaign,PhysicalTicket,Subscription,Subscriber,ExtraContact
from flask_login import current_user
import pandas as pd
import csv
from io import BytesIO, StringIO


def get_extra_contacts():
    return [(c.first_name, c.last_name, c.phone_number)
            for c in ExtraContact.query.order_by(ExtraContact.last_name).all()]



def get_sub_for_telephone_book(current_year):
    subscribers = db.session.query(
        Subscriber.subscriber_first_name,
        Subscriber.subscriber_last_name,
        Subscriber.subscriber_phone_number
    ).join(Subscription, Subscriber.subscriber_id == Subscription.subscriber_id)\
    .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
    .filter(SubscriptionCampaign.campaign_year == current_year)\
    .filter(Subscriber.is_anonymized == False)\
    .order_by(Subscriber.subscriber_last_name)\
    .all()

    formatted_subscribers=[]
    subscriber_without_phone=[]

    for first_name, last_name, phone in subscribers:
        string= f'{phone} , {last_name} {first_name}'
        if phone:
            formatted_subscribers.append(string)
        else:
            subscriber_without_phone.append(string)

    for first_name, last_name, phone in get_extra_contacts():
        formatted_subscribers.append(f'{phone} , {last_name} {first_name}')

    return  formatted_subscribers , subscriber_without_phone



#Block for get excel output
def get_phonebook_subscribers(current_year):
    subscribers = db.session.query(
        Subscriber.subscriber_first_name,
        Subscriber.subscriber_last_name,
        Subscriber.subscriber_phone_number
    ).join(Subscription, Subscriber.subscriber_id == Subscription.subscriber_id)\
     .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
     .filter(SubscriptionCampaign.campaign_year == current_year)\
     .filter(Subscriber.subscriber_phone_number != None)\
     .filter(Subscriber.subscriber_phone_number != '')\
     .order_by(Subscriber.subscriber_last_name)\
     .all()
    return list(subscribers) + get_extra_contacts()

def format_phonebook_rows(subscribers):
    return [f"{phone} , {last} {first}" for first, last, phone in subscribers if phone and phone.strip()]

def generate_phonebook_excel(formatted_rows):
    df = pd.DataFrame(formatted_rows, columns=["Numero , Nome Cognome"])
    output = BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False)
    output.seek(0)
    return output


def generate_whatsapp_contacts_csv(current_year):
    subscribers = db.session.query(
        Subscriber.subscriber_first_name,
        Subscriber.subscriber_last_name,
        Subscriber.subscriber_phone_number
    ).join(Subscription, Subscriber.subscriber_id == Subscription.subscriber_id)\
     .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
     .filter(SubscriptionCampaign.campaign_year == current_year)\
     .filter(Subscriber.subscriber_phone_number != None)\
     .filter(Subscriber.subscriber_phone_number != '')\
     .order_by(Subscriber.subscriber_last_name)\
     .all()

    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(['Name', 'Phone 1 - Value', 'Phone 1 - Type'])

    for first_name, last_name, phone in subscribers:
        if phone and phone.strip():
            contact_name = f'Mascagni{current_year} - {last_name} {first_name}'
            writer.writerow([contact_name, phone.strip(), 'Mobile'])

    # UTF-8 BOM per compatibilità con Google Contacts e Android
    output = BytesIO()
    output.write(buffer.getvalue().encode('utf-8-sig'))
    output.seek(0)
    return output


def generate_whatsapp_contacts_vcf(current_year):
    subscribers = db.session.query(
        Subscriber.subscriber_first_name,
        Subscriber.subscriber_last_name,
        Subscriber.subscriber_phone_number
    ).join(Subscription, Subscriber.subscriber_id == Subscription.subscriber_id)\
     .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
     .filter(SubscriptionCampaign.campaign_year == current_year)\
     .filter(Subscriber.subscriber_phone_number != None)\
     .filter(Subscriber.subscriber_phone_number != '')\
     .order_by(Subscriber.subscriber_last_name)\
     .all()

    lines = []
    for first_name, last_name, phone in list(subscribers) + get_extra_contacts():
        if phone and phone.strip():
            contact_name = f'Mascagni{current_year} - {last_name} {first_name}'
            lines.append('BEGIN:VCARD')
            lines.append('VERSION:3.0')
            lines.append(f'FN:{contact_name}')
            lines.append(f'TEL;TYPE=CELL:{phone.strip()}')
            lines.append('END:VCARD')

    output = BytesIO()
    output.write('\n'.join(lines).encode('utf-8'))
    output.seek(0)
    return output
