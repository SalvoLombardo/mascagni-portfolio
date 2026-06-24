"""add privacy/GDPR fields to subscriber

Revision ID: a1b2c3d4e5f6
Revises: e228d562d177
Create Date: 2026-06-24 00:00:00.000000

Aggiunge i campi per consenso/base giuridica e per l'anonimizzazione (diritto
all'oblio) sul modello Subscriber. Vedi app/docs/PRIVACY_FEATURE_PLANNING.md.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = 'e228d562d177'
branch_labels = None
depends_on = None


def upgrade():
    # batch_alter_table per compatibilità SQLite (fallback) oltre a PostgreSQL (prod).
    with op.batch_alter_table('subscribers', schema=None) as batch_op:
        batch_op.add_column(sa.Column('consent_legal_basis', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('consent_given_at', sa.DateTime(timezone=True), nullable=True))
        # server_default='0' popola i record esistenti; il default applicativo resta in model.
        batch_op.add_column(sa.Column('is_anonymized', sa.Boolean(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('anonymized_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index(batch_op.f('ix_subscribers_is_anonymized'), ['is_anonymized'], unique=False)


def downgrade():
    with op.batch_alter_table('subscribers', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_subscribers_is_anonymized'))
        batch_op.drop_column('anonymized_at')
        batch_op.drop_column('is_anonymized')
        batch_op.drop_column('consent_given_at')
        batch_op.drop_column('consent_legal_basis')
