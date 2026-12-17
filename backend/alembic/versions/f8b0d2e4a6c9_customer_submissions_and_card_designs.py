"""customer submissions (public website form) and the client's chosen card design

Additive: one new table and one nullable column; no existing row is changed. A NULL card design means the approved
Black & Gold card, so every existing client keeps exactly the card they have. Downgrading drops the submissions and the
chosen designs only; clients, files, QR codes and scan history are not touched.

Revision ID: f8b0d2e4a6c9
Revises: e7a9c1d3f5b7
Create Date: 2026-12-16 19:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'f8b0d2e4a6c9'
down_revision: Union[str, Sequence[str], None] = 'e7a9c1d3f5b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')


def upgrade() -> None:
    op.create_table(
        'customer_submissions',
        sa.Column('reference', sa.String(length=16), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('full_name', sa.String(length=200), nullable=False),
        sa.Column('company_name', sa.String(length=200), nullable=True),
        sa.Column('mobile', sa.String(length=32), nullable=True),
        sa.Column('email', sa.String(length=254), nullable=True),
        sa.Column('card_design', sa.String(length=40), nullable=True),
        sa.Column('details', JSON, nullable=False),
        sa.Column('original', JSON, nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('consent_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('consent_version', sa.String(length=20), nullable=False),
        sa.Column('form_key', sa.String(length=64), nullable=False),
        sa.Column('dedupe_key', sa.String(length=64), nullable=False),
        sa.Column('source_hash', sa.String(length=64), nullable=False),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('profile_id', sa.Uuid(), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['profile_id'], ['profiles.id'],
                                name=op.f('fk_customer_submissions_profile_id_profiles'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_customer_submissions')),
        sa.UniqueConstraint('reference', name=op.f('uq_customer_submissions_reference')),
        sa.UniqueConstraint('form_key', name=op.f('uq_customer_submissions_form_key')),
        sa.UniqueConstraint('dedupe_key', name=op.f('uq_customer_submissions_dedupe_key')),
        sa.UniqueConstraint('profile_id', name=op.f('uq_customer_submissions_profile_id')))
    with op.batch_alter_table('customer_submissions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_customer_submissions_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_customer_submissions_source_hash'), ['source_hash'], unique=False)
    with op.batch_alter_table('visiting_card_details', schema=None) as batch_op:
        batch_op.add_column(sa.Column('card_design', sa.String(length=40), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('visiting_card_details', schema=None) as batch_op:
        batch_op.drop_column('card_design')
    op.drop_table('customer_submissions')
