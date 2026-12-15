
import sqlite3
from pathlib import Path


# --------------------------------------------------
# 1. Project configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DB_PATH = PROJECT_ROOT / "data" / "nexus.db"


# --------------------------------------------------
# 2. Database connection
# --------------------------------------------------

def get_connection():
    """Create and return a database connection."""

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


# --------------------------------------------------
# 3. Safe database migration helper
# --------------------------------------------------

def add_column_if_missing(connection, table_name, column_name, column_type):
    """Add a column only if it does not already exist."""

    cursor = connection.execute(
        f"PRAGMA table_info({table_name})"
    )

    existing_columns = {
        row["name"]
        for row in cursor.fetchall()
    }

    if column_name not in existing_columns:
        connection.execute(
            f"ALTER TABLE {table_name} "
            f"ADD COLUMN {column_name} {column_type}"
        )

        print(
            f"Database migration: added "
            f"{table_name}.{column_name}"
        )


# --------------------------------------------------
# 4. Database initialization
# --------------------------------------------------

def initialize_database():
    """Create and safely migrate all Nexus database tables."""

    with get_connection() as connection:

        # ------------------------------------------
        # 1. Customers
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE,
                company TEXT,
                phone TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # ------------------------------------------
        # 2. Tasks
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                title TEXT NOT NULL,
                description TEXT,
                due_date TEXT,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN (
                        'pending',
                        'in_progress',
                        'completed'
                    )),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id)
                    ON DELETE SET NULL
            )
        """)

        # ------------------------------------------
        # 3. Activity logs
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS activity_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                details TEXT,
                customer_id INTEGER,
                task_id INTEGER,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id)
                    ON DELETE SET NULL,

                FOREIGN KEY (task_id)
                    REFERENCES tasks(task_id)
                    ON DELETE SET NULL
            )
        """)

        # ------------------------------------------
        # 4. Human approval requests
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS approval_requests (
                approval_id INTEGER PRIMARY KEY AUTOINCREMENT,
                action_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,

                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN (
                        'pending',
                        'approved',
                        'rejected',
                        'executed'
                    )),

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TEXT,

                workflow_id INTEGER,
                step_id INTEGER
            )
        """)

        # ------------------------------------------
        # 5. Workflow executions
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS workflow_executions (
                workflow_id INTEGER PRIMARY KEY AUTOINCREMENT,

                session_id TEXT,

                user_request TEXT NOT NULL,

                objective TEXT NOT NULL,

                plan_json TEXT,

                resume_count INTEGER NOT NULL DEFAULT 0,

                resumed_at TEXT,

                status TEXT NOT NULL DEFAULT 'planned'
                    CHECK (status IN (
                        'planned',
                        'running',
                        'completed',
                        'failed',
                        'awaiting_approval',
                        'blocked'
                    )),

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                started_at TEXT,

                completed_at TEXT,

                error_message TEXT
            )
        """)

        # ------------------------------------------
        # 6. Individual workflow steps
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS workflow_steps (
                step_id INTEGER PRIMARY KEY AUTOINCREMENT,

                workflow_id INTEGER NOT NULL,

                step_number INTEGER NOT NULL,

                description TEXT NOT NULL,

                tool_name TEXT,

                arguments_json TEXT DEFAULT '{}',

                reason TEXT,

                status TEXT NOT NULL DEFAULT 'planned'
                    CHECK (status IN (
                        'planned',
                        'running',
                        'completed',
                        'failed',
                        'awaiting_approval',
                        'blocked'
                    )),

                result_json TEXT,

                error_message TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                started_at TEXT,

                completed_at TEXT,

                FOREIGN KEY (workflow_id)
                    REFERENCES workflow_executions(workflow_id)
                    ON DELETE CASCADE,

                UNIQUE (workflow_id, step_number)
            )
        """)

        # ------------------------------------------
        # 7. Migrate existing workflow records
        # ------------------------------------------

        add_column_if_missing(
            connection,
            "workflow_executions",
            "plan_json",
            "TEXT"
        )

        add_column_if_missing(
            connection,
            "workflow_executions",
            "resume_count",
            "INTEGER NOT NULL DEFAULT 0"
        )

        add_column_if_missing(
            connection,
            "workflow_executions",
            "resumed_at",
            "TEXT"
        )

        # ------------------------------------------
        # 8. Migrate existing approval records
        # ------------------------------------------

        add_column_if_missing(
            connection,
            "approval_requests",
            "workflow_id",
            "INTEGER"
        )

        add_column_if_missing(
            connection,
            "approval_requests",
            "step_id",
            "INTEGER"
        )

        # ------------------------------------------
        # 9. Database indexes
        # ------------------------------------------

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_tasks_customer
            ON tasks(customer_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_tasks_status
            ON tasks(status)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_approvals_status
            ON approval_requests(status)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_approvals_workflow
            ON approval_requests(workflow_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_approvals_step
            ON approval_requests(step_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_workflows_status
            ON workflow_executions(status)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_workflows_session
            ON workflow_executions(session_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_workflow_steps_workflow
            ON workflow_steps(workflow_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_workflow_steps_status
            ON workflow_steps(status)
        """)

    print("Nexus database initialized successfully!")
    print(f"Database location: {DB_PATH}")


# --------------------------------------------------
# 10. Standalone initialization
# --------------------------------------------------

if __name__ == "__main__":
    initialize_database()
