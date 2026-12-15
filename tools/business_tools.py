
from database.operations import (
    add_customer,
    get_customers,
    create_task,
    get_tasks,
    update_task_status
)


# Tools exposed to the AI model.
# The model can select these tools, but Python controls execution.

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "add_customer",
            "description": "Add a new business customer to Nexus.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Customer's full name or business name."
                    },
                    "email": {
                        "type": "string",
                        "description": "Customer's email address."
                    },
                    "company": {
                        "type": "string",
                        "description": "Customer's company."
                    },
                    "phone": {
                        "type": "string",
                        "description": "Customer's phone number."
                    }
                },
                "required": ["name"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_customers",
            "description": "Retrieve all registered business customers.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_task",
            "description": "Create a business task or customer follow-up.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "Short task title."
                    },
                    "description": {
                        "type": "string",
                        "description": "Details about the task."
                    },
                    "customer_id": {
                        "type": "integer",
                        "description": "Existing customer ID, if applicable."
                    },
                    "due_date": {
                        "type": "string",
                        "description": "Due date in YYYY-MM-DD format."
                    }
                },
                "required": ["title"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_tasks",
            "description": "Retrieve business tasks, optionally filtered by status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "enum": ["pending", "in_progress", "completed"]
                    }
                },
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_task_status",
            "description": "Change the status of an existing task.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {
                        "type": "integer"
                    },
                    "new_status": {
                        "type": "string",
                        "enum": ["pending", "in_progress", "completed"]
                    }
                },
                "required": ["task_id", "new_status"],
                "additionalProperties": False
            }
        }
    }
]


def execute_tool(tool_name, arguments):
    """Validate and execute an approved registered tool."""

    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    tool_functions = {
        "add_customer": add_customer,
        "get_customers": get_customers,
        "create_task": create_task,
        "get_tasks": get_tasks,
        "update_task_status": update_task_status
    }

    function = tool_functions.get(tool_name)

    if function is None:
        raise ValueError(f"Tool is not permitted: {tool_name}")

    return function(**arguments)
