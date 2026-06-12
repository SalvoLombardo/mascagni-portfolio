from flask import Blueprint,request,redirect,url_for,render_template,flash,session,Response,current_app
from flask_login import login_user, login_required,logout_user,current_user
from flask_wtf.csrf import generate_csrf
from app.extension import db,bcrypt
from datetime import datetime, timezone

#MODELS
from app.models import Operator,Subscriber,SubscriptionCampaign,Subscription,PhysicalTicket

#FLASK FORM
from app.forms import OperatorSignupForm, OperatorLoginForm, AddSubscriberForm ,ConfirmExistingOrNotForm ,UpdatePaymentStatusForm ,UpdatingPaymentMethodForm ,SearchSubscriberForm,SubscriberInfoForm

#REFACTORY SECTION - SERVICE IMPORT
from app.service import subscriber_service as subscriber_service
from app.service import subscription_service as subscription_service
from app.exporter import subscriber_exporter as exp_service
from app.service import authentication_service as auth_service
from app.service import activity_log_service as activity_log


auth_bp= Blueprint('auth', __name__)

#####################################################################
#################     SIGN IN LOGING LOGOUT    ######################
#################          SECTION             ######################
@auth_bp.route('/signin_operator', methods=['GET', 'POST'])
def signin_operator():

    #++++++++++++++++++++++ DEMO MODE +++++++++++++++++++++++++++++++++++#
    if current_app.config["DEMO_MODE"]:
        flash("Registrazione disabilitata in demo.", "warning")
        return redirect(url_for("auth.login"))
    #++++++++++++++++++++++ DEMO MODE +++++++++++++++++++++++++++++++++++#
    
    form = OperatorSignupForm()

    if form.validate_on_submit():
        if auth_service.is_username_taken(form.username.data):
            flash(f'Non posso creare questo utente perchè esiste già ')
            return redirect(url_for('auth.signin_operator'))
        
        else:
            hashed_password = bcrypt.generate_password_hash(form.password.data).decode('utf-8')

            operator = Operator(
                operator_username=form.username.data,
                operator_password=hashed_password,
                operator_first_name=form.first_name.data,
                operator_last_name=form.last_name.data
            )

            db.session.add(operator)
            db.session.commit()

            flash('Registrazione riuscita, adesso devi fare il Login')
            return redirect(url_for('auth.login_operator'))

    return render_template('signin_operator.html', form=form)

@auth_bp.route('/login_operator', methods=['GET','POST'])
def login_operator():
    form=OperatorLoginForm()
    if form.validate_on_submit():
        username=form.username.data.strip()
        password=form.password.data

        operator=auth_service.login_operator_func(username,password)
        if operator :
            login_user(operator)
            activity_log.log_activity(operator.operator_id, 'LOGIN', f'Login operatore: {operator.operator_username}')
            db.session.commit()
            flash('login Riuscito')
            return redirect(url_for('auth.main_operator'))
        else:
            flash('Credenziali non valide', category='error')
            return redirect(url_for('auth.login_operator'))
        
    return render_template ('login_operator.html', form=form)

@auth_bp.route('/logout_operator',methods=['GET','POST'])
@login_required
def logout_operator():
    activity_log.log_activity(current_user.operator_id, 'LOGOUT', f'Logout operatore: {current_user.operator_username}')
    db.session.commit()
    logout_user()
    flash('Logout effettuato')
    return redirect(url_for('main.home'))

@auth_bp.route('/main_operator', methods=['GET', 'POST'])
@login_required
def main_operator():
    return render_template('main_operator.html', operator=current_user)





#####################################################################
#################ADD SUBSCRIBER OR SUBSCRIPTION######################
#################          SECTION             ######################
@auth_bp.route('/main_operator/add_subscriber', methods=['GET', 'POST'])
@login_required
def add_subscriber():
    form = AddSubscriberForm()

    available_tickets_for_operator= subscriber_service.get_available_tickets_for_operator(current_user.operator_id)
    form.ticket_id.choices = [
        (t.physical_ticket_id, f"Biglietto n° {t.physical_ticket_number}")
        for t in available_tickets_for_operator
    ]
    
    if form.validate_on_submit():
        first_name = form.first_name.data.strip().capitalize()
        last_name = form.last_name.data.strip().capitalize()

        duplicates=subscriber_service.find_duplicates(first_name,last_name)
        #Searching with query on subscriber if there is another subscriber with the same first name and last name
        #if existing has some values means that there are some duplicates or some homonym
        #Decided to save the data on a session to pass it though the process
        
        campaign = SubscriptionCampaign.query.filter_by(campaign_year=datetime.now(timezone.utc).year).first()
        if not campaign:
            flash("Nessuna campagna attiva per l'anno corrente. Contatta l'admin.", "error")
            return redirect(url_for('auth.main_operator'))

        data=subscriber_service.build_pending_subscribers_data(form,operator_id=current_user.operator_id,campaign_id=campaign.campaign_id)
        session['pending_subscriber'] = data
                

        if duplicates:
            return render_template('confirm_existing_subscriber.html', existing=duplicates, form=ConfirmExistingOrNotForm())#Passing this for direct here(used just for CSRF protection)

        else:
            return redirect(url_for('auth.confirm_new_subscriber'))
        
    if request.method == "POST": #Section to show errors
        flash("Ci sono degli errori, ricontrolla.", "warning")
        
    return render_template('add_subscriber.html', form=form)

@auth_bp.route('/main_operator/add_subscriber/confirm_new', methods=['GET', 'POST'])
@login_required
def confirm_new_subscriber():
    data = session.get('pending_subscriber', None)
    if not data:
        flash('Errore: nessun dato trovato, riprova.', 'error')
        return redirect(url_for('auth.add_subscriber'))

    if request.method == 'POST':
        return redirect(url_for('auth.add_subscriber_confirm'))

    ticket = PhysicalTicket.query.get(data.get('ticket_id'))
    ticket_number = ticket.physical_ticket_number if ticket else '—'

    return render_template('confirm_new_subscriber.html',
                           data=data,
                           ticket_number=ticket_number,
                           form=ConfirmExistingOrNotForm())

@auth_bp.route('/main_operator/add_subscriber/confirm', methods=['GET', 'POST'])
@login_required
def add_subscriber_confirm():
    
    data=session.pop('pending_subscriber',None)
    is_new_subscriber=True

    if data:

        succes=subscriber_service.save_new_subscriber_and_subscription(data,is_new_subscriber)
        if succes:
            activity_log.log_activity(
                current_user.operator_id, 'ADD_SUBSCRIBER',
                f"Nuovo abbonato: {data.get('first_name','')} {data.get('last_name','')}",
                target_type='Subscriber'
            )
            db.session.commit()
            flash('Nuovo abbonato aggiunto con successo')
        else:
            
            flash('Attenzione questo abbonato risulta avere una inscrizione alla stagione corrente ')
            return redirect (url_for('auth.main_operator'))
    
    else:
        flash('Errore: Qualcosa è andato storto, nessun dato presente, riprova')

    return redirect(url_for('auth.success_page'))

@auth_bp.route('/main_operator/add_subscriber/confirm_existing_subscriber/<int:subscriber_id>', methods=['POST'])
@login_required 
def confirm_existing_subscriber(subscriber_id):
    data = session.pop('pending_subscriber', None)
    is_new_subscriber=False

    if not data:
        flash("Dati di iscrizione non trovati. Riprova.", "error")
        return redirect(url_for('auth.add_subscriber'))
    
    data['existing_subscriber_id']=subscriber_id
    success = subscriber_service.save_new_subscriber_and_subscription(data, is_new_subscriber)
    if success:
        activity_log.log_activity(
            current_user.operator_id, 'ADD_EXISTING_SUBSCRIBER',
            f"Vecchio abbonato (id={subscriber_id}) aggiunto alla nuova stagione",
            target_id=subscriber_id, target_type='Subscriber'
        )
        db.session.commit()
        flash('Vecchio abbonato inserito nella nuova stagione concertistica', 'success')
        return redirect(url_for('auth.success_page'))
    else:
        flash("Abbonato già iscritto per l'anno corrente", "warning")
        return redirect(url_for('auth.main_operator'))

@auth_bp.route('/main_operator/add_subscriber/confirm/success_page')
@login_required
def success_page():
    return render_template('success_page.html')
   




#####################################################################
########################    PAYMENT SITUATION      ##################
#################              SECTION             ##################
@auth_bp.route('/main_operator/who_needs_to_pay', methods=['GET', 'POST'])
@login_required
def who_needs_to_pay():
    current_year = datetime.now(timezone.utc).year
    subscriptions = Subscription.query\
    .join(PhysicalTicket)\
    .join(Subscriber)\
    .join(SubscriptionCampaign, Subscription.campaign_id == SubscriptionCampaign.campaign_id)\
    .filter(
        Subscription.subscription_is_paid == False,
        PhysicalTicket.physical_ticket_is_available == False,
        SubscriptionCampaign.campaign_year == current_year
    ).all()

    
    return render_template('who_needs_to_pay.html', subscriptions=subscriptions)

@auth_bp.route('/main_operator/updating_paying_situation', methods=['GET', 'POST'])
@login_required
def updating_paying_situation():
    form = UpdatingPaymentMethodForm()
    if form.validate_on_submit():
        subscription_id = request.form.get('subscription_id')
        subscription = Subscription.query.get_or_404(subscription_id)
        if subscription.operator_id != current_user.operator_id and not current_user.operator_is_admin:
            flash("Non puoi aggiornare abbonamenti di altri operatori", "error")
            return redirect(url_for('auth.updating_paying_situation'))
        subscription.subscription_is_paid = True
        subscription.subscription_payment_method = form.payment_method.data
        activity_log.log_activity(
            current_user.operator_id, 'UPDATE_PAYMENT',
            f"Pagamento aggiornato per subscription id={subscription_id}, metodo: {form.payment_method.data}",
            target_id=int(subscription_id), target_type='Subscription'
        )
        db.session.commit()
        return redirect(url_for('auth.main_operator'))

    operator_id = None if current_user.operator_is_admin else current_user.operator_id
    subscriptions = subscriber_service.get_subscriber_not_paid_by_operator(operator_id)

    return render_template('updating_paying_situation.html', subscriptions=subscriptions, form=form)





#####################################################################
########################VIEW SUBSCRIBER BY YEAR######################
#################              SECTION             ##################
@auth_bp.route('/main_operator/select_year', methods=['GET','POST'])
@login_required
def select_year():
    if request.method=='GET':
        return render_template('select_year.html')
    
    if request.method=='POST':
        selected_year = request.form.get('year', type=int)
        return redirect(url_for('auth.view_all_subscribers_by_year', selected_year=selected_year))
    
@auth_bp.route('/main_operator/view_all_subscribers_by_year/<int:selected_year>', methods=['GET','POST'])
@login_required
def view_all_subscribers_by_year(selected_year):

    subscribers = subscription_service.get_subscribers_by_year(selected_year)

    if request.method=='POST':
        output= exp_service.export_subscribers_xlsx(subscribers, selected_year)
        return Response(
            output,
            mimetype=(
                "application/vnd."
                "openxmlformats-officedocument.spreadsheetml.sheet"
            ),
            headers={
                "Content-Disposition":
                f"attachment; filename=subscribers_{selected_year}.xlsx"
            },
        )

    headers = ["Nome", "Cognome", "Operatore", "N. abbonamento"]#for the table
    return render_template('view_all_subscribers_by_year.html', subscribers=subscribers, year=selected_year, headers=headers)











#####################################################################
########################     EDIT SUBSCRIBER   ######################
#################              SECTION             ##################
@auth_bp.route('/main_operator/search_subscriber_by_operator', methods=['GET','POST'])
@login_required
def search_subscriber_by_operator():
    form=SearchSubscriberForm()

    if form.validate_on_submit():
        subscriber_first_name = form.subscriber_first_name.data.strip().capitalize()
        subscriber_last_name=form.subscriber_last_name.data.strip().capitalize()
        
        if not current_user.operator_is_admin:
            operator_id=current_user.operator_id
        else:
            operator_id=None #passing None to say this is an admin, see in find_subscriber_by_operator function
        
        result = subscriber_service.find_subscriber_by_operator(subscriber_first_name,subscriber_last_name,operator_id)

        return render_template('search_results.html',result=result,form=form)

    return render_template('search_subscriber_by_operator.html', form=form)

@auth_bp.route('/main_operator/edit_subscriber/<int:subscriber_id>', methods=['GET', 'POST'])
@login_required
def edit_subscriber(subscriber_id):
    subscriber_and_current_ticket = subscriber_service.get_subscriber_and_current_physical_ticket(subscriber_id)

    if not subscriber_and_current_ticket:
        flash('Errore: abbonato non trovato o sprovvisto di ticket per quest anno')
        return redirect(url_for('auth.main_operator'))

    (
        subscriber_first_name,
        subscriber_last_name,
        subscriber_phone_number,
        subscriber_first_note,
        current_ticket_number,
        current_ticket_id,
        current_is_paid,
        current_payment_method,
    ) = subscriber_and_current_ticket
    
    form = SubscriberInfoForm()
    
    if current_user.operator_is_admin:
        sub = Subscription.query.filter_by(physical_ticket_id=current_ticket_id).first()
        ticket_operator_id = sub.operator_id if sub else current_user.operator_id
    else:
        ticket_operator_id = current_user.operator_id
    available_tickets_for_operator = subscriber_service.get_available_tickets_for_operator(ticket_operator_id)
    
    choices = [
        (current_ticket_id, f"Biglietto n° {current_ticket_number} (attuale)")
    ] + [
        (t.physical_ticket_id, f"Biglietto n° {t.physical_ticket_number}")
        for t in available_tickets_for_operator
        if t.physical_ticket_id != current_ticket_id          
    ]


    form.new_physical_ticket_number.choices = choices

    if request.method == 'GET':
        #Populating the flaskform
        form.subscriber_first_name.data = subscriber_first_name
        form.subscriber_last_name.data = subscriber_last_name
        form.subscriber_phone_number.data = subscriber_phone_number
        form.subscriber_note.data = subscriber_first_note
        form.ticket_id.data = f"Biglietto numero: {current_ticket_number}"
        form.is_paid.data = current_is_paid
        form.payment_method.data = current_payment_method

    if form.validate_on_submit():
        #POST SECTION

        new_ticket_id = form.new_physical_ticket_number.data #First i'm getting the new ticket id to compare with the old one 
                                                             #in this way i can skip some code if the new id is the same with the old id
        #UPDATING subscriber
        subscriber=Subscriber.query.get_or_404(subscriber_id)
        subscriber.subscriber_first_name=form.subscriber_first_name.data.strip().capitalize()
        subscriber.subscriber_last_name=form.subscriber_last_name.data.strip().capitalize()
        subscriber.subscriber_phone_number=form.subscriber_phone_number.data
        subscriber.subscriber_note=form.subscriber_note.data

        #UPDATING the subscription (payment status + optional ticket swap)
        subscription = Subscription.query.filter_by(
            subscriber_id=subscriber_id,
            physical_ticket_id=current_ticket_id
        ).first_or_404()

        subscription.subscription_is_paid = form.is_paid.data
        subscription.subscription_payment_method = form.payment_method.data

        if new_ticket_id != current_ticket_id:
            #UPDATING old ticket
            old_ticket=PhysicalTicket.query.get_or_404(current_ticket_id)
            old_ticket.physical_ticket_is_available=True

            #UPDATING new ticket
            new_physical_ticket=PhysicalTicket.query.get_or_404(new_ticket_id)
            new_physical_ticket.physical_ticket_is_available=False

            subscription.physical_ticket_id=new_ticket_id

        activity_log.log_activity(
            current_user.operator_id, 'EDIT_SUBSCRIBER',
            f"Modificato abbonato: {form.subscriber_first_name.data} {form.subscriber_last_name.data}",
            target_id=subscriber_id, target_type='Subscriber'
        )
        db.session.commit()
        flash('Abbonato aggiornato!')
        return redirect(url_for('auth.main_operator'))
        

    return render_template('edit_subscriber.html', form=form)



