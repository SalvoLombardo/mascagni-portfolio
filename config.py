import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

class Config:
    """Valori comuni a tutti gli ambienti."""

    # Chiave di sessione (può essere sovrascritta via variabile d'ambiente)
    SECRET_KEY = os.getenv("SECRET_KEY", "insert-your-secret-key")

    # Connessione al database
    @staticmethod
    def get_database_uri():
        database_url = os.getenv("DATABASE_URL")
        if database_url and database_url.startswith("postgres://"):
            # Converti postgres:// in postgresql:// per compatibilità SQLAlchemy
            database_url = database_url.replace("postgres://", "postgresql://", 1)
        # Fallback su SQLite locale se DATABASE_URL non è impostato
        return database_url or f"sqlite:///{BASE_DIR / 'app.db'}"

    SQLALCHEMY_DATABASE_URI = get_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Flag demo (true/false, di default false)
    DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"

    # SMS (SMSFactor)
    SMSFACTOR_API_KEY = os.getenv("SMSFACTOR_API_KEY", "")
    SMS_SENDER = os.getenv("SMS_SENDER", "Mascagni")
    # Numeri del direttivo per invii di test, separati da virgola (es. +39333...,+39348...)
    DIRETTIVO_PHONE_NUMBERS = os.getenv("DIRETTIVO_PHONE_NUMBERS", "")


class DevelopmentConfig(Config):
    """Impostazioni per l'ambiente di sviluppo locale."""
    DEBUG = True

    @staticmethod
    def _get_dev_database_uri():
        database_url = os.getenv("DATABASE_URL")
        if database_url:
            # Converti postgres:// in postgresql:// per compatibilità SQLAlchemy
            if database_url.startswith("postgres://"):
                database_url = database_url.replace("postgres://", "postgresql://", 1)
            return database_url
        return "postgresql://postgres@localhost:5432/mascagni_db"

    SQLALCHEMY_DATABASE_URI = _get_dev_database_uri()


class ProductionConfig(Config):
    """Impostazioni per l'ambiente di produzione."""
    DEBUG = False
    SECRET_KEY = os.environ["SECRET_KEY"]  # obbligatoria in produzione, crasha se mancante