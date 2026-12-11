"""client visiting card images and OCR text (final client scope)

Revision ID: d6f8b0c2e4a5
Revises: c4e6a8b0d2f3
Create Date: 2026-12-11 10:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd6f8b0c2e4a5'
down_revision: Union[str, Sequence[str], None] = 'c4e6a8b0d2f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('visiting_card_details', schema=None) as batch_op:
        batch_op.add_column(sa.Column('card_front_asset_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('card_back_asset_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('ocr_text', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('ocr_engine', sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column('ocr_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('card_qr_text', sa.Text(), nullable=True))
        batch_op.create_foreign_key(batch_op.f('fk_visiting_card_details_card_front_asset_id_media_assets'),
                                    'media_assets', ['card_front_asset_id'], ['id'], ondelete='SET NULL')
        batch_op.create_foreign_key(batch_op.f('fk_visiting_card_details_card_back_asset_id_media_assets'),
                                    'media_assets', ['card_back_asset_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('visiting_card_details', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_visiting_card_details_card_back_asset_id_media_assets'), type_='foreignkey')
        batch_op.drop_constraint(batch_op.f('fk_visiting_card_details_card_front_asset_id_media_assets'), type_='foreignkey')
        batch_op.drop_column('card_qr_text')
        batch_op.drop_column('ocr_at')
        batch_op.drop_column('ocr_engine')
        batch_op.drop_column('ocr_text')
        batch_op.drop_column('card_back_asset_id')
        batch_op.drop_column('card_front_asset_id')
