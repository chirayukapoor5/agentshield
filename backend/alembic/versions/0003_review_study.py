"""Store consent and pseudonymous review-study responses separately."""

from alembic import op
import sqlalchemy as sa

revision = "0003_review_study"
down_revision = "0002_governance_pilot"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "gov_study_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("token_digest", sa.String(64), nullable=False, unique=True),
        sa.Column("consent_version", sa.String(16), nullable=False),
        sa.Column("condition", sa.String(16), nullable=False),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("consented_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime()),
        sa.Column("withdrawn_at", sa.DateTime()),
    )
    op.create_table(
        "gov_study_answers",
        sa.Column("session_id", sa.String(36), sa.ForeignKey("gov_study_sessions.id"), primary_key=True),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("case_id", sa.String(48), nullable=False),
        sa.Column("shown_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime()),
        sa.Column("active_seconds", sa.Float()),
        sa.Column("decision", sa.String(24)),
        sa.Column("reason", sa.String(32)),
    )


def downgrade():
    op.drop_table("gov_study_answers")
    op.drop_table("gov_study_sessions")
