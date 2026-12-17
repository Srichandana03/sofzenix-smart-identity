"""client photographs remember their private original and the administrator's crop (SRS F-17 manual cropping)

Revision ID: a2c4e6f8b0d1
Revises: f8b0d2e4a6c9
Create Date: 2026-12-17

Additive: two nullable columns on media_assets. Existing photographs keep NULL (shown exactly as before).
"""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = 'a2c4e6f8b0d1'
down_revision = 'f8b0d2e4a6c9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('media_assets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('source_asset_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('crop', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'),
                                      nullable=True))
        batch_op.create_foreign_key(batch_op.f('fk_media_assets_source_asset_id_media_assets'),
                                    'media_assets', ['source_asset_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('media_assets', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_media_assets_source_asset_id_media_assets'), type_='foreignkey')
        batch_op.drop_column('crop')
        batch_op.drop_column('source_asset_id')
