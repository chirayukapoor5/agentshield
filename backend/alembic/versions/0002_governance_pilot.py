"""Create the V2 gateway, approval and append-only event tables."""

from alembic import op
import sqlalchemy as sa

revision = "0002_governance_pilot"
down_revision = "0001_ownership_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('gov_policies',
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('strategy', sa.String(length=16), nullable=False),
    sa.Column('rules', sa.JSON(), nullable=False),
    sa.Column('approval_ttl_seconds', sa.Integer(), nullable=False),
    sa.Column('escalation_seconds', sa.Integer(), nullable=True),
    sa.Column('expires_at', sa.DateTime(), nullable=True),
    sa.Column('revoked', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('tenant_id', 'version')
    )
    op.create_table('gov_agents',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('owner_id', sa.Integer(), nullable=False),
    sa.Column('label', sa.String(length=64), nullable=False),
    sa.Column('token_digest', sa.String(length=64), nullable=False),
    sa.Column('tools', sa.JSON(), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('expires_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['tenant_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_gov_agents_tenant_id'), 'gov_agents', ['tenant_id'], unique=False)
    op.create_table('gov_memberships',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('role', sa.String(length=16), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('user_id')
    )
    op.create_index(op.f('ix_gov_memberships_tenant_id'), 'gov_memberships', ['tenant_id'], unique=False)
    op.create_table('gov_actions',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('agent_id', sa.String(length=36), nullable=False),
    sa.Column('request_id', sa.String(length=36), nullable=False),
    sa.Column('workflow_id', sa.String(length=36), nullable=False),
    sa.Column('parent_id', sa.String(length=36), nullable=True),
    sa.Column('tool', sa.String(length=48), nullable=False),
    sa.Column('arguments', sa.JSON(), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('state', sa.String(length=24), nullable=False),
    sa.Column('risk', sa.String(length=16), nullable=False),
    sa.Column('decision', sa.String(length=24), nullable=False),
    sa.Column('reason', sa.String(length=48), nullable=False),
    sa.Column('rule_id', sa.String(length=48), nullable=True),
    sa.Column('policy_version', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('expires_at', sa.DateTime(), nullable=True),
    sa.Column('escalate_at', sa.DateTime(), nullable=True),
    sa.Column('escalated_at', sa.DateTime(), nullable=True),
    sa.Column('reviewer_id', sa.Integer(), nullable=True),
    sa.Column('reviewed_at', sa.DateTime(), nullable=True),
    sa.Column('review_reason', sa.String(length=32), nullable=True),
    sa.ForeignKeyConstraint(['agent_id'], ['gov_agents.id'], ),
    sa.ForeignKeyConstraint(['parent_id'], ['gov_actions.id'], ),
    sa.ForeignKeyConstraint(['reviewer_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['tenant_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'agent_id', 'request_id')
    )
    op.create_index('ix_gov_actions_inbox', 'gov_actions', ['tenant_id', 'state', 'created_at'], unique=False)
    op.create_table('gov_events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('action_id', sa.String(length=36), nullable=True),
    sa.Column('correlation_id', sa.String(length=36), nullable=False),
    sa.Column('workflow_id', sa.String(length=36), nullable=True),
    sa.Column('agent_id', sa.String(length=36), nullable=True),
    sa.Column('actor', sa.String(length=64), nullable=False),
    sa.Column('risk', sa.String(length=16), nullable=True),
    sa.Column('policy_version', sa.Integer(), nullable=True),
    sa.Column('kind', sa.String(length=48), nullable=False),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.Column('data', sa.JSON(), nullable=False),
    sa.ForeignKeyConstraint(['action_id'], ['gov_actions.id'], ),
    sa.ForeignKeyConstraint(['tenant_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_gov_events_timeline', 'gov_events', ['tenant_id', 'at', 'id'], unique=False)
    op.create_index('ix_gov_events_workflow', 'gov_events', ['tenant_id', 'workflow_id', 'id'], unique=False)
    op.create_table('gov_mock_tickets',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('action_id', sa.String(length=36), nullable=False),
    sa.Column('run_id', sa.Integer(), nullable=False),
    sa.Column('severity', sa.String(length=16), nullable=False),
    sa.Column('queue', sa.String(length=16), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['action_id'], ['gov_actions.id'], ),
    sa.ForeignKeyConstraint(['tenant_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('action_id'),
    sa.UniqueConstraint('tenant_id', 'run_id')
    )

    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute('''
            CREATE FUNCTION gov_events_append_only() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'governance audit is append-only';
            END;
            $$ LANGUAGE plpgsql
        ''')
        op.execute('''
            CREATE TRIGGER gov_events_immutable_rows BEFORE UPDATE OR DELETE ON gov_events
            FOR EACH ROW EXECUTE FUNCTION gov_events_append_only()
        ''')
        op.execute('''
            CREATE TRIGGER gov_events_immutable_truncate BEFORE TRUNCATE ON gov_events
            FOR EACH STATEMENT EXECUTE FUNCTION gov_events_append_only()
        ''')
    elif dialect == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            op.execute(f'''
                CREATE TRIGGER gov_events_no_{operation.lower()} BEFORE {operation} ON gov_events
                BEGIN SELECT RAISE(ABORT, 'governance audit is append-only'); END
            ''')


def downgrade() -> None:
    op.drop_table('gov_mock_tickets')
    op.drop_index('ix_gov_events_workflow', table_name='gov_events')
    op.drop_index('ix_gov_events_timeline', table_name='gov_events')
    op.drop_table('gov_events')
    op.drop_index('ix_gov_actions_inbox', table_name='gov_actions')
    op.drop_table('gov_actions')
    op.drop_index(op.f('ix_gov_memberships_tenant_id'), table_name='gov_memberships')
    op.drop_table('gov_memberships')
    op.drop_index(op.f('ix_gov_agents_tenant_id'), table_name='gov_agents')
    op.drop_table('gov_agents')
    op.drop_table('gov_policies')

    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION gov_events_append_only()")
