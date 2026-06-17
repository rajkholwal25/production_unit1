"""Create bom / bom_step / bom_step_input / process_master if missing (partial DB)."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = 'l7m8n9o0p1q2'
down_revision = 'k6l7m8n9o0p1'
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return name in set(inspect(op.get_bind()).get_table_names())


def upgrade():
    if not _has_table('process_master'):
        op.create_table(
            'process_master',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('process_code', sa.String(length=20), nullable=False),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('category', sa.String(length=50), nullable=True),
            sa.Column('default_workcenter', sa.String(length=20), nullable=True),
            sa.Column('is_active', sa.Boolean(), nullable=False),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(
            op.f('ix_process_master_category'),
            'process_master',
            ['category'],
            unique=False,
        )
        op.create_index(
            op.f('ix_process_master_process_code'),
            'process_master',
            ['process_code'],
            unique=True,
        )

    if not _has_table('bom'):
        op.create_table(
            'bom',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('detail_line_id', sa.Integer(), nullable=False),
            sa.Column('job_id', sa.String(length=20), nullable=True),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.Column('is_active', sa.Boolean(), nullable=False),
            sa.Column('created_by', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('slip_process_sequence_json', sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['detail_line_id'], ['job_detail_line.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['job_id'], ['job_master.job_no'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('detail_line_id', 'version', name='uq_bom_version'),
        )
        op.create_index(op.f('ix_bom_detail_line_id'), 'bom', ['detail_line_id'], unique=False)
        op.create_index(op.f('ix_bom_is_active'), 'bom', ['is_active'], unique=False)
        op.create_index(op.f('ix_bom_job_id'), 'bom', ['job_id'], unique=False)

    if not _has_table('bom_step'):
        op.create_table(
            'bom_step',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('bom_id', sa.Integer(), nullable=False),
            sa.Column('seq_no', sa.Integer(), nullable=False),
            sa.Column('process_code', sa.String(length=20), nullable=False),
            sa.Column('step_name', sa.String(length=100), nullable=False),
            sa.Column('warehouse', sa.String(length=20), nullable=True),
            sa.Column('uom', sa.String(length=10), nullable=True),
            sa.Column('planned_qty', sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column('output_item_code', sa.String(length=50), nullable=True),
            sa.Column('sap_doc_entry', sa.Integer(), nullable=True),
            sa.Column('sap_doc_num', sa.Integer(), nullable=True),
            sa.Column('sap_warehouse', sa.String(length=20), nullable=True),
            sa.Column('production_order_remarks', sa.String(length=254), nullable=True),
            sa.ForeignKeyConstraint(['bom_id'], ['bom.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['process_code'], ['process_master.process_code'], ondelete='RESTRICT'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('bom_id', 'seq_no', name='uq_bom_step_seq'),
        )
        op.create_index(op.f('ix_bom_step_bom_id'), 'bom_step', ['bom_id'], unique=False)

    if not _has_table('bom_step_input'):
        op.create_table(
            'bom_step_input',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('bom_step_id', sa.Integer(), nullable=False),
            sa.Column(
                'input_type',
                sa.Enum('raw_material', 'consumable', 'labour', name='bom_input_type'),
                nullable=False,
            ),
            sa.Column('sap_item_code', sa.String(length=50), nullable=True),
            sa.Column('description', sa.String(length=200), nullable=True),
            sa.Column('uom', sa.String(length=10), nullable=True),
            sa.Column('qty_per_job', sa.Numeric(precision=14, scale=4), nullable=True),
            sa.Column('sap_warehouse', sa.String(length=20), nullable=True),
            sa.ForeignKeyConstraint(['bom_step_id'], ['bom_step.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(
            op.f('ix_bom_step_input_bom_step_id'),
            'bom_step_input',
            ['bom_step_id'],
            unique=False,
        )
        op.create_index(
            op.f('ix_bom_step_input_sap_item_code'),
            'bom_step_input',
            ['sap_item_code'],
            unique=False,
        )


def downgrade():
    pass
