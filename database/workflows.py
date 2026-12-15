
import json

from database.db import get_connection


# --------------------------------------------------
# 1. Allowed workflow statuses
# --------------------------------------------------

WORKFLOW_STATUSES = {
    "planned",
    "running",
    "completed",
    "failed",
    "awaiting_approval",
    "blocked",
}

STEP_STATUSES = WORKFLOW_STATUSES.copy()


# --------------------------------------------------
# 2. Create a workflow
# --------------------------------------------------

def create_workflow(
    session_id,
    user_request,
    objective,
    plan
):
    """
    Create a workflow execution record and save its
    validated plan and individual steps.

    Returns the newly created workflow ID.
    """

    if not isinstance(user_request, str) or not user_request.strip():
        raise ValueError("User request cannot be empty.")

    if not isinstance(objective, str) or not objective.strip():
        raise ValueError("Workflow objective cannot be empty.")

    if not isinstance(plan, dict):
        raise ValueError("Workflow plan must be a dictionary.")

    steps = plan.get("steps")

    if not isinstance(steps, list):
        raise ValueError("Workflow plan steps must be a list.")

    if plan.get("requires_clarification"):
        raise ValueError(
            "Cannot create an executable workflow requiring clarification."
        )

    plan_json = json.dumps(plan, default=str)

    with get_connection() as connection:

        cursor = connection.execute(
            """
            INSERT INTO workflow_executions (
                session_id,
                user_request,
                objective,
                plan_json,
                status
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                session_id,
                user_request,
                objective,
                plan_json,
                "planned",
            )
        )

        workflow_id = cursor.lastrowid

        for index, step in enumerate(steps, start=1):

            if not isinstance(step, dict):
                raise ValueError(
                    f"Workflow step {index} must be a dictionary."
                )

            step_number = step.get("step_number")

            if (
                not isinstance(step_number, int)
                or isinstance(step_number, bool)
                or step_number != index
            ):
                raise ValueError(
                    f"Workflow step numbering must be sequential. "
                    f"Expected {index}."
                )

            description = step.get("description")

            if not isinstance(description, str) or not description.strip():
                raise ValueError(
                    f"Workflow step {index} requires a description."
                )

            arguments = step.get("arguments", {})

            if not isinstance(arguments, dict):
                raise ValueError(
                    f"Workflow step {index} arguments must be an object."
                )

            connection.execute(
                """
                INSERT INTO workflow_steps (
                    workflow_id,
                    step_number,
                    description,
                    tool_name,
                    arguments_json,
                    reason,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    workflow_id,
                    step_number,
                    description,
                    step.get("tool"),
                    json.dumps(arguments, default=str),
                    step.get("reason"),
                    "planned",
                )
            )

    return workflow_id


# --------------------------------------------------
# 3. Start a workflow
# --------------------------------------------------

def start_workflow(workflow_id):
    """
    Change a planned workflow to running.
    """

    with get_connection() as connection:

        cursor = connection.execute(
            """
            UPDATE workflow_executions
            SET
                status = 'running',
                started_at = COALESCE(started_at, CURRENT_TIMESTAMP),
                completed_at = NULL,
                error_message = NULL
            WHERE workflow_id = ?
              AND status = 'planned'
            """,
            (workflow_id,)
        )

        return cursor.rowcount > 0


# --------------------------------------------------
# 4. Update an individual workflow step
# --------------------------------------------------

def update_step_status(
    step_id,
    new_status,
    result=None,
    error_message=None
):
    """
    Update an individual step's status and execution result.
    """

    if new_status not in STEP_STATUSES:
        raise ValueError(
            f"Invalid step status: {new_status}"
        )

    result_json = (
        json.dumps(result, default=str)
        if result is not None
        else None
    )

    with get_connection() as connection:

        cursor = connection.execute(
            """
            UPDATE workflow_steps
            SET
                status = ?,

                result_json = COALESCE(?, result_json),

                error_message = ?,

                started_at = CASE
                    WHEN ? = 'running'
                    THEN COALESCE(started_at, CURRENT_TIMESTAMP)
                    ELSE started_at
                END,

                completed_at = CASE
                    WHEN ? IN (
                        'completed',
                        'failed',
                        'blocked'
                    )
                    THEN CURRENT_TIMESTAMP
                    WHEN ? IN ('planned', 'running', 'awaiting_approval')
                    THEN NULL
                    ELSE completed_at
                END

            WHERE step_id = ?
            """,
            (
                new_status,
                result_json,
                error_message,
                new_status,
                new_status,
                new_status,
                step_id,
            )
        )

        return cursor.rowcount > 0


# --------------------------------------------------
# 5. Update overall workflow status
# --------------------------------------------------

def update_workflow_status(
    workflow_id,
    new_status,
    error_message=None
):
    """
    Update the overall workflow execution status.
    """

    if new_status not in WORKFLOW_STATUSES:
        raise ValueError(
            f"Invalid workflow status: {new_status}"
        )

    with get_connection() as connection:

        cursor = connection.execute(
            """
            UPDATE workflow_executions
            SET
                status = ?,

                error_message = ?,

                started_at = CASE
                    WHEN ? = 'running'
                    THEN COALESCE(started_at, CURRENT_TIMESTAMP)
                    ELSE started_at
                END,

                completed_at = CASE
                    WHEN ? IN (
                        'completed',
                        'failed',
                        'blocked'
                    )
                    THEN CURRENT_TIMESTAMP
                    ELSE NULL
                END

            WHERE workflow_id = ?
            """,
            (
                new_status,
                error_message,
                new_status,
                new_status,
                workflow_id,
            )
        )

        return cursor.rowcount > 0


# --------------------------------------------------
# 6. Retrieve a workflow and its steps
# --------------------------------------------------

def get_workflow(workflow_id):
    """
    Retrieve a workflow with all its individual steps.
    """

    with get_connection() as connection:

        workflow = connection.execute(
            """
            SELECT *
            FROM workflow_executions
            WHERE workflow_id = ?
            """,
            (workflow_id,)
        ).fetchone()

        if not workflow:
            return None

        steps = connection.execute(
            """
            SELECT *
            FROM workflow_steps
            WHERE workflow_id = ?
            ORDER BY step_number
            """,
            (workflow_id,)
        ).fetchall()

        result = dict(workflow)

        result["steps"] = [
            dict(step) for step in steps
        ]

        return result


# --------------------------------------------------
# 7. Retrieve the saved validated plan
# --------------------------------------------------

def get_workflow_plan(workflow_id):
    """
    Retrieve and decode the validated plan saved
    when the workflow was created.
    """

    workflow = get_workflow(workflow_id)

    if not workflow:
        return None

    plan_json = workflow.get("plan_json")

    if not plan_json:
        return None

    try:
        plan = json.loads(plan_json)

    except (json.JSONDecodeError, TypeError):
        raise ValueError(
            f"Workflow {workflow_id} contains invalid plan JSON."
        )

    if not isinstance(plan, dict):
        raise ValueError(
            f"Workflow {workflow_id} plan must be a JSON object."
        )

    return plan


# --------------------------------------------------
# 8. Get the next unfinished workflow step
# --------------------------------------------------

def get_next_planned_step(workflow_id):
    """
    Return the earliest planned step that still needs execution.

    Completed steps are never returned.
    """

    with get_connection() as connection:

        row = connection.execute(
            """
            SELECT *
            FROM workflow_steps
            WHERE workflow_id = ?
              AND status = 'planned'
            ORDER BY step_number ASC
            LIMIT 1
            """,
            (workflow_id,)
        ).fetchone()

        return dict(row) if row else None


# --------------------------------------------------
# 9. Record a workflow resumption
# --------------------------------------------------

def record_workflow_resume(workflow_id):
    """
    Resume a workflow only when it is eligible.

    A workflow with failed or blocked steps cannot
    be resumed through this function.

    Returns True if the workflow was successfully resumed.
    """

    with get_connection() as connection:

        workflow = connection.execute(
            """
            SELECT status
            FROM workflow_executions
            WHERE workflow_id = ?
            """,
            (workflow_id,)
        ).fetchone()

        if not workflow:
            return False

        if workflow["status"] not in (
            "awaiting_approval",
            "blocked"
        ):
            return False

        step_rows = connection.execute(
            """
            SELECT status
            FROM workflow_steps
            WHERE workflow_id = ?
            """,
            (workflow_id,)
        ).fetchall()

        statuses = [
            row["status"]
            for row in step_rows
        ]

        if not statuses:
            return False

        if any(
            status in ("failed", "blocked", "awaiting_approval", "running")
            for status in statuses
        ):
            return False

        if "planned" not in statuses:
            return False

        cursor = connection.execute(
            """
            UPDATE workflow_executions
            SET
                status = 'running',
                resume_count = resume_count + 1,
                resumed_at = CURRENT_TIMESTAMP,
                completed_at = NULL,
                error_message = NULL
            WHERE workflow_id = ?
              AND status IN ('awaiting_approval', 'blocked')
            """,
            (workflow_id,)
        )

        return cursor.rowcount == 1


# --------------------------------------------------
# 10. Retrieve workflow history
# --------------------------------------------------

def get_workflow_history(limit=20, session_id=None):
    """
    Retrieve recent workflows.

    Optionally filter by conversation session.
    """

    if (
        not isinstance(limit, int)
        or isinstance(limit, bool)
        or limit < 1
    ):
        raise ValueError("Limit must be a positive integer.")

    with get_connection() as connection:

        if session_id is not None:

            rows = connection.execute(
                """
                SELECT *
                FROM workflow_executions
                WHERE session_id = ?
                ORDER BY created_at DESC, workflow_id DESC
                LIMIT ?
                """,
                (session_id, limit)
            ).fetchall()

        else:

            rows = connection.execute(
                """
                SELECT *
                FROM workflow_executions
                ORDER BY created_at DESC, workflow_id DESC
                LIMIT ?
                """,
                (limit,)
            ).fetchall()

        return [
            dict(row) for row in rows
        ]
