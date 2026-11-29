"""create sd_item

Revision ID: 0001
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sd_item",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(64), nullable=False, index=True),
        sa.Column("site_id", sa.String(64), nullable=False, index=True),
        sa.Column("kind", sa.String(16), nullable=False, index=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("demand_type", sa.String(64), index=True),
        sa.Column("industry", sa.String(64), index=True),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("publisher_company_id", sa.String(36), index=True),
        sa.Column("publisher_contact_id", sa.String(36)),
        sa.Column("published_by_type", sa.String(16), nullable=False),
        sa.Column("source_channel", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, index=True),
        sa.Column("valid_until", sa.Date()),
        sa.Column("budget_cents", sa.Integer()),
        sa.Column("closed_reason", sa.String(200)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(64)),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("sd_item")
