"""release flags (a named switch such as live_version = v2, for a rollback)

Revision ID: 0003
Revises: 0002
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE IF NOT EXISTS release_flags(
        name text PRIMARY KEY, value text NOT NULL, updated timestamptz NOT NULL DEFAULT now())""")
    op.execute("ALTER TABLE release_flags ENABLE ROW LEVEL SECURITY")
    op.execute("INSERT INTO schema_version(version) VALUES (2) ON CONFLICT DO NOTHING")


def downgrade():
    op.execute("DROP TABLE IF EXISTS release_flags")
