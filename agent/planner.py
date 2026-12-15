
import os
import json

from dotenv import load_dotenv
from openai import OpenAI

from tools.business_tools import TOOL_DEFINITIONS


# --------------------------------------------------
# 1. API configuration
# --------------------------------------------------

load_dotenv()

api_key = os.getenv("GROQ_API_KEY")
model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

if not api_key:
    raise ValueError("GROQ_API_KEY is missing. Check your .env file.")

client = OpenAI(
    api_key=api_key,
    base_url="https://api.groq.com/openai/v1"
)


# --------------------------------------------------
# 2. Safety configuration
# --------------------------------------------------

PROTECTED_TOOLS = {
    "add_customer",
    "create_task",
    "update_task_status",
}

READ_ONLY_PHRASES = (
    "analysis only",
    "read only",
    "read-only",
    "do not modify",
    "don't modify",
    "do not change",
    "don't change",
    "do not create",
    "don't create",
    "do not update",
    "don't update",
    "do not delete",
    "don't delete",
    "without making changes",
    "without modifying",
    "no changes",
    "no modifications",
)


def request_is_read_only(user_request):
    """
    Independently detect explicit read-only instructions.
    This does not rely on the model's analysis_only value.
    """

    text = user_request.lower()

    return any(
        phrase in text
        for phrase in READ_ONLY_PHRASES
    )


# --------------------------------------------------
# 3. Available tool discovery
# --------------------------------------------------

def get_available_tools():

    available = {}

    for definition in TOOL_DEFINITIONS:

        function = definition.get("function", {})
        name = function.get("name")

        if name:
            available[name] = {
                "description": function.get("description", ""),
                "parameters": function.get("parameters", {})
            }

    return available


# --------------------------------------------------
# 4. Planning instructions
# --------------------------------------------------

PLANNER_PROMPT = """
You are the planning component of Nexus, an AI Business
Operations Agent.

Your responsibility is to convert a user's business request
into a clear, ordered execution plan.

You DO NOT execute tools.
You DO NOT modify business records.
You DO NOT claim that any operation has been completed.

Planning rules:

1. Understand the user's objective.
2. Break complex requests into small, logical steps.
3. Put steps in the correct execution order.
4. Recommend existing tools only when necessary.
5. Use only tool names from the available tools list.
6. If a step requires no tool, use null for its tool field.
7. Use arguments that match the selected tool's parameter schema.
8. Never invent tool names or unsupported arguments.
9. If essential information is missing, request clarification.
10. Respect analysis-only instructions.
11. If the user prohibits changes, set analysis_only to true.
12. Never propose protected write operations in an analysis-only plan.
13. Protected operations require human approval during execution.
14. Do not recommend deleting records unless explicitly requested.
15. Number steps sequentially, starting at 1.
16. If clarification is essential, return an empty steps array.

Return ONLY valid JSON using this structure:

{
    "objective": "Short description of the user's goal",
    "analysis_only": true,
    "requires_clarification": false,
    "clarification_question": null,
    "steps": [
        {
            "step_number": 1,
            "description": "What this step accomplishes",
            "tool": "get_customers",
            "arguments": {},
            "reason": "Why this step is needed"
        }
    ],
    "expected_output": "Description of the final result"
}

All fields are required.

The analysis_only field must be true when the request
is explicitly analysis-only or prohibits changes.

If clarification is required:
- Set requires_clarification to true.
- Provide a clear clarification_question.
- Return an empty steps array.

If clarification is not required:
- Set requires_clarification to false.
- Set clarification_question to null.
"""


# --------------------------------------------------
# 5. JSON extraction
# --------------------------------------------------

def extract_json(response_text):

    text = (response_text or "").strip()

    if text.startswith("```"):

        lines = text.splitlines()

        if lines and lines[0].startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        text = "\n".join(lines).strip()

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1 or end <= start:
        raise ValueError(
            "Planner did not return a valid JSON object."
        )

    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Planner returned invalid JSON: {error}"
        ) from error


# --------------------------------------------------
# 6. JSON schema argument validation
# --------------------------------------------------

def validate_value_against_schema(value, schema, path):

    if not isinstance(schema, dict):
        raise ValueError(f"Invalid tool schema at {path}.")

    expected_type = schema.get("type")

    if isinstance(expected_type, list):
        valid = any(
            check_json_type(value, item)
            for item in expected_type
        )
    elif expected_type:
        valid = check_json_type(value, expected_type)
    else:
        valid = True

    if not valid:
        raise ValueError(
            f"{path} must match JSON type '{expected_type}'."
        )

    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(
            f"{path} must be one of: {schema['enum']}."
        )

    if expected_type == "object" and isinstance(value, dict):

        properties = schema.get("properties", {})
        required = schema.get("required", [])

        for field in required:
            if field not in value:
                raise ValueError(
                    f"{path} is missing required argument '{field}'."
                )

        if schema.get("additionalProperties") is False:
            unknown = set(value) - set(properties)

            if unknown:
                raise ValueError(
                    f"{path} contains unsupported arguments: "
                    f"{sorted(unknown)}"
                )

        for key, item in value.items():
            if key in properties:
                validate_value_against_schema(
                    item,
                    properties[key],
                    f"{path}.{key}"
                )

    if expected_type == "array" and isinstance(value, list):

        item_schema = schema.get("items")

        if item_schema:
            for index, item in enumerate(value):
                validate_value_against_schema(
                    item,
                    item_schema,
                    f"{path}[{index}]"
                )


def check_json_type(value, expected_type):

    checks = {
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "null": lambda v: v is None,
    }

    check = checks.get(expected_type)

    if check is None:
        raise ValueError(
            f"Unsupported JSON schema type: {expected_type}"
        )

    return check(value)


def validate_tool_arguments(tool_name, arguments, available_tools):

    tool_schema = available_tools[tool_name]["parameters"]

    validate_value_against_schema(
        arguments,
        tool_schema,
        f"Arguments for {tool_name}"
    )


# --------------------------------------------------
# 7. Validate the generated plan
# --------------------------------------------------

def validate_plan(plan, user_request=None):

    if not isinstance(plan, dict):
        raise ValueError("The plan must be a JSON object.")

    required_fields = {
        "objective",
        "analysis_only",
        "requires_clarification",
        "clarification_question",
        "steps",
        "expected_output",
    }

    missing = required_fields - set(plan.keys())

    if missing:
        raise ValueError(
            f"Planner output is missing fields: {sorted(missing)}"
        )

    for field in ("objective", "expected_output"):
        if not isinstance(plan[field], str) or not plan[field].strip():
            raise ValueError(f"{field} must be non-empty text.")

    if not isinstance(plan["analysis_only"], bool):
        raise ValueError("analysis_only must be true or false.")

    if not isinstance(plan["requires_clarification"], bool):
        raise ValueError(
            "requires_clarification must be true or false."
        )

    if not isinstance(plan["steps"], list):
        raise ValueError("Plan steps must be a list.")

    question = plan["clarification_question"]

    if plan["requires_clarification"]:

        if not isinstance(question, str) or not question.strip():
            raise ValueError(
                "A clarification question is required."
            )

        if plan["steps"]:
            raise ValueError(
                "A plan requiring clarification cannot contain steps."
            )

    elif question is not None:
        raise ValueError(
            "clarification_question must be null when clarification "
            "is not required."
        )

    # Independent enforcement based on the original request.
    if user_request and request_is_read_only(user_request):
        plan["analysis_only"] = True

    available_tools = get_available_tools()

    for index, step in enumerate(plan["steps"], start=1):

        if not isinstance(step, dict):
            raise ValueError(
                f"Step {index} must be a JSON object."
            )

        required_step_fields = {
            "step_number",
            "description",
            "tool",
            "arguments",
            "reason",
        }

        missing_step_fields = required_step_fields - set(step.keys())

        if missing_step_fields:
            raise ValueError(
                f"Step {index} is missing fields: "
                f"{sorted(missing_step_fields)}"
            )

        if (
            not isinstance(step["step_number"], int)
            or isinstance(step["step_number"], bool)
            or step["step_number"] != index
        ):
            raise ValueError(
                f"Step {index} must have step_number {index}."
            )

        for field in ("description", "reason"):
            if not isinstance(step[field], str) or not step[field].strip():
                raise ValueError(
                    f"Step {index} {field} must be non-empty text."
                )

        if step["tool"] is not None:

            if not isinstance(step["tool"], str):
                raise ValueError(
                    f"Step {index} tool must be a tool name or null."
                )

            if step["tool"] not in available_tools:
                raise ValueError(
                    f"Step {index} recommends an unknown tool: "
                    f"{step['tool']}"
                )

        if not isinstance(step["arguments"], dict):
            raise ValueError(
                f"Step {index} arguments must be an object."
            )

        if step["tool"] is None and step["arguments"]:
            raise ValueError(
                f"Step {index} has arguments but no tool."
            )

        if step["tool"] is not None:
            validate_tool_arguments(
                step["tool"],
                step["arguments"],
                available_tools
            )

    # Reject protected writes in every analysis-only plan.
    if plan["analysis_only"]:

        for step in plan["steps"]:
            if step["tool"] in PROTECTED_TOOLS:
                raise ValueError(
                    "An analysis-only plan cannot recommend "
                    "a protected write operation."
                )

    return plan


# --------------------------------------------------
# 8. Generate a structured execution plan
# --------------------------------------------------

def create_plan(user_request):

    if not isinstance(user_request, str) or not user_request.strip():
        raise ValueError("Please provide a business request.")

    available_tools = get_available_tools()

    planner_input = {
        "user_request": user_request,
        "available_tools": available_tools,
    }

    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": PLANNER_PROMPT,
            },
            {
                "role": "user",
                "content": json.dumps(
                    planner_input,
                    indent=2
                ),
            },
        ],
        temperature=0,
        max_completion_tokens=2000,
    )

    if not response.choices:
        raise ValueError("The AI planner returned no response.")

    response_text = response.choices[0].message.content

    if not response_text:
        raise ValueError("The AI planner returned an empty response.")

    plan = extract_json(response_text)

    return validate_plan(
        plan,
        user_request=user_request
    )


# --------------------------------------------------
# 9. Display the plan
# --------------------------------------------------

def display_plan(plan):

    print("\n" + "=" * 60)
    print("NEXUS — BUSINESS WORKFLOW PLAN")
    print("=" * 60)

    print("\nObjective:")
    print(plan["objective"])

    print(
        "\nExecution mode:",
        "ANALYSIS ONLY" if plan["analysis_only"]
        else "BUSINESS WORKFLOW"
    )

    if plan["requires_clarification"]:

        print("\nClarification required:")
        print(plan["clarification_question"])

        print("\nNo execution plan has been created.")
        print("=" * 60)
        return

    print("\nPlanned steps:")

    for step in plan["steps"]:

        print(
            f"\n{step['step_number']}. "
            f"{step['description']}"
        )

        print("   Tool:", step["tool"] or "No tool required")
        print("   Reason:", step["reason"])

        if step["arguments"]:
            print(
                "   Arguments:",
                json.dumps(step["arguments"], default=str)
            )

    print("\nExpected output:")
    print(plan["expected_output"])

    print("\n" + "=" * 60)
    print("PLAN CREATED — NO BUSINESS ACTIONS EXECUTED")
    print("=" * 60)


# --------------------------------------------------
# 10. Standalone planner test
# --------------------------------------------------

if __name__ == "__main__":

    request = input(
        "\nDescribe the business workflow for Nexus to plan:\n> "
    ).strip()

    try:
        generated_plan = create_plan(request)
        display_plan(generated_plan)

    except Exception as error:
        print("\nPlanning error:", str(error))
