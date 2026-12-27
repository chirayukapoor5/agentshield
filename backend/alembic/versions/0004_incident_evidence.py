"""Persist evidence references on immutable incident proposals."""

from alembic import op
import sqlalchemy as sa

revision = "0004_incident_evidence"
down_revision = "0003_review_study"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("gov_actions", sa.Column("evidence", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("gov_actions", "evidence")
