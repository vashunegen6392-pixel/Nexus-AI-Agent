
from database.db import get_connection


def check_columns(table_name):
    with get_connection() as connection:
        rows = connection.execute(
            f"PRAGMA table_info({table_name})"
        ).fetchall()

        return {
            row["name"]
            for row in rows
        }


workflow_columns = check_columns("workflow_executions")
approval_columns = check_columns("approval_requests")

required_workflow_columns = {
    "plan_json",
    "resume_count",
    "resumed_at",
}

required_approval_columns = {
    "workflow_id",
    "step_id",
}

print("\nWORKFLOW DATABASE MIGRATION TEST")
print("=" * 45)

for column in sorted(required_workflow_columns):
    result = column in workflow_columns

    print(
        f"{column}: "
        f"{'PASSED' if result else 'FAILED'}"
    )

for column in sorted(required_approval_columns):
    result = column in approval_columns

    print(
        f"{column}: "
        f"{'PASSED' if result else 'FAILED'}"
    )

assert required_workflow_columns.issubset(workflow_columns)
assert required_approval_columns.issubset(approval_columns)

print("\nAll database migration tests passed.")

