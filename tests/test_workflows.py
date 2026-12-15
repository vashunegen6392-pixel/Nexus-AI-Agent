
import unittest

from database.db import initialize_database
from database.workflows import (
    create_workflow,
    start_workflow,
    update_step_status,
    update_workflow_status,
    get_workflow,
    get_workflow_history,
)


class WorkflowManagementTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):

        self.plan = {
            "requires_clarification": False,
            "steps": [
                {
                    "step_number": 1,
                    "description": "Retrieve customers",
                    "tool": "get_customers",
                    "arguments": {},
                    "reason": "Customer information is required."
                },
                {
                    "step_number": 2,
                    "description": "Retrieve tasks",
                    "tool": "get_tasks",
                    "arguments": {},
                    "reason": "Task information is required."
                },
                {
                    "step_number": 3,
                    "description": "Prepare business report",
                    "tool": None,
                    "arguments": {},
                    "reason": "Summarize the retrieved information."
                }
            ]
        }

        self.workflow_id = create_workflow(
            session_id="workflow-test-session",
            user_request="Review customers and tasks.",
            objective="Prepare a consolidated business report.",
            plan=self.plan
        )

    def test_workflow_creation(self):

        workflow = get_workflow(self.workflow_id)

        self.assertIsNotNone(workflow)
        self.assertEqual(workflow["status"], "planned")
        self.assertEqual(len(workflow["steps"]), 3)

    def test_start_workflow(self):

        result = start_workflow(self.workflow_id)

        self.assertTrue(result)

        workflow = get_workflow(self.workflow_id)

        self.assertEqual(workflow["status"], "running")
        self.assertIsNotNone(workflow["started_at"])

    def test_step_status_update(self):

        workflow = get_workflow(self.workflow_id)
        first_step_id = workflow["steps"][0]["step_id"]

        result = update_step_status(
            first_step_id,
            "running"
        )

        self.assertTrue(result)

        result = update_step_status(
            first_step_id,
            "completed",
            result={"customers_found": 5}
        )

        self.assertTrue(result)

        updated_workflow = get_workflow(self.workflow_id)
        first_step = updated_workflow["steps"][0]

        self.assertEqual(first_step["status"], "completed")
        self.assertIsNotNone(first_step["result_json"])
        self.assertIsNotNone(first_step["completed_at"])

    def test_workflow_status_update(self):

        result = update_workflow_status(
            self.workflow_id,
            "completed"
        )

        self.assertTrue(result)

        workflow = get_workflow(self.workflow_id)

        self.assertEqual(workflow["status"], "completed")
        self.assertIsNotNone(workflow["completed_at"])

    def test_workflow_history(self):

        history = get_workflow_history(
            limit=10,
            session_id="workflow-test-session"
        )

        self.assertTrue(
            any(
                item["workflow_id"] == self.workflow_id
                for item in history
            )
        )

    def test_invalid_workflow_status(self):

        with self.assertRaises(ValueError):
            update_workflow_status(
                self.workflow_id,
                "invalid_status"
            )

    def test_invalid_step_status(self):

        workflow = get_workflow(self.workflow_id)
        first_step_id = workflow["steps"][0]["step_id"]

        with self.assertRaises(ValueError):
            update_step_status(
                first_step_id,
                "invalid_status"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
