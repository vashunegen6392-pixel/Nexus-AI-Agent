
from database.db import initialize_database

from database.approvals import (
    initialize_approval_schema,
    create_approval_request,
    get_approval_request,
    review_approval_request,
    claim_approval_for_execution,
    mark_approval_executed,
    record_execution_failure,
)


def test_approval_workflow():

    initialize_database()
    initialize_approval_schema()

    print("\nCreating approval request...")

    approval_id = create_approval_request(
        "create_task",
        {
            "title": "Approval Safety Test",
            "customer_id": 1
        }
    )

    print("Approval ID:", approval_id)

    print("\nApproving request...")

    assert review_approval_request(
        approval_id, "approved"
    )

    print("\nClaiming request for execution...")

    assert claim_approval_for_execution(approval_id)

    print("\nChecking duplicate execution protection...")

    duplicate_claim = claim_approval_for_execution(approval_id)

    assert duplicate_claim is False

    print("Duplicate claim correctly rejected.")

    print("\nMarking request as executed...")

    assert mark_approval_executed(approval_id)

    record = get_approval_request(approval_id)

    print("\nFinal approval record:")
    print(record)

    assert record["status"] == "executed"

    print("\nAll approval safety tests passed!")


if __name__ == "__main__":
    test_approval_workflow()
