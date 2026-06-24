from flask import request, redirect, url_for, render_template, flash, send_file, abort
from flask_login import login_required, current_user
from app.extension import db
from app.decorators import admin_required

from app.events import events_bp
from app.events.forms import CreateEventForm, ReservationForm, DeleteForm
from app.service import event_service
from app.service import checkin_service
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


#####################################################################
#################      QR CHECK-IN (Track D - d2)    ################
#################            SECTION             ####################
@events_bp.route('/events/<int:event_id>/reservations/qr', methods=['GET'])
@login_required
def reservations_qr(event_id):
    """Lista delle prenotazioni con un QR stampabile per ciascuna (da tenere all'ingresso)."""
    event = event_service.get_event_or_404(event_id)
    # Link di check-in cliccabile (stesso URL del QR): utile da desktop e per la demo.
    checkin_links = {
        r.reservation_id: url_for('events.checkin',
                                  token=checkin_service.build_checkin_token(r.reservation_id))
        for r in event.reservations
    }
    return render_template('events/reservations_qr.html', event=event, checkin_links=checkin_links)


@events_bp.route('/events/reservation/<int:reservation_id>/qr.png', methods=['GET'])
@login_required
def reservation_qr_png(reservation_id):
    """PNG del QR di check-in per la singola prenotazione."""
    from app.models import Reservation
    if db.session.get(Reservation, reservation_id) is None:
        abort(404)
    return send_file(
        checkin_service.generate_reservation_qr(reservation_id),
        mimetype='image/png',
        download_name=f'checkin_{reservation_id}.png'
    )


@events_bp.route('/events/checkin/<token>', methods=['GET', 'POST'])
@login_required
def checkin(token):
    """Pagina di conferma check-in: si apre inquadrando il QR con la fotocamera nativa."""
    from app.models import Reservation
    reservation_id = checkin_service.verify_checkin_token(token)
    if reservation_id is None:
        flash('QR non valido o scaduto.', 'error')
        return redirect(url_for('events.event_list'))

    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None:
        flash('Prenotazione inesistente.', 'error')
        return redirect(url_for('events.event_list'))

    if request.method == 'POST':
        action = request.form.get('action', 'checkin')
        if action == 'undo':
            checkin_service.undo_checkin(reservation_id)
            log_action, msg = 'EVENT_CHECKIN_UNDO', 'Check-in annullato.'
        else:
            checkin_service.do_checkin(reservation_id)
            log_action, msg = 'EVENT_CHECKIN', 'Presenza confermata.'

        activity_log.log_activity(
            current_user.operator_id, log_action,
            f"{msg} Prenotazione {reservation.spectator_first_name} "
            f"{reservation.spectator_last_name} (id={reservation_id})",
            target_id=reservation_id, target_type='Reservation'
        )
        db.session.commit()
        flash(msg)
        return redirect(url_for('events.checkin', token=token))

    return render_template('events/checkin_confirm.html', reservation=reservation, token=token)


@events_bp.route('/events/<int:event_id>/attendance', methods=['GET'])
@login_required
def attendance(event_id):
    """Report presenze: prenotati vs presenti, posti totali vs posti presenti."""
    data = checkin_service.get_event_attendance(event_id)
    if data is None:
        abort(404)
    return render_template('events/attendance.html', data=data)
