
from database.db import initialize_database

from database.approvals import (
    initialize_approval_schema,
    create_approval_request,
    get_approval_request,
    get_approval_request_for_step,
)


def test_approval_workflow_linkage():

    initialize_database()
    initialize_approval_schema()

    print("\nCreating linked approval request...")

    workflow_id = 999999
    step_id = 888888

    approval_id = create_approval_request(
        "create_task",
        {
            "title": "Workflow Linkage Test",
            "customer_id": 1
        },
        workflow_id=workflow_id,
        step_id=step_id
    )

    print("Approval ID:", approval_id)

    print("\nChecking saved workflow and step IDs...")

    record = get_approval_request(approval_id)

    assert record is not None
    assert record["workflow_id"] == workflow_id
    assert record["step_id"] == step_id

    print("Workflow ID:", record["workflow_id"])
    print("Step ID:", record["step_id"])

    print("\nChecking approval lookup by workflow step...")

    linked_record = get_approval_request_for_step(
        workflow_id,
        step_id
    )

    assert linked_record is not None
    assert linked_record["approval_id"] == approval_id

    print("Correct approval retrieved.")

    print("\nChecking incomplete linkage validation...")

    try:
        create_approval_request(
            "create_task",
            {"title": "Invalid Linkage Test"},
            workflow_id=workflow_id
        )

        raise AssertionError(
            "Incomplete workflow linkage was accepted."
        )

    except ValueError:
        print("Incomplete linkage correctly rejected.")

    print("\nAll approval linkage tests passed!")


if __name__ == "__main__":
    test_approval_workflow_linkage()
