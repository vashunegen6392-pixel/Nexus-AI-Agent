
import json
import uuid

from database.db import get_connection


def initialize_memory():
    """Create persistent conversation tables."""

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversation_sessions (
                session_id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New conversation',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversation_messages (
                message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                message_json TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (session_id)
                    REFERENCES conversation_sessions(session_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_session
            ON conversation_messages(session_id, message_id)
        """)

    print("Nexus conversation memory initialized!")


def create_session(title="New conversation"):
    """Create a new conversation session."""

    session_id = str(uuid.uuid4())

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO conversation_sessions
            (session_id, title)
            VALUES (?, ?)
            """,
            (session_id, title)
        )

    return session_id


def session_exists(session_id):
    """Check whether a conversation session exists."""

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT session_id
            FROM conversation_sessions
            WHERE session_id = ?
            """,
            (session_id,)
        ).fetchone()

    return row is not None


def save_message(session_id, message):
    """Persist a conversation message as JSON."""

    if not session_exists(session_id):
        raise ValueError("Conversation session does not exist.")

    role = message.get("role")

    if role not in ("user", "assistant", "tool"):
        raise ValueError("Unsupported conversation message role.")

    serialized_message = json.dumps(
        message,
        ensure_ascii=False
    )

    with get_connection() as connection:

        connection.execute(
            """
            INSERT INTO conversation_messages
            (session_id, role, message_json)
            VALUES (?, ?, ?)
            """,
            (session_id, role, serialized_message)
        )

        connection.execute(
            """
            UPDATE conversation_sessions
            SET updated_at = CURRENT_TIMESTAMP
            WHERE session_id = ?
            """,
            (session_id,)
        )


def get_history(session_id, limit=40):
    """Retrieve recent conversation messages in chronological order."""

    if not session_exists(session_id):
        raise ValueError("Conversation session does not exist.")

    if not isinstance(limit, int) or limit < 1 or limit > 200:
        raise ValueError("History limit must be between 1 and 200.")

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT message_json
            FROM conversation_messages
            WHERE session_id = ?
            ORDER BY message_id DESC
            LIMIT ?
            """,
            (session_id, limit)
        ).fetchall()

    # Reverse because messages were retrieved newest first.
    return [
        json.loads(row["message_json"])
        for row in reversed(rows)
    ]


def get_sessions():
    """List all saved conversation sessions."""

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT *
            FROM conversation_sessions
            ORDER BY updated_at DESC
            """
        ).fetchall()

    return [dict(row) for row in rows]


def get_message_count(session_id):
    """Count messages in a conversation."""

    with get_connection() as connection:

        row = connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM conversation_messages
            WHERE session_id = ?
            """,
            (session_id,)
        ).fetchone()

    return row["total"]
