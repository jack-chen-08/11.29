"""create sop_form / sop_instance / sop_submission

Revision ID: 0001
Revises: 
Create Date: 2026-11-30 01:03:25.013168
"""
from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('sop_form',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('form_code', sa.String(length=64), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('schema_json', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_by', sa.String(length=64), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('org_id', sa.String(length=64), nullable=False),
    sa.Column('site_id', sa.String(length=64), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_sop_form_form_code'), 'sop_form', ['form_code'], unique=False)
    op.create_index(op.f('ix_sop_form_org_id'), 'sop_form', ['org_id'], unique=False)
    op.create_index(op.f('ix_sop_form_site_id'), 'sop_form', ['site_id'], unique=False)
    op.create_table('sop_instance',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('form_id', sa.String(length=36), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_by', sa.String(length=64), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('org_id', sa.String(length=64), nullable=False),
    sa.Column('site_id', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['form_id'], ['sop_form.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_sop_instance_form_id'), 'sop_instance', ['form_id'], unique=False)
    op.create_index(op.f('ix_sop_instance_org_id'), 'sop_instance', ['org_id'], unique=False)
    op.create_index(op.f('ix_sop_instance_site_id'), 'sop_instance', ['site_id'], unique=False)
    op.create_table('sop_submission',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('instance_id', sa.String(length=36), nullable=False),
    sa.Column('form_id', sa.String(length=36), nullable=False),
    sa.Column('payload', sa.JSON(), nullable=False),
    sa.Column('valid', sa.Boolean(), nullable=False),
    sa.Column('errors_json', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_by', sa.String(length=64), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('org_id', sa.String(length=64), nullable=False),
    sa.Column('site_id', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['form_id'], ['sop_form.id'], ),
    sa.ForeignKeyConstraint(['instance_id'], ['sop_instance.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_sop_submission_form_id'), 'sop_submission', ['form_id'], unique=False)
    op.create_index(op.f('ix_sop_submission_instance_id'), 'sop_submission', ['instance_id'], unique=False)
    op.create_index(op.f('ix_sop_submission_org_id'), 'sop_submission', ['org_id'], unique=False)
    op.create_index(op.f('ix_sop_submission_site_id'), 'sop_submission', ['site_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_sop_submission_site_id'), table_name='sop_submission')
    op.drop_index(op.f('ix_sop_submission_org_id'), table_name='sop_submission')
    op.drop_index(op.f('ix_sop_submission_instance_id'), table_name='sop_submission')
    op.drop_index(op.f('ix_sop_submission_form_id'), table_name='sop_submission')
    op.drop_table('sop_submission')
    op.drop_index(op.f('ix_sop_instance_site_id'), table_name='sop_instance')
    op.drop_index(op.f('ix_sop_instance_org_id'), table_name='sop_instance')
    op.drop_index(op.f('ix_sop_instance_form_id'), table_name='sop_instance')
    op.drop_table('sop_instance')
    op.drop_index(op.f('ix_sop_form_site_id'), table_name='sop_form')
    op.drop_index(op.f('ix_sop_form_org_id'), table_name='sop_form')
    op.drop_index(op.f('ix_sop_form_form_code'), table_name='sop_form')
    op.drop_table('sop_form')
