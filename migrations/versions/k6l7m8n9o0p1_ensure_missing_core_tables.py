"""Create item_master / job_status_history / integration_event if missing (partial DB)."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = 'k6l7m8n9o0p1'
down_revision = 'j5k6l7m8n9o0'
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return name in set(inspect(op.get_bind()).get_table_names())


def upgrade():
    if not _has_table('item_master'):
        op.create_table(
            'item_master',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('item_code', sa.String(length=128), nullable=False),
            sa.Column('item_name', sa.String(length=128), nullable=False),
            sa.Column('item_type', sa.String(length=16), nullable=False),
            sa.Column('parent_fg_code', sa.String(length=128), nullable=True),
            sa.Column('process_code', sa.String(length=32), nullable=True),
            sa.Column('material_type', sa.String(length=32), nullable=True),
            sa.Column('thickness', sa.Numeric(10, 3), nullable=True),
            sa.Column('coating', sa.String(length=16), nullable=True),
            sa.Column('pattern_id', sa.Integer(), nullable=True),
            sa.Column('bom_template_id', sa.Integer(), nullable=True),
            sa.Column('generated_fg_id', sa.Integer(), nullable=True),
            sa.Column('warehouse_code', sa.String(length=64), nullable=True),
            sa.Column('items_group_code', sa.Integer(), nullable=True),
            sa.Column('invntry_uom', sa.String(length=16), nullable=True),
            sa.Column('sal_unit_msr', sa.String(length=16), nullable=True),
            sa.Column('buy_unit_msr', sa.String(length=16), nullable=True),
            sa.Column('sales_item', sa.Boolean(), nullable=True),
            sa.Column('sap_pushed', sa.Boolean(), nullable=True),
            sa.Column('sap_pushed_at', sa.DateTime(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['bom_template_id'], ['bom_templates.id']),
            sa.ForeignKeyConstraint(['generated_fg_id'], ['generated_fg_items.id']),
            sa.ForeignKeyConstraint(['pattern_id'], ['patterns.id']),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('item_code'),
        )
        op.create_index('ix_item_master_item_code', 'item_master', ['item_code'], unique=True)
        op.create_index('ix_item_master_parent_fg_code', 'item_master', ['parent_fg_code'], unique=False)

    if not _has_table('job_status_history'):
        op.create_table(
            'job_status_history',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('job_id', sa.String(length=20), nullable=False),
            sa.Column('from_status', sa.String(length=30), nullable=True),
            sa.Column('to_status', sa.String(length=30), nullable=False),
            sa.Column('changed_at', sa.DateTime(), nullable=False),
            sa.Column('changed_by', sa.Integer(), nullable=False),
            sa.Column('reason', sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(['changed_by'], ['users.id'], ondelete='RESTRICT'),
            sa.ForeignKeyConstraint(['job_id'], ['job_master.job_no'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(
            op.f('ix_job_status_history_job_id'),
            'job_status_history',
            ['job_id'],
            unique=False,
        )

    if not _has_table('integration_event'):
        op.create_table(
            'integration_event',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('job_id', sa.String(length=20), nullable=False),
            sa.Column('target_system', sa.String(length=20), nullable=False),
            sa.Column('action', sa.String(length=50), nullable=False),
            sa.Column(
                'state',
                sa.Enum('pending', 'success', 'failed', 'retrying', name='integration_state'),
                nullable=False,
            ),
            sa.Column('request_payload', sa.JSON(), nullable=True),
            sa.Column('response_payload', sa.JSON(), nullable=True),
            sa.Column('error_message', sa.Text(), nullable=True),
            sa.Column('retry_count', sa.Integer(), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('updated_at', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['job_id'], ['job_master.job_no'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(
            op.f('ix_integration_event_job_id'),
            'integration_event',
            ['job_id'],
            unique=False,
        )
        op.create_index(
            op.f('ix_integration_event_state'),
            'integration_event',
            ['state'],
            unique=False,
        )


def downgrade():
    pass
