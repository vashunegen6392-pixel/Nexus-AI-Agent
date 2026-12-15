
import unittest
import uuid

from database.db import initialize_database
from database.workflows import (
    create_workflow,
    start_workflow,
    get_workflow,
    get_workflow_plan,
    get_next_planned_step,
    update_step_status,
    update_workflow_status,
    record_workflow_resume,
)


class TestWorkflowPersistence(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):

        self.session_id = str(uuid.uuid4())

        self.plan = {
            "objective": "Test workflow persistence",
            "analysis_only": False,
            "requires_clarification": False,
            "steps": [
                {
                    "step_number": 1,
                    "description": "First test step",
                    "tool": "get_customers",
                    "arguments": {},
                    "reason": "Retrieve customers"
                },
                {
                    "step_number": 2,
                    "description": "Second test step",
                    "tool": "get_tasks",
                    "arguments": {},
                    "reason": "Retrieve tasks"
                }
            ]
        }

        self.workflow_id = create_workflow(
            session_id=self.session_id,
            user_request="Test workflow persistence",
            objective="Test workflow persistence",
            plan=self.plan
        )

    def test_saved_plan_can_be_retrieved(self):

        saved_plan = get_workflow_plan(self.workflow_id)

        self.assertEqual(
            saved_plan["objective"],
            self.plan["objective"]
        )

        self.assertEqual(
            len(saved_plan["steps"]),
            2
        )

    def test_next_planned_step(self):

        step = get_next_planned_step(
            self.workflow_id
        )

        self.assertEqual(
            step["step_number"],
            1
        )

        update_step_status(
            step["step_id"],
            "completed",
            result={"success": True}
        )

        next_step = get_next_planned_step(
            self.workflow_id
        )

        self.assertEqual(
            next_step["step_number"],
            2
        )

    def test_workflow_resume_after_approval(self):

        start_workflow(self.workflow_id)

        workflow = get_workflow(self.workflow_id)

        first_step = workflow["steps"][0]

        update_step_status(
            first_step["step_id"],
            "awaiting_approval",
            result={"approval_id": 999}
        )

        update_workflow_status(
            self.workflow_id,
            "awaiting_approval"
        )

        update_step_status(
            first_step["step_id"],
            "completed",
            result={"success": True}
        )

        resumed = record_workflow_resume(
            self.workflow_id
        )

        self.assertTrue(resumed)

        updated = get_workflow(self.workflow_id)

        self.assertEqual(
            updated["status"],
            "running"
        )

        self.assertEqual(
            updated["resume_count"],
            1
        )

        self.assertIsNotNone(
            updated["resumed_at"]
        )

    def test_failed_workflow_cannot_resume(self):

        start_workflow(self.workflow_id)

        workflow = get_workflow(self.workflow_id)

        first_step = workflow["steps"][0]

        update_step_status(
            first_step["step_id"],
            "failed",
            error_message="Test failure"
        )

        update_workflow_status(
            self.workflow_id,
            "failed",
            "Test failure"
        )

        resumed = record_workflow_resume(
            self.workflow_id
        )

        self.assertFalse(resumed)

    def test_completed_workflow_has_no_next_step(self):

        workflow = get_workflow(self.workflow_id)

        for step in workflow["steps"]:

            update_step_status(
                step["step_id"],
                "completed",
                result={"success": True}
            )

        update_workflow_status(
            self.workflow_id,
            "completed"
        )

        next_step = get_next_planned_step(
            self.workflow_id
        )

        self.assertIsNone(next_step)


if __name__ == "__main__":
    unittest.main()
