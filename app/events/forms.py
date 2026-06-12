from flask_wtf import FlaskForm
from wtforms import StringField, IntegerField, DateField, SubmitField
from wtforms.validators import DataRequired, NumberRange


class CreateEventForm(FlaskForm):
    event_name = StringField('Nome evento', validators=[DataRequired()])
    event_date = DateField('Data evento', validators=[DataRequired()])
    submit = SubmitField('Crea evento')


class ReservationForm(FlaskForm):
    spectator_first_name = StringField('Nome spettatore', validators=[DataRequired()])
    spectator_last_name = StringField('Cognome spettatore', validators=[DataRequired()])
    num_seats = IntegerField('Numero posti', validators=[DataRequired(), NumberRange(min=1, message='Minimo 1 posto')])
    submit = SubmitField('Salva')


class DeleteForm(FlaskForm):
    submit = SubmitField('Elimina')
