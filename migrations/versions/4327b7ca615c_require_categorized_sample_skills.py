"""Require categorized sample skills

Revision ID: 4327b7ca615c
Revises: c67b9b09f608
Create Date: 2026-12-13 17:34:50.480970

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "4327b7ca615c"
down_revision = "c67b9b09f608"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        UPDATE skills
        SET category = CASE
            WHEN lower(trim(name)) IN (
                'communication', 'teamwork', 'problem solving',
                'critical thinking', 'time management', 'leadership',
                'adaptability', 'creativity', 'presentation skills'
            ) THEN 'soft'
            ELSE 'technical'
        END
        WHERE category IS NULL OR trim(category) = ''
        """
    )

    with op.batch_alter_table("career_paths", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_sample_data",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )

    op.execute("UPDATE career_paths SET is_sample_data = 1")

    with op.batch_alter_table("skills", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_sample_data",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.alter_column(
            "category",
            existing_type=sa.VARCHAR(length=100),
            type_=sa.String(length=30),
            nullable=False,
        )

    op.execute("UPDATE skills SET is_sample_data = 1")


def downgrade():
    with op.batch_alter_table("skills", schema=None) as batch_op:
        batch_op.alter_column(
            "category",
            existing_type=sa.String(length=30),
            type_=sa.VARCHAR(length=100),
            nullable=True,
        )
        batch_op.drop_column("is_sample_data")

    with op.batch_alter_table("career_paths", schema=None) as batch_op:
        batch_op.drop_column("is_sample_data")
