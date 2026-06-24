from flask import Blueprint,request,redirect,url_for,render_template,flash,session,current_app,jsonify
from flask_login import login_user, login_required,logout_user,current_user
from app.extension import db,bcrypt

from app.models import Operator,Subscriber,SubscriptionCampaign,Subscription,PhysicalTicket,ActivityLog,ExtraContact
from app.forms import AdminSignupForm, AdminLoginForm, NewCampaignEmptyButton,SearchSubscriberForm,ConfirmDelete,DeleteForm,SelectYearFormat,AssignPhysicalTickets,ReturnPhysicalTicketsForm,ExtraContactForm

from app.decorators import admin_required

from datetime import datetime, timezone

from .utils import assign_ticket, return_ticket
from app.service import subscriber_service
from flask import send_file



from app.service import authentication_service as auth_service
from app.service import admin_service as admin_service
from app.service import phone_book_service as phone_book_service
from app.service import activity_log_service as activity_log
from app.service import sms_service
from app.service import dashboard_service
from app.service import privacy_service



admin_bp= Blueprint('admin', __name__)


#####################################################################
#################      SIGNIN LOGIN LOGOUT     ######################
#################          SECTION             ######################
@admin_bp.route('/signin_admin', methods=['GET', 'POST'])
def signin_admin():
    
    #++++++++++++++++++++++ DEMO MODE +++++++++++++++++++++++++++++++++++#
    if current_app.config["DEMO_MODE"]:
        flash("Registrazione disabilitata in demo.", "warning")
        return redirect(url_for("auth.login"))
    #++++++++++++++++++++++ DEMO MODE +++++++++++++++++++++++++++++++++++#
    
    
    
    form = AdminSignupForm()

    if form.validate_on_submit():
        #being sure there's not another operator with the same name
        if auth_service.is_username_taken(form.username.data):
            flash(f'Non posso creare questo utente perchè esiste già ')
            return redirect(url_for('admin.signin_admin'))
        
        else:
            hashed_password = bcrypt.generate_password_hash(form.password.data).decode('utf-8')

            operator = Operator(
                operator_username=form.username.data,
                operator_password=hashed_password,
                operator_first_name=form.first_name.data,
                operator_last_name=form.last_name.data,
                operator_is_admin=True
            )

            db.session.add(operator)
            db.session.commit()

            flash('Ciao Admin, registrazione riuscita, adesso devi fare il Login')
            return redirect(url_for('admin.login_admin'))

    return render_template('signin_admin.html', form=form)

@admin_bp.route('/login_admin', methods=['GET','POST'])
def login_admin():
    form=AdminLoginForm()
    if form.validate_on_submit():
        username=form.username.data.strip()
        password=form.password.data

        
        
        operator=auth_service.login_operator_func(username,password)
        if operator :
            login_user(operator)
            activity_log.log_activity(operator.operator_id, 'LOGIN_ADMIN', f'Login admin: {operator.operator_username}')
            db.session.commit()
            flash('login Riuscito')
            return redirect(url_for('admin.main_admin'))
        else:
            flash('Credenziali non valide', category='error')
            return redirect(url_for('admin.login_admin'))
        
    return render_template ('login_operator.html', form=form)

@admin_bp.route('/logout_admin',methods=['GET','POST'])
def logout_admin():
    activity_log.log_activity(current_user.operator_id, 'LOGOUT_ADMIN', f'Logout admin: {current_user.operator_username}')
    db.session.commit()
    logout_user()
    flash('Logout effettuato')
    return redirect(url_for('main.home'))

@admin_bp.route('/main_admin',methods=['GET','POST'])
@admin_required
def main_admin():
    return render_template ('main_admin.html')


#####################################################################
#################      DASHBOARD / ANALYTICS         #################
#################          SECTION             ######################
@admin_bp.route('/main_admin/dashboard', methods=['GET'])
@admin_required
def dashboard():
    current_year = datetime.now(timezone.utc).year
    available_years = dashboard_service.get_available_years()
    selected_year = request.args.get('year', current_year, type=int)

    trend = dashboard_service.get_subscriptions_trend()
    payment_stats = dashboard_service.get_payment_distribution(selected_year)
    historical_members = dashboard_service.get_historical_members()
    non_renewed = dashboard_service.get_non_renewed(selected_year)

    return render_template(
        'dashboard.html',
        trend=trend,
        payment_stats=payment_stats,
        historical_members=historical_members,
        non_renewed=non_renewed,
        available_years=available_years,
        selected_year=selected_year,
    )







#####################################################################
#################      CREATE/DELETE NEW CAMPAIGN     ###############
#################          SECTION             ######################
@admin_bp.route('/main_admin/create_new_campaign',methods=['GET','POST'])
@admin_required
def create_new_campaign():

    form=NewCampaignEmptyButton()

    if form.validate_on_submit():
        current_year=datetime.now().year
        campaign=SubscriptionCampaign.query.filter_by(campaign_year=current_year).first()

        if not campaign:
            new_campaign=admin_service.new_campaign(current_year)

            if new_campaign:
                activity_log.log_activity(
                    current_user.operator_id, 'CREATE_CAMPAIGN',
                    f'Creata campagna anno {current_year}',
                    target_type='Campaign'
                )
                db.session.commit()
                flash('Nuova campagna creata e aggiunti 300 abbonamenti')
                return redirect (url_for('admin.main_admin'))
            else:
                flash('Operazione Fallita', 'danger')
                return redirect( url_for('admin.main_admin'))
                
        else:
            flash('Esiste già una campagna per quest anno')
            return redirect( url_for('admin.main_admin'))

    return render_template('create_new_campaign.html',form=form)
 
@admin_bp.route('/main_admin/delete_campaign',methods=['GET','POST'])
@admin_required
def delete_campaign():
    #++++++++++++++++++++++ DEMO MODE +++++++++++++++++++++++++++++++++++#
    if current_app.config["DEMO_MODE"]:
        flash("Eliminazione campagna disabilitata in demo.", "warning")
        return redirect(url_for("admin.main_admin"))
    #++++++++++++++++++++++ DEMO MODE +++++++++++++++++++++++++++++++++++#
    

    form=SelectYearFormat()

    available_years=list(range(2020,2040))
    choise=[]
    for y in available_years:
        couple= (y,y)
        choise.append(couple)

    form.year.choices = choise

    if form.validate_on_submit():
        
        year=form.year.data
        selected_campaign=SubscriptionCampaign.query.filter_by(campaign_year=year).first()

        if selected_campaign:
            subscription=Subscription.query.filter_by(campaign_id=selected_campaign.campaign_id).all()
            physical_ticket=PhysicalTicket.query.filter_by(campaign_id=selected_campaign.campaign_id).all()

            for sub in subscription:
                db.session.delete(sub)
            for ticket in physical_ticket:
                db.session.delete(ticket)
            db.session.delete(selected_campaign)
            activity_log.log_activity(
                current_user.operator_id, 'DELETE_CAMPAIGN',
                f'Eliminata campagna anno {year}',
                target_type='Campaign'
            )
            db.session.commit()
            flash('Campagna e dati relativi eliminati')
            return redirect(url_for('admin.main_admin'))
        
        flash('Attenzione, anno selezionato inesistente o sbagliato')
        return redirect(url_for('admin.main_admin'))


    
    return render_template('delete_campaign.html',form=form)
    



#####################################################################
#################      TOTAL DELETE OF SUBSCRIBER     ###############
#################          SECTION             ######################
@admin_bp.route('/main_admin/search_who_delete',methods=['GET','POST'])
@admin_required
def search_who_delete():
    form=SearchSubscriberForm()
    delete_form=DeleteForm()
    if form.validate_on_submit():
        subscriber_first_name = form.subscriber_first_name.data.strip().capitalize()
        subscriber_last_name=form.subscriber_last_name.data.strip().capitalize()

        subscribers = db.session.query(Subscriber).filter(
            subscriber_service.build_name_filter(subscriber_first_name, subscriber_last_name)
        ).all()

        if not subscribers:
            flash('Nessun utente trovato')
            return redirect(url_for('admin.search_who_delete'))
        
        return render_template('choose_delete_subscriber.html',subscribers=subscribers,delete_form=delete_form)

    return render_template('search_who_delete.html',form=form)

@admin_bp.route('/main_admin/choose_delete_subscriber',methods=['GET','POST'])
@admin_required
def choose_delete_subscriber():
    return render_template('choose_delete_subscriber.html')

@admin_bp.route('/main_admin/confirm_delete_subscriber',methods=['POST'])
@admin_required
def confirm_delete_subscriber():
    subscriber_id=request.form.get('subscriber_id', type=int)#I'm getting this data, was passed trough from in hidden method in choose_delete_subscriber.html
    if not subscriber_id:
        flash('Id utente non valido')
        return redirect(url_for('admin.search_who_delete'))
    
    if admin_service.total_delete_subscriber(subscriber_id):
        activity_log.log_activity(
            current_user.operator_id, 'DELETE_SUBSCRIBER',
            f'Eliminato abbonato id={subscriber_id}',
            target_id=subscriber_id, target_type='Subscriber'
        )
        db.session.commit()
        flash('Utente e tutte le sue iscrizioni cancellate')
        return redirect(url_for('admin.main_admin'))
    else:
        flash('Attenzione: Errore interno')
        return redirect(url_for('admin.main_admin'))



   



#####################################################################
################    ASSIGN/VIEW TICKET TO OPERATOR    ###############
#################          SECTION             ######################
@admin_bp.route('/main_admin/choose_operator_for_assign',methods=['GET'])
@admin_required
def choose_operator_for_assign():
    operator=Operator.query.all()

    return render_template('choose_operator_for_assign.html',operator=operator)

@admin_bp.route('/main_admin/assigned_physical_tickets/<int:operator_id>',methods=['GET','POST'])
@admin_required
def assigned_physical_tickets(operator_id):
    form=AssignPhysicalTickets()

    if form.validate_on_submit():
        if not form.is_any_field_filled():
            flash('Compila almeno un campo')
            return redirect(url_for('admin.assigned_physical_tickets'))
        
        from1=form.from1.data
        to1=form.to1.data
        if from1 and to1:
            first_interval= (from1, to1)
            for n in range(first_interval[0],first_interval[1]+1):
                assign_ticket(n, operator_id) #some refactoring, watch into utils.py        
        elif from1 or to1:
            flash('Attenzione manca un intervallo di date')
            return redirect(url_for('admin.assigned_physical_tickets',operator_id=operator_id))

        from2=form.from2.data
        to2=form.to2.data
        if from2 and to2:
            second_interval= (from2, to2)
            for n in range(second_interval[0],second_interval[1]+1):
                assign_ticket(n, operator_id)
        elif from2 or to2:
            flash('Attenzione manca un intervallo di date')
            return redirect(url_for('admin.assigned_physical_tickets',operator_id=operator_id))

        single_ticket1=form.single_ticket1.data
        single_ticket2=form.single_ticket2.data
        single_ticket3=form.single_ticket3.data
        single_ticket4=form.single_ticket4.data
        single_ticket5=form.single_ticket5.data
        single_ticket6=form.single_ticket6.data
        single_ticket7=form.single_ticket7.data
        single_ticket8=form.single_ticket8.data
        
        for ticket_number in [single_ticket1,single_ticket2,single_ticket3,single_ticket4,single_ticket5,single_ticket6,single_ticket7,single_ticket8]:
            if ticket_number:
                assign_ticket(ticket_number, operator_id)


        activity_log.log_activity(
            current_user.operator_id, 'ASSIGN_TICKETS',
            f'Ticket assegnati a operatore id={operator_id}',
            target_id=operator_id, target_type='Operator'
        )
        db.session.commit()

        flash('Abbonamenti assegnati ad operatore')
        return redirect(url_for('admin.main_admin'))


    

    return render_template('assigned_physical_tickets.html',form=form,operator_id=operator_id)

@admin_bp.route('/main_admin/view_assigned_tickets', methods=['GET'])
@admin_required
def view_assigned_tickets():
    current_year = datetime.now(timezone.utc).year

    tickets = PhysicalTicket.query.join(SubscriptionCampaign).outerjoin(
        Operator, PhysicalTicket.assigned_to_operator_id == Operator.operator_id
    ).filter(
        SubscriptionCampaign.campaign_year == current_year
    ).with_entities(
        PhysicalTicket.physical_ticket_number,
        PhysicalTicket.assigned_to_operator_id,
        PhysicalTicket.physical_ticket_is_available,
        Operator.operator_username
    ).order_by(PhysicalTicket.physical_ticket_number).all()

    return render_template("view_assigned_tickets.html", tickets=tickets, year=current_year)





#####################################################################
#################  CREATE/VIEW/DOWNLOAD TELEPHON BOOK ###############
#################          SECTION             ######################
@admin_bp.route('/main_admin/create_telephon_book', methods=['GET'])
@admin_required
def create_telephon_book():
    current_year = datetime.now(timezone.utc).year

    formatted_subscribers , subscriber_without_phone = phone_book_service.get_sub_for_telephone_book(current_year)

    return render_template('create_telephon_book.html',formatted_subscribers=formatted_subscribers,no_phone=subscriber_without_phone, headers =["Numero , Nome Cognome"])


@admin_bp.route('/main_admin/download_excel', methods=['GET'])
@admin_required
def download_excel():
    current_year = datetime.now(timezone.utc).year

    subscribers = phone_book_service.get_phonebook_subscribers(current_year)
    formatted = phone_book_service.format_phonebook_rows(subscribers)
    file_stream = phone_book_service.generate_phonebook_excel(formatted)

    return send_file(
        file_stream,
        download_name=f"rubrica_{current_year}.xlsx",
        as_attachment=True,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )


@admin_bp.route('/main_admin/download_whatsapp_csv', methods=['GET'])
@admin_required
def download_whatsapp_csv():
    current_year = datetime.now(timezone.utc).year
    file_stream = phone_book_service.generate_whatsapp_contacts_csv(current_year)

    return send_file(
        file_stream,
        download_name=f"contatti_whatsapp_{current_year}.csv",
        as_attachment=True,
        mimetype='text/csv'
    )


@admin_bp.route('/main_admin/download_whatsapp_vcf', methods=['GET'])
@admin_required
def download_whatsapp_vcf():
    current_year = datetime.now(timezone.utc).year
    file_stream = phone_book_service.generate_whatsapp_contacts_vcf(current_year)

    return send_file(
        file_stream,
        download_name=f"contatti_whatsapp_{current_year}.vcf",
        as_attachment=True,
        mimetype='text/vcard'
    )



#####################################################################
#################      EXTRA CONTACTS            ####################
#################          SECTION             ######################
@admin_bp.route('/main_admin/extra_contacts', methods=['GET', 'POST'])
@admin_required
def extra_contacts():
    form = ExtraContactForm()
    if form.validate_on_submit():
        contact = ExtraContact(
            first_name=form.first_name.data.strip().capitalize(),
            last_name=form.last_name.data.strip().capitalize(),
            phone_number=form.phone_number.data.strip().replace(' ', '')
        )
        db.session.add(contact)
        db.session.commit()
        flash('Contatto aggiunto.')
        return redirect(url_for('admin.extra_contacts'))
    contacts = ExtraContact.query.order_by(ExtraContact.last_name).all()
    return render_template('extra_contacts.html', form=form, contacts=contacts)

@admin_bp.route('/main_admin/extra_contacts/delete/<int:contact_id>', methods=['POST'])
@admin_required
def delete_extra_contact(contact_id):
    contact = ExtraContact.query.get_or_404(contact_id)
    db.session.delete(contact)
    db.session.commit()
    flash('Contatto eliminato.')
    return redirect(url_for('admin.extra_contacts'))


#####################################################################
#################           SMS                 ####################
#################          SECTION             ######################
@admin_bp.route('/main_admin/sms', methods=['GET'])
@admin_required
def sms_page():
    current_year = datetime.now(timezone.utc).year
    recipients = sms_service.get_sms_recipients(current_year)
    return render_template('sms.html', recipients_count=len(recipients))


@admin_bp.route('/main_admin/sms/send', methods=['POST'])
@admin_required
def sms_send():
    data = request.get_json(silent=True) or {}
    message = (data.get('message') or '').strip()
    if not message:
        return jsonify({"success": False, "error": "Messaggio vuoto."}), 400

    current_year = datetime.now(timezone.utc).year
    recipients = sms_service.get_sms_recipients(current_year)
    if not recipients:
        return jsonify({"success": False, "error": "Nessun destinatario trovato."}), 400

    result = sms_service.send_sms(recipients, message)

    activity_log.log_activity(
        operator_id=current_user.operator_id,
        action="SMS_SEND",
        description=f"Inviato SMS a {result['recipients_count']} destinatari. Testo: {message[:80]}",
        target_type="sms"
    )
    db.session.commit()

    if result["success"]:
        return jsonify({"success": True, "recipients_count": result["recipients_count"]})
    return jsonify({"success": False, "error": result.get("error", "Errore sconosciuto.")}), 500


@admin_bp.route('/main_admin/sms/send-test', methods=['POST'])
@admin_required
def sms_send_test():
    data = request.get_json(silent=True) or {}
    message = (data.get('message') or '').strip()
    if not message:
        return jsonify({"success": False, "error": "Messaggio vuoto."}), 400

    raw_numbers = current_app.config.get("DIRETTIVO_PHONE_NUMBERS", "")
    recipients = [n.strip() for n in raw_numbers.split(',') if n.strip()]
    if not recipients:
        return jsonify({"success": False, "error": "Nessun numero del direttivo configurato in DIRETTIVO_PHONE_NUMBERS."}), 400

    result = sms_service.send_sms(recipients, message)

    activity_log.log_activity(
        operator_id=current_user.operator_id,
        action="SMS_TEST",
        description=f"Inviato SMS di test a {result['recipients_count']} numeri direttivo. Testo: {message[:80]}",
        target_type="sms"
    )
    db.session.commit()

    if result["success"]:
        return jsonify({"success": True, "recipients_count": result["recipients_count"]})
    return jsonify({"success": False, "error": result.get("error", "Errore sconosciuto.")}), 500


#####################################################################
#################      ACTIVITY LOG VIEWER       ####################
#################          SECTION             ######################
@admin_bp.route('/main_admin/activity_log', methods=['GET'])
@admin_required
def activity_log_view():
    page = request.args.get('page', 1, type=int)
    operator_filter = request.args.get('operator_id', None, type=int)

    query = ActivityLog.query.join(Operator).order_by(ActivityLog.created_at.desc())

    if operator_filter:
        query = query.filter(ActivityLog.operator_id == operator_filter)

    logs = query.paginate(page=page, per_page=50, error_out=False)
    operators = Operator.query.order_by(Operator.operator_last_name).all()

    return render_template('activity_log.html', logs=logs, operators=operators, selected_operator=operator_filter)



#####################################################################
#################      PRIVACY / GDPR            ####################
#################          SECTION             ######################
@admin_bp.route('/main_admin/privacy/search', methods=['GET', 'POST'])
@admin_required
def privacy_search():
    form = SearchSubscriberForm()
    if form.validate_on_submit():
        first_name = form.subscriber_first_name.data.strip().capitalize()
        last_name = form.subscriber_last_name.data.strip().capitalize()

        subscribers = db.session.query(Subscriber).filter(
            subscriber_service.build_name_filter(first_name, last_name)
        ).order_by(Subscriber.subscriber_last_name).all()

        if not subscribers:
            flash('Nessun abbonato trovato')
            return redirect(url_for('admin.privacy_search'))

        return render_template('privacy_search_results.html', subscribers=subscribers)

    return render_template('privacy_search.html', form=form)


@admin_bp.route('/main_admin/privacy/subscriber/<int:subscriber_id>', methods=['GET'])
@admin_required
def privacy_subscriber(subscriber_id):
    data = privacy_service.collect_subscriber_data(subscriber_id)
    if data is None:
        flash('Abbonato inesistente')
        return redirect(url_for('admin.privacy_search'))

    # Accountability (art. 5(2) GDPR): tracciamo l'accesso ai dati personali.
    activity_log.log_activity(
        current_user.operator_id, 'PII_VIEW',
        f'Consultati i dati personali abbonato id={subscriber_id}',
        target_id=subscriber_id, target_type='Subscriber'
    )
    db.session.commit()

    delete_form = DeleteForm()
    return render_template('privacy_subscriber.html', data=data, delete_form=delete_form)


@admin_bp.route('/main_admin/privacy/subscriber/<int:subscriber_id>/export.json', methods=['GET'])
@admin_required
def privacy_export(subscriber_id):
    file_stream = privacy_service.export_subscriber_json(subscriber_id)
    if file_stream is None:
        flash('Abbonato inesistente')
        return redirect(url_for('admin.privacy_search'))

    activity_log.log_activity(
        current_user.operator_id, 'PII_EXPORT',
        f'Esportati i dati personali (JSON) abbonato id={subscriber_id}',
        target_id=subscriber_id, target_type='Subscriber'
    )
    db.session.commit()

    return send_file(
        file_stream,
        download_name=f'dati_abbonato_{subscriber_id}.json',
        as_attachment=True,
        mimetype='application/json'
    )


@admin_bp.route('/main_admin/privacy/subscriber/<int:subscriber_id>/anonymize', methods=['POST'])
@admin_required
def privacy_anonymize(subscriber_id):
    #++++++++++++++++++++++ DEMO MODE +++++++++++++++++++++++++++++++++++#
    if current_app.config["DEMO_MODE"]:
        flash("Anonimizzazione disabilitata in demo.", "warning")
        return redirect(url_for('admin.privacy_subscriber', subscriber_id=subscriber_id))
    #++++++++++++++++++++++ DEMO MODE +++++++++++++++++++++++++++++++++++#

    if privacy_service.anonymize_subscriber(subscriber_id):
        activity_log.log_activity(
            current_user.operator_id, 'PII_ERASURE',
            f'Anonimizzato (diritto all\'oblio) abbonato id={subscriber_id}',
            target_id=subscriber_id, target_type='Subscriber'
        )
        db.session.commit()
        flash('Abbonato anonimizzato. I dati personali sono stati rimossi in modo irreversibile.')
    else:
        flash('Operazione non eseguita: abbonato inesistente o già anonimizzato.', 'warning')

    return redirect(url_for('admin.privacy_subscriber', subscriber_id=subscriber_id))


#####################################################################
#################      TESSERA DIGITALE (Track D)    ################
#################          SECTION             ######################
@admin_bp.route('/main_admin/card_search', methods=['GET', 'POST'])
@admin_required
def card_search():
    """Ricerca socio (non vincolata all'anno) per aprirne la tessera digitale."""
    form = SearchSubscriberForm()
    if form.validate_on_submit():
        first_name = form.subscriber_first_name.data.strip().capitalize()
        last_name = form.subscriber_last_name.data.strip().capitalize()

        subscribers = db.session.query(Subscriber).filter(
            subscriber_service.build_name_filter(first_name, last_name),
            Subscriber.is_anonymized == False
        ).order_by(Subscriber.subscriber_last_name).all()

        if not subscribers:
            flash('Nessun abbonato trovato')
            return redirect(url_for('admin.card_search'))

        return render_template('card_search_results.html', subscribers=subscribers)

    return render_template('card_search.html', form=form)


#####################################################################
#################    RETURN TICKETS FROM OPERATOR    #################
#################          SECTION             ######################
@admin_bp.route('/main_admin/choose_operator_for_return', methods=['GET'])
@admin_required
def choose_operator_for_return():
    operator = Operator.query.all()
    return render_template('choose_operator_for_return.html', operator=operator)

@admin_bp.route('/main_admin/return_physical_tickets/<int:operator_id>', methods=['GET', 'POST'])
@admin_required
def return_physical_tickets(operator_id):
    form = ReturnPhysicalTicketsForm()
    operator = Operator.query.get_or_404(operator_id)

    current_year = datetime.now(timezone.utc).year
    campaign = SubscriptionCampaign.query.filter_by(campaign_year=current_year).first()

    if not campaign:
        flash('Attenzione: nessuna campagna attiva per l\'anno corrente')
        return redirect(url_for('admin.main_admin'))

    unsold_tickets = PhysicalTicket.query.filter_by(
        assigned_to_operator_id=operator_id,
        physical_ticket_is_available=True,
        campaign_id=campaign.campaign_id
    ).order_by(PhysicalTicket.physical_ticket_number).all()

    if request.method == 'POST':
        selected_ticket_numbers = request.form.getlist('ticket_numbers')

        if not selected_ticket_numbers:
            flash('Seleziona almeno un biglietto da restituire')
            return redirect(url_for('admin.return_physical_tickets', operator_id=operator_id))

        returned_count = 0
        for ticket_number in selected_ticket_numbers:
            if return_ticket(int(ticket_number), operator_id):
                returned_count += 1

        if returned_count > 0:
            activity_log.log_activity(
                current_user.operator_id, 'RETURN_TICKETS',
                f'{returned_count} ticket restituiti da operatore {operator.operator_username} (id={operator_id})',
                target_id=operator_id, target_type='Operator'
            )
            db.session.commit()
            flash(f'{returned_count} biglietti restituiti con successo')

        return redirect(url_for('admin.main_admin'))

    return render_template('return_physical_tickets.html', form=form, operator=operator, unsold_tickets=unsold_tickets)