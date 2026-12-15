
import unittest

from agent.planner import (
    validate_plan,
    request_is_read_only,
)


def make_plan(
    analysis_only=False,
    tool="get_customers",
    arguments=None,
):
    return {
        "objective": "Review business customers",
        "analysis_only": analysis_only,
        "requires_clarification": False,
        "clarification_question": None,
        "steps": [
            {
                "step_number": 1,
                "description": "Retrieve customers",
                "tool": tool,
                "arguments": arguments or {},
                "reason": "Required for the report",
            }
        ],
        "expected_output": "Customer report",
    }


class PlannerValidationTests(unittest.TestCase):

    def test_read_only_detection(self):
        self.assertTrue(
            request_is_read_only(
                "Do not create or update anything."
            )
        )

    def test_analysis_only_is_forced(self):
        plan = make_plan(analysis_only=False)

        result = validate_plan(
            plan,
            user_request="Do not modify any records."
        )

        self.assertTrue(result["analysis_only"])

    def test_protected_write_is_rejected(self):
        plan = make_plan(
            analysis_only=True,
            tool="create_task",
            arguments={"title": "Test task"},
        )

        with self.assertRaises(ValueError):
            validate_plan(plan)

    def test_unknown_tool_is_rejected(self):
        plan = make_plan(
            tool="unknown_tool"
        )

        with self.assertRaises(ValueError):
            validate_plan(plan)

    def test_invalid_arguments_are_rejected(self):
        plan = make_plan(
            tool="get_customers",
            arguments={"unexpected": "value"},
        )

        with self.assertRaises(ValueError):
            validate_plan(plan)


if __name__ == "__main__":
    unittest.main(verbosity=2)
