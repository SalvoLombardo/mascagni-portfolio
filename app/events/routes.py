from flask import request, redirect, url_for, render_template, flash
from flask_login import login_required, current_user
from app.extension import db
from app.decorators import admin_required

from app.events import events_bp
from app.events.forms import CreateEventForm, ReservationForm, DeleteForm
from app.service import event_service
from app.service import activity_log_service as activity_log


#####################################################################
#################         EVENT MANAGEMENT       ####################
#################            SECTION             ####################
@events_bp.route('/events/', methods=['GET'])
@login_required
def event_list():
    events = event_service.get_all_events()
    delete_form = DeleteForm()
    return render_template('events/event_list.html', events=events, delete_form=delete_form)


@events_bp.route('/events/create', methods=['GET', 'POST'])
@admin_required
def create_event():
    form = CreateEventForm()

    if form.validate_on_submit():
        event = event_service.create_event(
            name=form.event_name.data.strip(),
            date=form.event_date.data
        )
        activity_log.log_activity(
            current_user.operator_id, 'CREATE_EVENT',
            f"Creato evento: {event.event_name} ({event.event_date})",
            target_type='Event'
        )
        db.session.commit()
        flash('Evento creato con successo')
        return redirect(url_for('events.event_list'))

    return render_template('events/create_event.html', form=form)


@events_bp.route('/events/<int:event_id>/delete', methods=['POST'])
@admin_required
def delete_event(event_id):
    event = event_service.get_event_or_404(event_id)
    event_name = event.event_name

    if event_service.delete_event(event_id):
        activity_log.log_activity(
            current_user.operator_id, 'DELETE_EVENT',
            f"Eliminato evento: {event_name}",
            target_id=event_id, target_type='Event'
        )
        db.session.commit()
        flash('Evento eliminato con tutte le sue prenotazioni')
    else:
        flash('Errore durante la cancellazione', 'error')

    return redirect(url_for('events.event_list'))


#####################################################################
#################     RESERVATION MANAGEMENT     ####################
#################            SECTION             ####################
@events_bp.route('/events/<int:event_id>/reservations', methods=['GET'])
@login_required
def reservation_list(event_id):
    event = event_service.get_event_or_404(event_id)
    total_seats = sum(r.num_seats for r in event.reservations)
    delete_form = DeleteForm()
    return render_template('events/reservation_list.html', event=event, total_seats=total_seats, delete_form=delete_form)


@events_bp.route('/events/<int:event_id>/reservations/add', methods=['GET', 'POST'])
@login_required
def add_reservation(event_id):
    event = event_service.get_event_or_404(event_id)
    form = ReservationForm()

    if form.validate_on_submit():
        first_name = form.spectator_first_name.data.strip().capitalize()
        last_name = form.spectator_last_name.data.strip().capitalize()
        num_seats = form.num_seats.data

        reservation = event_service.add_reservation(
            event_id=event_id,
            operator_id=current_user.operator_id,
            first_name=first_name,
            last_name=last_name,
            num_seats=num_seats
        )
        activity_log.log_activity(
            current_user.operator_id, 'ADD_RESERVATION',
            f"Prenotazione: {first_name} {last_name} ({num_seats} posti) per {event.event_name}",
            target_id=event_id, target_type='Reservation'
        )
        db.session.commit()
        flash('Prenotazione aggiunta')
        return redirect(url_for('events.reservation_list', event_id=event_id))

    return render_template('events/add_reservation.html', form=form, event=event)


@events_bp.route('/events/<int:event_id>/reservations/<int:reservation_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_reservation(event_id, reservation_id):
    event = event_service.get_event_or_404(event_id)
    from app.models import Reservation
    reservation = Reservation.query.get_or_404(reservation_id)

    form = ReservationForm()

    if request.method == 'GET':
        form.spectator_first_name.data = reservation.spectator_first_name
        form.spectator_last_name.data = reservation.spectator_last_name
        form.num_seats.data = reservation.num_seats

    if form.validate_on_submit():
        first_name = form.spectator_first_name.data.strip().capitalize()
        last_name = form.spectator_last_name.data.strip().capitalize()
        num_seats = form.num_seats.data

        event_service.update_reservation(reservation_id, first_name, last_name, num_seats)
        activity_log.log_activity(
            current_user.operator_id, 'EDIT_RESERVATION',
            f"Modificata prenotazione: {first_name} {last_name} ({num_seats} posti) per {event.event_name}",
            target_id=reservation_id, target_type='Reservation'
        )
        db.session.commit()
        flash('Prenotazione aggiornata')
        return redirect(url_for('events.reservation_list', event_id=event_id))

    return render_template('events/edit_reservation.html', form=form, event=event, reservation=reservation)


@events_bp.route('/events/<int:event_id>/reservations/<int:reservation_id>/delete', methods=['POST'])
@login_required
def delete_reservation(event_id, reservation_id):
    if event_service.delete_reservation(reservation_id):
        activity_log.log_activity(
            current_user.operator_id, 'DELETE_RESERVATION',
            f"Eliminata prenotazione id={reservation_id} per evento id={event_id}",
            target_id=reservation_id, target_type='Reservation'
        )
        db.session.commit()
        flash('Prenotazione eliminata')
    else:
        flash('Errore durante la cancellazione', 'error')

    return redirect(url_for('events.reservation_list', event_id=event_id))
