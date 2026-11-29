"""建立学院课期名单相关表。

Revision ID: 0001_init
Revises:
Create Date: 2026-11-30

只用 DDL 建表，不使用 metadata.create_all —— 保证测试库与生产库走同一条迁移路径。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None


def _common_columns() -> list[sa.Column]:
    """业务表统一列：id(UUID)/org_id/site_id/created_at/created_by/updated_at/deleted_at。"""
    return [
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        "acad_session",
        *_common_columns(),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_acad_session_org", "acad_session", ["org_id", "site_id"])

    op.create_table(
        "crm_member",
        *_common_columns(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("company_short_name", sa.String(100), nullable=True),
        sa.Column("member_level", sa.String(50), nullable=True),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("owner_manager_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_crm_member_org", "crm_member", ["org_id", "site_id"])

    op.create_table(
        "acad_enrollment",
        *_common_columns(),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("acad_session.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "member_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("crm_member.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("applicant_name", sa.String(100), nullable=False),
        sa.Column("applicant_company", sa.String(120), nullable=True),
        sa.Column("applicant_phone", sa.String(32), nullable=True),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("enroll_status", sa.String(32), nullable=False),
        sa.Column("external_id", sa.String(64), nullable=True),
        sa.Column("last_synced_state", sa.String(32), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signed_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("learning_status", sa.String(40), nullable=True),
        sa.Column(
            "benefit_deducted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("owner_manager_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.UniqueConstraint(
            "org_id", "session_id", "external_id", name="uq_acad_enrollment_external"
        ),
    )
    op.create_index(
        "ix_acad_enrollment_session",
        "acad_enrollment",
        ["org_id", "session_id", "deleted_at"],
    )
    op.create_index(
        "ix_acad_enrollment_owner", "acad_enrollment", ["org_id", "owner_manager_id"]
    )

    op.create_table(
        "acad_audit_log",
        *_common_columns(),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_name", sa.String(100), nullable=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("target_type", sa.String(60), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("request_ip", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_acad_audit_org_action",
        "acad_audit_log",
        ["org_id", "action", "created_at"],
    )
    op.create_index(
        "ix_acad_audit_target", "acad_audit_log", ["target_type", "target_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_acad_audit_target", table_name="acad_audit_log")
    op.drop_index("ix_acad_audit_org_action", table_name="acad_audit_log")
    op.drop_table("acad_audit_log")
    op.drop_index("ix_acad_enrollment_owner", table_name="acad_enrollment")
    op.drop_index("ix_acad_enrollment_session", table_name="acad_enrollment")
    op.drop_table("acad_enrollment")
    op.drop_index("ix_crm_member_org", table_name="crm_member")
    op.drop_table("crm_member")
    op.drop_index("ix_acad_session_org", table_name="acad_session")
    op.drop_table("acad_session")
