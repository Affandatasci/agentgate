"""base tables: runs, traces, marks (what turn 4 created with init_schema)

Revision ID: 0001
Revises:
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE IF NOT EXISTS schema_version(version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())""")
    op.execute("""CREATE TABLE IF NOT EXISTS runs(
        run_id text PRIMARY KEY, started timestamptz NOT NULL DEFAULT now(), trials integer, agent_version text,
        meta jsonb NOT NULL DEFAULT '{}'::jsonb)""")
    op.execute("""CREATE TABLE IF NOT EXISTS traces(
        run_id text NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
        case_id text NOT NULL, trial integer NOT NULL, group_name text NOT NULL, passed boolean NOT NULL,
        skipped boolean NOT NULL DEFAULT false, known_finding text NOT NULL DEFAULT '', trace jsonb NOT NULL,
        text_blob text NOT NULL DEFAULT '',
        search tsvector GENERATED ALWAYS AS (to_tsvector('simple', text_blob)) STORED,
        PRIMARY KEY (run_id, case_id, trial))""")
    op.execute("CREATE INDEX IF NOT EXISTS traces_search_gin ON traces USING GIN (search)")
    op.execute("CREATE INDEX IF NOT EXISTS traces_json_gin ON traces USING GIN (trace jsonb_path_ops)")
    op.execute("CREATE INDEX IF NOT EXISTS traces_group ON traces (run_id, group_name)")
    op.execute("""CREATE TABLE IF NOT EXISTS marks(
        case_id text NOT NULL, trial integer NOT NULL DEFAULT 0, mark integer NOT NULL,
        failure_tag text NOT NULL DEFAULT '', note text NOT NULL DEFAULT '', round integer NOT NULL DEFAULT 1,
        created timestamptz NOT NULL DEFAULT now())""")


def downgrade():
    op.execute("DROP TABLE IF EXISTS marks")
    op.execute("DROP TABLE IF EXISTS traces")
    op.execute("DROP TABLE IF EXISTS runs")
