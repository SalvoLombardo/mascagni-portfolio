from app.models import PhysicalTicket, SubscriptionCampaign
from flask import current_app, flash
from datetime import datetime, timezone

def assign_ticket(ticket_number, operator_id):
    current_year = datetime.now(timezone.utc).year
    campaign = SubscriptionCampaign.query.filter_by(campaign_year=current_year).first()

    if not campaign:
        flash(f'Attenzione: nessuna campagna attiva per l\'anno {current_year}')
        return

    physical = PhysicalTicket.query.filter_by(
        physical_ticket_number=ticket_number,
        campaign_id=campaign.campaign_id
    ).first()

    if physical and physical.physical_ticket_is_available == True and physical.assigned_to_operator_id == None:
        physical.assigned_to_operator_id = operator_id
    else:
        flash(f'Attenzione il biglietto numero {ticket_number} è stato venduto o già assegnato ad un altro operatore')


def return_ticket(ticket_number, operator_id):
    current_year = datetime.now(timezone.utc).year
    campaign = SubscriptionCampaign.query.filter_by(campaign_year=current_year).first()

    if not campaign:
        flash(f'Attenzione: nessuna campagna attiva per l\'anno {current_year}')
        return False

    physical = PhysicalTicket.query.filter_by(
        physical_ticket_number=ticket_number,
        campaign_id=campaign.campaign_id
    ).first()

    if physical and physical.physical_ticket_is_available == True and physical.assigned_to_operator_id == operator_id:
        physical.assigned_to_operator_id = None
        return True
    else:
        flash(f'Attenzione: il biglietto numero {ticket_number} non può essere restituito (venduto o non assegnato a questo operatore)')
        return False
        