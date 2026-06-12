from app.extension import db
from app.models import Event, Reservation


def create_event(name, date):
    event = Event(event_name=name, event_date=date)
    db.session.add(event)
    return event


def delete_event(event_id):
    event = Event.query.get(event_id)
    if not event:
        return False
    db.session.delete(event)
    return True


def get_all_events():
    return Event.query.order_by(Event.event_date.desc()).all()


def get_event_or_404(event_id):
    return Event.query.get_or_404(event_id)


def add_reservation(event_id, operator_id, first_name, last_name, num_seats):
    reservation = Reservation(
        spectator_first_name=first_name,
        spectator_last_name=last_name,
        num_seats=num_seats,
        event_id=event_id,
        operator_id=operator_id
    )
    db.session.add(reservation)
    return reservation


def update_reservation(reservation_id, first_name, last_name, num_seats):
    reservation = Reservation.query.get(reservation_id)
    if not reservation:
        return False
    reservation.spectator_first_name = first_name
    reservation.spectator_last_name = last_name
    reservation.num_seats = num_seats
    return True


def delete_reservation(reservation_id):
    reservation = Reservation.query.get(reservation_id)
    if not reservation:
        return False
    db.session.delete(reservation)
    return True
