from app.extension import db

from flask_login import UserMixin

from datetime import datetime,timezone

class Subscriber(db.Model):
    __tablename__='subscribers'
    subscriber_id=db.Column(db.Integer, primary_key=True)
    subscriber_first_name=db.Column(db.String(100), nullable=False)
    subscriber_last_name=db.Column(db.String(100), nullable=False)
    subscriber_phone_number=db.Column(db.String(20),index=True)
    subscriber_note=db.Column(db.Text)

    # --- Privacy / GDPR ---
    # Base giuridica del trattamento (art. 6 GDPR) e momento di raccolta del consenso.
    consent_legal_basis=db.Column(db.String(50))            # es. 'contratto_associativo' | 'consenso'
    consent_given_at=db.Column(db.DateTime(timezone=True))
    # Diritto all'oblio (art. 17): anonimizzazione irreversibile dei PII, mantenendo le
    # Subscription per non falsare le statistiche aggregate (vedi PRIVACY_FEATURE_PLANNING.md).
    is_anonymized=db.Column(db.Boolean, nullable=False, default=False, index=True)
    anonymized_at=db.Column(db.DateTime(timezone=True))

    #DB relationship, a way to comunicate in a better way in some query to get something like (subscription.subscriber_first_name) like an extension of a class
    subscriptions = db.relationship('Subscription', backref='subscriber', lazy=True)
    
    def get_id(self):
        return str(self.subscriber_id)
    
    def __repr__(self):
        return f"ABBONATO:| {self.subscriber_first_name} {self.subscriber_last_name} |  NUMERO DI TELEFONO:| {self.subscriber_phone_number} | NOTE :| {self.subscriber_note}| "

class Operator(db.Model, UserMixin):
    __tablename__='operators'
    operator_id=db.Column(db.Integer, primary_key=True)
    operator_username=db.Column(db.String(100),unique=True, nullable=False)
    operator_password=db.Column(db.String(100), nullable=False)
    operator_first_name=db.Column(db.String(100), nullable=False)
    operator_last_name=db.Column(db.String(100), nullable=False)
    operator_is_admin=db.Column(db.Boolean,nullable=False,default=False)

    
    
    def get_id(self):
        return str(self.operator_id)

class SubscriptionCampaign(db.Model):
    __tablename__ = 'subscription_campaigns'
    
    campaign_id = db.Column(db.Integer, primary_key=True)
    campaign_year = db.Column(db.Integer, nullable=False, index=True, unique=True)

    def get_id(self):
        return str(self.campaign_id)
    
class Subscription(db.Model):
    __tablename__='subscriptions'
    subscription_id=db.Column(db.Integer, primary_key=True)
    subscription_is_paid=db.Column(db.Boolean,nullable=False, default=False)
    subscription_payment_method=db.Column(db.String(100))
    subscription_assigned_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )
    subscription_note=db.Column(db.Text)

    #FK of PhysicalTicket
    physical_ticket_id = db.Column(db.Integer, db.ForeignKey('physical_tickets.physical_ticket_id'), nullable=False)
    #FK of SubscriberModel
    subscriber_id=db.Column(db.Integer,db.ForeignKey('subscribers.subscriber_id'),nullable=False,index=True)
    #FK of Subscription_campaignModel
    campaign_id=db.Column(db.Integer, db.ForeignKey('subscription_campaigns.campaign_id'),nullable=False,index=True)
    #FK oof OperatorModel
    operator_id=db.Column(db.Integer, db.ForeignKey('operators.operator_id'),nullable=False)

    
    
    
    
    

    def get_id(self):
        return str(self.subscription_id)
    
    def __repr__(self):
        return f"Subcription:| {self.subscription_id}  "

class ActivityLog(db.Model):
    __tablename__ = 'activity_logs'
    log_id = db.Column(db.Integer, primary_key=True)
    operator_id = db.Column(db.Integer, db.ForeignKey('operators.operator_id'), nullable=False)
    action = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text)
    target_id = db.Column(db.Integer, nullable=True)
    target_type = db.Column(db.String(50), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    operator = db.relationship('Operator', backref='activity_logs')

class Event(db.Model):
    __tablename__ = 'events'
    event_id = db.Column(db.Integer, primary_key=True)
    event_name = db.Column(db.String(200), nullable=False)
    event_date = db.Column(db.Date, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    reservations = db.relationship('Reservation', backref='event', lazy=True, cascade='all, delete-orphan')

class Reservation(db.Model):
    __tablename__ = 'reservations'
    reservation_id = db.Column(db.Integer, primary_key=True)
    spectator_first_name = db.Column(db.String(100), nullable=False)
    spectator_last_name = db.Column(db.String(100), nullable=False)
    num_seats = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # Check-in evento (Track D): l'operatore scansiona il QR della prenotazione all'ingresso.
    checked_in = db.Column(db.Boolean, nullable=False, default=False, index=True)
    checked_in_at = db.Column(db.DateTime(timezone=True))

    event_id = db.Column(db.Integer, db.ForeignKey('events.event_id'), nullable=False)
    operator_id = db.Column(db.Integer, db.ForeignKey('operators.operator_id'), nullable=False)

    operator = db.relationship('Operator', backref='reservations')

class ExtraContact(db.Model):
    __tablename__ = 'extra_contacts'
    extra_contact_id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    phone_number = db.Column(db.String(20), nullable=False)

class PhysicalTicket(db.Model):
    __tablename__='physical_tickets'
    physical_ticket_id=db.Column(db.Integer, primary_key=True)
    physical_ticket_number=db.Column(db.Integer, nullable=False,index=True)
    physical_ticket_is_available=db.Column(db.Boolean, default=True)
    assigned_to_operator_id = db.Column(db.Integer, db.ForeignKey('operators.operator_id'), nullable=True)

    #FK of OperatorModel
    operator_id=db.Column(db.Integer, db.ForeignKey('operators.operator_id'),nullable=False)
    #FK of Subscription_campaignModel
    campaign_id=db.Column(db.Integer, db.ForeignKey('subscription_campaigns.campaign_id'),nullable=False)


    #DB relationship, a way to comunicate in a better way in some query to get something like (subscription.subscriber_first_name) like an extension of a class
    subscription = db.relationship('Subscription', backref='physical_ticket', uselist=False)
    campaign = db.relationship('SubscriptionCampaign', backref='physical_tickets')

    def get_id(self):
        return str(self.physical_ticket_id)


