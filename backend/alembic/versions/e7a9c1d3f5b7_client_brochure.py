"""optional company brochure per client (digital profile only)

Additive: one nullable column, no data is changed or moved. The previous release's queries ignore the column, but its
start-up step (`alembic upgrade head`) refuses an unknown revision, so roll back with `alembic downgrade d6f8b0c2e4a5`
(run with this release) before starting the previous one. The downgrade drops only the brochure links.

Revision ID: e7a9c1d3f5b7
Revises: d6f8b0c2e4a5
Create Date: 2026-12-12 10:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'e7a9c1d3f5b7'
down_revision: Union[str, Sequence[str], None] = 'd6f8b0c2e4a5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('visiting_card_details', schema=None) as batch_op:
        batch_op.add_column(sa.Column('brochure_asset_id', sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(batch_op.f('fk_visiting_card_details_brochure_asset_id_media_assets'),
                                    'media_assets', ['brochure_asset_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('visiting_card_details', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_visiting_card_details_brochure_asset_id_media_assets'),
                                 type_='foreignkey')
        batch_op.drop_column('brochure_asset_id')
