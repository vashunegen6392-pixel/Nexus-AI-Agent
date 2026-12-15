
import unittest
from unittest.mock import patch

import agent.engine as engine

from agent.memory import initialize_memory, create_session
from database.approvals import (
    initialize_approval_schema,
    get_approval_request,
)
from database.workflows import (
    create_workflow,
    start_workflow,
    get_workflow,
)


class TestEngineExecution(unittest.TestCase):

    def setUp(self):
        initialize_memory()
        initialize_approval_schema()

        self.session_id = create_session(
            title="Engine execution automated test"
        )

        self.plan = {
            "objective": "Test approval and workflow execution",
            "analysis_only": False,
            "requires_clarification": False,
            "clarification_question": None,
            "expected_output": "A completed test workflow",
            "steps": [
                {
                    "step_number": 1,
                    "description": "Prepare the workflow",
                    "tool": None,
                    "arguments": {},
                    "reason": "Test a non-tool workflow step",
                },
                {
                    "step_number": 2,
                    "description": "Create a test customer",
                    "tool": "add_customer",
                    "arguments": {
                        "name": "Nexus Automated Test Customer",
                        "email": "nexus-test@example.com",
                        "company": "Nexus Automated Testing",
                    },
                    "reason": "Test protected action approval",
                },
                {
                    "step_number": 3,
                    "description": "Retrieve customers",
                    "tool": "get_customers",
                    "arguments": {},
                    "reason": "Test execution after approval",
                },
            ],
        }

        self.workflow_id = create_workflow(
            session_id=self.session_id,
            user_request="Run the Nexus automated workflow test",
            objective=self.plan["objective"],
            plan=self.plan,
        )

        self.assertTrue(start_workflow(self.workflow_id))

    def start_workflow_until_approval(self):
        result = engine._execute_workflow_plan(
            workflow_id=self.workflow_id,
            session_id=self.session_id,
            plan=self.plan,
            approval_mode="dashboard",
            is_resume=False,
            user_request="Run the Nexus automated workflow test",
        )

        return result

    def test_workflow_pauses_before_protected_action(self):
        with patch.object(engine, "execute_tool") as mock_execute:

            result = self.start_workflow_until_approval()

            self.assertEqual(
                result["status"],
                "awaiting_approval",
            )

            self.assertIsNotNone(result.get("approval_id"))

            # No business tool should execute before approval.
            mock_execute.assert_not_called()

            workflow = get_workflow(self.workflow_id)

            self.assertEqual(workflow["status"], "awaiting_approval")

            self.assertEqual(
                workflow["steps"][0]["status"],
                "completed",
            )

            self.assertEqual(
                workflow["steps"][1]["status"],
                "awaiting_approval",
            )

            self.assertEqual(
                workflow["steps"][2]["status"],
                "planned",
            )

            approval = get_approval_request(
                result["approval_id"]
            )

            self.assertIsNotNone(approval)
            self.assertEqual(approval["status"], "pending")
            self.assertEqual(
                approval["workflow_id"],
                self.workflow_id,
            )

            self.assertEqual(
                approval["step_id"],
                workflow["steps"][1]["step_id"],
            )

    def test_approval_executes_action_and_resumes_workflow(self):
        with patch.object(
            engine,
            "execute_tool",
        ) as mock_execute, patch.object(
            engine,
            "generate_final_response",
            return_value="Automated workflow completed successfully.",
        ):

            mock_execute.side_effect = [
                {
                    "customer_id": 12345,
                    "name": "Nexus Automated Test Customer",
                },
                [],
            ]

            pending_result = self.start_workflow_until_approval()

            self.assertEqual(
                pending_result["status"],
                "awaiting_approval",
            )

            approval_id = pending_result["approval_id"]

            # No execution should happen before approval.
            mock_execute.assert_not_called()

            approval_result = engine.approve_and_execute_approval(
                approval_id
            )

            self.assertTrue(approval_result["success"])
            self.assertEqual(
                approval_result["status"],
                "executed",
            )

            # The protected action and the remaining read-only
            # action should each execute exactly once.
            self.assertEqual(mock_execute.call_count, 2)

            executed_tools = [
                call.args[0]
                for call in mock_execute.call_args_list
            ]

            self.assertEqual(
                executed_tools,
                ["add_customer", "get_customers"],
            )

            approval = get_approval_request(approval_id)

            self.assertEqual(approval["status"], "executed")

            workflow = get_workflow(self.workflow_id)

            self.assertEqual(workflow["status"], "completed")

            self.assertEqual(
                [step["status"] for step in workflow["steps"]],
                ["completed", "completed", "completed"],
            )

            self.assertEqual(
                approval_result["workflow_status"],
                "completed",
            )

    def test_rejected_approval_does_not_execute_action(self):
        with patch.object(engine, "execute_tool") as mock_execute:

            pending_result = self.start_workflow_until_approval()

            approval_id = pending_result["approval_id"]

            rejected = engine.reject_approval(approval_id)

            self.assertTrue(rejected)

            # Rejection must never execute the protected action.
            mock_execute.assert_not_called()

            approval = get_approval_request(approval_id)

            self.assertEqual(approval["status"], "rejected")

            workflow = get_workflow(self.workflow_id)

            self.assertEqual(workflow["status"], "blocked")

            self.assertEqual(
                workflow["steps"][1]["status"],
                "blocked",
            )

            self.assertEqual(
                workflow["steps"][2]["status"],
                "planned",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
