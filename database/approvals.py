
import json

from database.db import get_connection


# --------------------------------------------------
# 1. Ensure approval database has the latest columns
# --------------------------------------------------

def initialize_approval_schema():

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("PRAGMA table_info(approval_requests)")

        columns = {
            row["name"]
            for row in cursor.fetchall()
        }

        if not columns:
            raise RuntimeError(
                "approval_requests table does not exist. "
                "Run initialize_database() first."
            )

        required_columns = {
            "execution_started_at": "TEXT",
            "execution_error": "TEXT",
            "workflow_id": "INTEGER",
            "step_id": "INTEGER",
        }

        for column_name, column_type in required_columns.items():

            if column_name not in columns:

                cursor.execute(
                    f"""
                    ALTER TABLE approval_requests
                    ADD COLUMN {column_name} {column_type}
                    """
                )

        connection.commit()

    finally:
        connection.close()


# --------------------------------------------------
# 2. Create an approval request
# --------------------------------------------------

def create_approval_request(
    action_type,
    payload,
    workflow_id=None,
    step_id=None
):

    if not action_type:
        raise ValueError("Action type is required.")

    if not isinstance(payload, dict):
        raise ValueError("Payload must be a dictionary.")

    if (workflow_id is None) != (step_id is None):
        raise ValueError(
            "workflow_id and step_id must either both be "
            "provided or both be None."
        )

    if workflow_id is not None:

        if (
            isinstance(workflow_id, bool)
            or not isinstance(workflow_id, int)
            or workflow_id <= 0
        ):
            raise ValueError(
                "workflow_id must be a positive integer."
            )

        if (
            isinstance(step_id, bool)
            or not isinstance(step_id, int)
            or step_id <= 0
        ):
            raise ValueError(
                "step_id must be a positive integer."
            )

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO approval_requests (
                action_type,
                payload_json,
                status,
                workflow_id,
                step_id
            )
            VALUES (?, ?, 'pending', ?, ?)
            """,
            (
                action_type,
                json.dumps(payload, default=str),
                workflow_id,
                step_id
            )
        )

        approval_id = cursor.lastrowid

        connection.commit()

        return approval_id

    finally:
        connection.close()


# --------------------------------------------------
# 3. Get pending approval requests
# --------------------------------------------------

def get_pending_approvals():

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT *
            FROM approval_requests
            WHERE status = 'pending'
            ORDER BY created_at ASC
            """
        )

        return [
            dict(row)
            for row in cursor.fetchall()
        ]

    finally:
        connection.close()


# --------------------------------------------------
# 4. Get one approval request
# --------------------------------------------------

def get_approval_request(approval_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT *
            FROM approval_requests
            WHERE approval_id = ?
            """,
            (approval_id,)
        )

        row = cursor.fetchone()

        return dict(row) if row else None

    finally:
        connection.close()


# --------------------------------------------------
# 5. Get approval associated with a workflow step
# --------------------------------------------------

def get_approval_request_for_step(workflow_id, step_id):

    if (
        isinstance(workflow_id, bool)
        or not isinstance(workflow_id, int)
        or workflow_id <= 0
    ):
        raise ValueError(
            "workflow_id must be a positive integer."
        )

    if (
        isinstance(step_id, bool)
        or not isinstance(step_id, int)
        or step_id <= 0
    ):
        raise ValueError(
            "step_id must be a positive integer."
        )

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT *
            FROM approval_requests
            WHERE workflow_id = ?
              AND step_id = ?
            ORDER BY approval_id DESC
            LIMIT 1
            """,
            (workflow_id, step_id)
        )

        row = cursor.fetchone()

        return dict(row) if row else None

    finally:
        connection.close()


# --------------------------------------------------
# 6. Approve or reject a pending request
# --------------------------------------------------

def review_approval_request(approval_id, decision):

    if not isinstance(decision, str):
        raise ValueError(
            "Decision must be 'approved' or 'rejected'."
        )

    decision = decision.lower().strip()

    if decision not in ("approved", "rejected"):
        raise ValueError(
            "Decision must be 'approved' or 'rejected'."
        )

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE approval_requests
            SET status = ?,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE approval_id = ?
              AND status = 'pending'
            """,
            (decision, approval_id)
        )

        updated = cursor.rowcount == 1

        if updated:
            connection.commit()
        else:
            connection.rollback()

        return updated

    finally:
        connection.close()


# --------------------------------------------------
# 7. Claim an approved request for one-time execution
# --------------------------------------------------

def claim_approval_for_execution(approval_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE approval_requests
            SET execution_started_at = CURRENT_TIMESTAMP,
                execution_error = NULL
            WHERE approval_id = ?
              AND status = 'approved'
              AND execution_started_at IS NULL
            """,
            (approval_id,)
        )

        claimed = cursor.rowcount == 1

        if claimed:
            connection.commit()
        else:
            connection.rollback()

        return claimed

    finally:
        connection.close()


# --------------------------------------------------
# 8. Mark a claimed request as executed
# --------------------------------------------------

def mark_approval_executed(approval_id):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE approval_requests
            SET status = 'executed',
                execution_error = NULL
            WHERE approval_id = ?
              AND status = 'approved'
              AND execution_started_at IS NOT NULL
            """,
            (approval_id,)
        )

        updated = cursor.rowcount == 1

        if updated:
            connection.commit()
        else:
            connection.rollback()

        return updated

    finally:
        connection.close()


# --------------------------------------------------
# 9. Record an execution failure
# --------------------------------------------------

def record_execution_failure(approval_id, error_message):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE approval_requests
            SET execution_error = ?
            WHERE approval_id = ?
              AND status = 'approved'
              AND execution_started_at IS NOT NULL
            """,
            (str(error_message), approval_id)
        )

        updated = cursor.rowcount == 1

        if updated:
            connection.commit()
        else:
            connection.rollback()

        return updated

    finally:
        connection.close()
