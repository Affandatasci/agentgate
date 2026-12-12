"""live recordings and their scores

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE IF NOT EXISTS recordings(
        id bigserial PRIMARY KEY, created timestamptz NOT NULL DEFAULT now(), source text NOT NULL DEFAULT 'whatsapp',
        customer_hash text NOT NULL DEFAULT '', business text NOT NULL DEFAULT '', user_text text NOT NULL DEFAULT '',
        reply text NOT NULL DEFAULT '', ok boolean NOT NULL DEFAULT true, flags jsonb NOT NULL DEFAULT '[]'::jsonb,
        agent_version text NOT NULL DEFAULT '')""")
    op.execute("CREATE INDEX IF NOT EXISTS recordings_created ON recordings (created DESC)")
    op.execute("""CREATE TABLE IF NOT EXISTS recording_scores(
        recording_id bigint PRIMARY KEY REFERENCES recordings(id) ON DELETE CASCADE, scored timestamptz NOT NULL DEFAULT now(),
        method text NOT NULL, verdict jsonb NOT NULL DEFAULT '{}'::jsonb, passed boolean NOT NULL)""")
    # Row level security on, no public policy: Supabase's public (anon) key cannot read or write these tables.
    op.execute("ALTER TABLE recordings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE recording_scores ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.execute("DROP TABLE IF EXISTS recording_scores")
    op.execute("DROP TABLE IF EXISTS recordings")
