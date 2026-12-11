"""profile theme and cover image

Revision ID: 7a1c2e9b4d10
Revises: 6f560843da06
Create Date: 2026-12-10 16:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '7a1c2e9b4d10'
down_revision: Union[str, Sequence[str], None] = '6f560843da06'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('theme', sa.String(length=20), server_default='classic', nullable=False))
        batch_op.add_column(sa.Column('cover_asset_id', sa.Uuid(), nullable=True))
        batch_op.create_foreign_key('fk_profiles_cover_asset_id_media_assets', 'media_assets', ['cover_asset_id'],
                                    ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.drop_constraint('fk_profiles_cover_asset_id_media_assets', type_='foreignkey')
        batch_op.drop_column('cover_asset_id')
        batch_op.drop_column('theme')
