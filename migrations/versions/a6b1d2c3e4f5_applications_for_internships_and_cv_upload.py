"""Applications can target internships and carry an uploaded CV

Revision ID: a6b1d2c3e4f5
Revises: e0aa3c095133
Create Date: 2026-12-14 09:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a6b1d2c3e4f5'
down_revision = 'e0aa3c095133'
branch_labels = None
depends_on = None


def upgrade():
    # SQLite cannot change a column's NOT NULL setting in place, so Alembic rebuilds the table (batch mode).
    with op.batch_alter_table('applications', schema=None) as batch_op:
        batch_op.add_column(sa.Column('internship_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('cv_filename', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('cv_original_name', sa.String(length=150), nullable=True))
        batch_op.alter_column('job_id', existing_type=sa.Integer(), nullable=True)
        batch_op.create_index(batch_op.f('ix_applications_internship_id'), ['internship_id'], unique=False)
        batch_op.create_foreign_key(
            'fk_applications_internship_id_internships', 'internships', ['internship_id'], ['id'], ondelete='CASCADE'
        )
        batch_op.create_unique_constraint(
            'uq_student_internship_application', ['student_profile_id', 'internship_id']
        )
        batch_op.create_check_constraint(
            'ck_application_exactly_one_listing',
            '(job_id IS NOT NULL AND internship_id IS NULL) OR (job_id IS NULL AND internship_id IS NOT NULL)',
        )


def downgrade():
    # Applications to internships cannot exist in the old shape, so they are removed first.
    op.execute('DELETE FROM applications WHERE job_id IS NULL')
    with op.batch_alter_table('applications', schema=None) as batch_op:
        batch_op.drop_constraint('ck_application_exactly_one_listing', type_='check')
        batch_op.drop_constraint('uq_student_internship_application', type_='unique')
        batch_op.drop_constraint('fk_applications_internship_id_internships', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_applications_internship_id'))
        batch_op.alter_column('job_id', existing_type=sa.Integer(), nullable=False)
        batch_op.drop_column('cv_original_name')
        batch_op.drop_column('cv_filename')
        batch_op.drop_column('internship_id')
