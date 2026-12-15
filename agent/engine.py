
import os
import json
from dotenv import load_dotenv
from openai import OpenAI

from tools.business_tools import TOOL_DEFINITIONS, execute_tool
from agent.memory import (
    initialize_memory,
    create_session,
    session_exists,
    save_message,
    get_history,
    get_sessions,
)
from agent.planner import (
    create_plan,
    display_plan,
    validate_tool_arguments,
    get_available_tools,
)
from database.approvals import (
    create_approval_request,
    review_approval_request,
    mark_approval_executed,
    claim_approval_for_execution,
    record_execution_failure,
    get_approval_request,
    initialize_approval_schema,
)
from database.workflows import (
    create_workflow,
    start_workflow,
    update_step_status,
    update_workflow_status,
    get_workflow,
    get_workflow_history,
    get_workflow_plan,
    get_next_planned_step,
    record_workflow_resume,
)


# --------------------------------------------------
# 1. Configuration
# --------------------------------------------------

load_dotenv()

api_key = os.getenv("GROQ_API_KEY")
model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

if not api_key:
    raise ValueError("GROQ_API_KEY is missing. Check your .env file.")

client = OpenAI(
    api_key=api_key,
    base_url="https://api.groq.com/openai/v1",
)

PROTECTED_TOOLS = {
    "add_customer",
    "create_task",
    "update_task_status",
}

MAX_HISTORY_MESSAGES = 40


SYSTEM_PROMPT = """
You are Nexus, an AI Business Operations Agent.

Your responsibilities:
- Understand business requests.
- Explain validated execution plans.
- Summarize actual tool results.
- Analyze retrieved business information.
- Clearly report errors and incomplete operations.

Rules:
1. Never invent business records or tool results.
2. Never claim an operation succeeded without confirmation.
3. Never claim an email, reminder, or meeting was sent unless a tool did so.
4. Never bypass human approval.
5. Respect analysis-only instructions.
6. Use only the supplied execution results when reporting completed actions.
7. Clearly distinguish completed, pending, rejected, and failed operations.
"""


# --------------------------------------------------
# 2. General helpers
# --------------------------------------------------

def get_conversation_history(session_id):
    return get_history(
        session_id,
        limit=MAX_HISTORY_MESSAGES,
    )


def save_assistant_message(session_id, content):
    save_message(
        session_id,
        {
            "role": "assistant",
            "content": content,
        },
    )


def save_tool_message(session_id, tool_name, result):
    save_message(
        session_id,
        {
            "role": "tool",
            "name": tool_name,
            "content": json.dumps(result, default=str),
        },
    )


def _decode_plan(plan_value):
    if isinstance(plan_value, dict):
        return plan_value

    if isinstance(plan_value, str):
        try:
            plan = json.loads(plan_value)
        except json.JSONDecodeError as error:
            raise ValueError(
                "The saved workflow plan contains invalid JSON."
            ) from error

        if isinstance(plan, dict):
            return plan

    raise ValueError("The saved workflow plan is missing or invalid.")


def _remaining_plan(workflow_id, plan):
    workflow = get_workflow(workflow_id)

    if not workflow:
        raise ValueError("Workflow not found.")

    planned_numbers = {
        step["step_number"]
        for step in workflow["steps"]
        if step["status"] == "planned"
    }

    remaining = dict(plan)
    remaining["steps"] = [
        step
        for step in plan.get("steps", [])
        if step.get("step_number") in planned_numbers
    ]

    return remaining


def _tool_result_succeeded(result):
    """
    Treat an explicit success=False as failure.
    Other return values are successful unless execution raised an exception.
    """
    return not (
        isinstance(result, dict)
        and result.get("success") is False
    )


def _get_tool_error(result):
    if isinstance(result, dict):
        return str(
            result.get("error")
            or result.get("message")
            or "The tool reported an unsuccessful result."
        )

    return "The tool execution failed."


# --------------------------------------------------
# 3. Workflow status management
# --------------------------------------------------

def mark_remaining_steps(
    workflow_id,
    status,
    include_tool_steps=False,
):
    workflow = get_workflow(workflow_id)

    if not workflow:
        return

    for step in workflow["steps"]:
        if step["status"] != "planned":
            continue

        if (
            not include_tool_steps
            and step["tool_name"] is not None
        ):
            continue

        update_step_status(
            step["step_id"],
            status,
        )


def finalize_workflow(workflow_id):
    workflow = get_workflow(workflow_id)

    if not workflow:
        return False

    statuses = [
        step["status"]
        for step in workflow["steps"]
    ]

    if "failed" in statuses:
        return update_workflow_status(
            workflow_id,
            "failed",
            "One or more workflow steps failed.",
        )

    if "blocked" in statuses:
        return update_workflow_status(
            workflow_id,
            "blocked",
            "One or more workflow steps were blocked.",
        )

    if "awaiting_approval" in statuses:
        return update_workflow_status(
            workflow_id,
            "awaiting_approval",
        )

    if all(status == "completed" for status in statuses):
        return update_workflow_status(
            workflow_id,
            "completed",
        )

    return update_workflow_status(
        workflow_id,
        "running",
    )


def find_next_step_for_tool(workflow_id, tool_name):
    workflow = get_workflow(workflow_id)

    if not workflow:
        return None

    for step in workflow["steps"]:
        if (
            step["tool_name"] == tool_name
            and step["status"] == "planned"
        ):
            return step

    return None


# --------------------------------------------------
# 4. Approval synchronization
# --------------------------------------------------

def sync_approval_with_workflow(
    approval_id,
    tool_name,
    tool_result,
    execution_failed=False,
    execution_rejected=False,
):
    approval = get_approval_request(approval_id)

    if not approval:
        return False

    workflow_id = approval.get("workflow_id")
    step_id = approval.get("step_id")

    if workflow_id is None or step_id is None:
        return False

    workflow = get_workflow(workflow_id)

    if not workflow:
        return False

    step = next(
        (
            item
            for item in workflow["steps"]
            if item["step_id"] == step_id
        ),
        None,
    )

    if not step or step.get("tool_name") != tool_name:
        return False

    if step.get("status") != "awaiting_approval":
        return False

    if execution_rejected:
        message = "Human reviewer rejected the protected action."

        update_step_status(
            step_id,
            "blocked",
            result=tool_result,
            error_message=message,
        )

        update_workflow_status(
            workflow_id,
            "blocked",
            message,
        )

        return True

    if execution_failed:
        error_message = _get_tool_error(tool_result)

        update_step_status(
            step_id,
            "failed",
            result=tool_result,
            error_message=error_message,
        )

        update_workflow_status(
            workflow_id,
            "failed",
            error_message,
        )

        return True

    update_step_status(
        step_id,
        "completed",
        result=tool_result,
    )

    refreshed = get_workflow(workflow_id)

    if all(
        item["status"] == "completed"
        for item in refreshed["steps"]
    ):
        update_workflow_status(
            workflow_id,
            "completed",
        )
    else:
        update_workflow_status(
            workflow_id,
            "blocked",
            "Approved action completed. Remaining steps are ready to resume.",
        )

    return True


# --------------------------------------------------
# 5. Human approval
# --------------------------------------------------

def request_human_approval(
    tool_name,
    arguments,
    workflow_id=None,
    step_id=None,
):
    print("\n" + "=" * 55)
    print("HUMAN APPROVAL REQUIRED")
    print("=" * 55)

    print("Requested action:", tool_name)
    print(json.dumps(arguments, indent=4, default=str))

    approval_id = create_approval_request(
        action_type=tool_name,
        payload=arguments,
        workflow_id=workflow_id,
        step_id=step_id,
    )

    while True:
        decision = input(
            "\nApprove this action? (yes/no): "
        ).strip().lower()

        if decision in ("yes", "y"):
            approved = review_approval_request(
                approval_id,
                "approved",
            )

            if approved:
                return {
                    "approved": True,
                    "approval_id": approval_id,
                    "message": "Approved by human reviewer.",
                }

            return {
                "approved": False,
                "approval_id": approval_id,
                "message": "Could not record approval.",
            }

        if decision in ("no", "n"):
            rejected = review_approval_request(
                approval_id,
                "rejected",
            )

            return {
                "approved": False,
                "approval_id": approval_id,
                "message": (
                    "Rejected by human reviewer."
                    if rejected
                    else "Could not record rejection."
                ),
            }

        print("Please enter yes or no.")


def execute_protected_tool(
    tool_name,
    arguments,
    approval_mode="dashboard",
    workflow_id=None,
    step_id=None,
):
    if tool_name not in PROTECTED_TOOLS:
        return {
            "success": False,
            "status": "blocked",
            "message": "Tool is not in the protected allowlist.",
        }

    if approval_mode == "dashboard":
        approval_id = create_approval_request(
            action_type=tool_name,
            payload=arguments,
            workflow_id=workflow_id,
            step_id=step_id,
        )

        return {
            "success": False,
            "status": "pending_approval",
            "approval_id": approval_id,
            "message": "Awaiting approval in the Nexus dashboard.",
        }

    approval = request_human_approval(
        tool_name,
        arguments,
        workflow_id,
        step_id,
    )

    if not approval["approved"]:
        return {
            "success": False,
            "status": "rejected",
            "approval_id": approval["approval_id"],
            "message": approval["message"],
        }

    approval_id = approval["approval_id"]

    if not claim_approval_for_execution(approval_id):
        return {
            "success": False,
            "status": "not_executed",
            "approval_id": approval_id,
            "message": "Approval could not be claimed for execution.",
        }

    try:
        result = execute_tool(tool_name, arguments)

        if not _tool_result_succeeded(result):
            record_execution_failure(
                approval_id,
                _get_tool_error(result),
            )

            return {
                "success": False,
                "status": "execution_failed",
                "approval_id": approval_id,
                "tool_result": result,
                "error": _get_tool_error(result),
            }

        if not mark_approval_executed(approval_id):
            return {
                "success": False,
                "status": "execution_recording_failed",
                "approval_id": approval_id,
                "tool_result": result,
            }

        return {
            "success": True,
            "status": "executed",
            "approval_id": approval_id,
            "tool_result": result,
        }

    except Exception as error:
        record_execution_failure(
            approval_id,
            str(error),
        )

        return {
            "success": False,
            "status": "execution_failed",
            "approval_id": approval_id,
            "error": str(error),
        }


# --------------------------------------------------
# 6. Final response generation
# --------------------------------------------------

def generate_final_response(
    user_request,
    plan,
    execution_results,
    workflow_status,
):
    prompt = {
        "original_user_request": user_request,
        "validated_plan": plan,
        "actual_execution_results": execution_results,
        "workflow_status": workflow_status,
        "instructions": [
            "Summarize the actual results.",
            "Do not claim unsuccessful actions succeeded.",
            "Clearly mention actions awaiting approval.",
            "Clearly mention blocked or failed steps.",
            "Do not invent database records or results.",
            "Keep the response concise and understandable.",
        ],
    }

    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": json.dumps(prompt, indent=2, default=str),
            },
        ],
        temperature=0.2,
        max_completion_tokens=1200,
    )

    if not response.choices:
        return "Workflow processing finished. Please review Workflow History."

    return (
        response.choices[0].message.content
        or "Workflow processing finished. Please review Workflow History."
    )


# --------------------------------------------------
# 7. Deterministic workflow execution
# --------------------------------------------------

def _execute_workflow_plan(
    workflow_id,
    session_id,
    plan,
    approval_mode="dashboard",
    is_resume=False,
    user_request=None,
):
    workflow = get_workflow(workflow_id)

    if not workflow:
        raise ValueError("Workflow not found.")

    active_plan = (
        _remaining_plan(workflow_id, plan)
        if is_resume
        else plan
    )

    if not active_plan.get("steps"):
        finalize_workflow(workflow_id)

        return {
            "success": True,
            "status": "completed",
            "workflow_id": workflow_id,
            "message": "All workflow steps are completed.",
        }

    execution_results = []

    # Python executes the validated steps in order.
    # The language model does not decide whether a planned tool runs.
    for planned_step in active_plan["steps"]:
        refreshed = get_workflow(workflow_id)

        current_step = next(
            (
                step
                for step in refreshed["steps"]
                if step["step_number"] == planned_step["step_number"]
            ),
            None,
        )

        if not current_step:
            raise ValueError(
                f"Workflow step {planned_step['step_number']} was not found."
            )

        if current_step["status"] != "planned":
            continue

        tool_name = planned_step.get("tool")
        arguments = planned_step.get("arguments", {})

        if not isinstance(arguments, dict):
            raise ValueError("Planned tool arguments must be an object.")

        if tool_name is None:
            result = {
                "success": True,
                "status": "completed",
                "message": planned_step["description"],
            }

            update_step_status(
                current_step["step_id"],
                "completed",
                result=result,
            )

            execution_results.append({
                "step_number": planned_step["step_number"],
                "description": planned_step["description"],
                "result": result,
            })

            continue

        available_tools = get_available_tools()

        if tool_name not in available_tools:
            raise ValueError(
                f"Tool '{tool_name}' is not registered."
            )

        validate_tool_arguments(
            tool_name,
            arguments,
            available_tools,
        )

        saved_arguments = json.loads(
            current_step["arguments_json"] or "{}"
        )

        if arguments != saved_arguments:
            raise ValueError(
                "Planned arguments do not match the saved workflow step."
            )

        if (
            active_plan.get("analysis_only")
            and tool_name in PROTECTED_TOOLS
        ):
            error_message = (
                "Protected write operations are not permitted "
                "in an analysis-only workflow."
            )

            result = {
                "success": False,
                "status": "blocked",
                "error": error_message,
            }

            update_step_status(
                current_step["step_id"],
                "blocked",
                result=result,
                error_message=error_message,
            )

            update_workflow_status(
                workflow_id,
                "blocked",
                error_message,
            )

            return {
                "success": False,
                "status": "blocked",
                "workflow_id": workflow_id,
                "message": error_message,
            }

        update_step_status(
            current_step["step_id"],
            "running",
        )

        try:
            if tool_name in PROTECTED_TOOLS:
                result = execute_protected_tool(
                    tool_name,
                    arguments,
                    approval_mode=approval_mode,
                    workflow_id=workflow_id,
                    step_id=current_step["step_id"],
                )

                if result.get("status") == "pending_approval":
                    update_step_status(
                        current_step["step_id"],
                        "awaiting_approval",
                        result={
                            "approval_id": result["approval_id"],
                            "tool_name": tool_name,
                        },
                    )

                    update_workflow_status(
                        workflow_id,
                        "awaiting_approval",
                    )

                    save_tool_message(
                        session_id,
                        tool_name,
                        result,
                    )

                    message = (
                        "The workflow is paused. "
                        f"Approval #{result['approval_id']} is awaiting "
                        "your decision in the Nexus dashboard."
                    )

                    save_assistant_message(session_id, message)

                    return {
                        "success": True,
                        "status": "awaiting_approval",
                        "workflow_id": workflow_id,
                        "approval_id": result["approval_id"],
                        "message": message,
                    }

                if result.get("status") == "rejected":
                    error_message = "The protected action was rejected."

                    update_step_status(
                        current_step["step_id"],
                        "blocked",
                        result=result,
                        error_message=error_message,
                    )

                    update_workflow_status(
                        workflow_id,
                        "blocked",
                        error_message,
                    )

                    save_tool_message(session_id, tool_name, result)

                    return {
                        "success": False,
                        "status": "blocked",
                        "workflow_id": workflow_id,
                        "message": error_message,
                    }

                if result.get("status") != "executed":
                    error_message = _get_tool_error(result)

                    update_step_status(
                        current_step["step_id"],
                        "failed",
                        result=result,
                        error_message=error_message,
                    )

                    update_workflow_status(
                        workflow_id,
                        "failed",
                        error_message,
                    )

                    save_tool_message(session_id, tool_name, result)

                    return {
                        "success": False,
                        "status": "failed",
                        "workflow_id": workflow_id,
                        "message": error_message,
                    }

                actual_result = result.get("tool_result")

            else:
                actual_result = execute_tool(
                    tool_name,
                    arguments,
                )

                result = {
                    "success": _tool_result_succeeded(actual_result),
                    "status": (
                        "executed"
                        if _tool_result_succeeded(actual_result)
                        else "execution_failed"
                    ),
                    "tool_result": actual_result,
                }

            if not _tool_result_succeeded(actual_result):
                error_message = _get_tool_error(actual_result)

                update_step_status(
                    current_step["step_id"],
                    "failed",
                    result=result,
                    error_message=error_message,
                )

                update_workflow_status(
                    workflow_id,
                    "failed",
                    error_message,
                )

                save_tool_message(session_id, tool_name, result)

                return {
                    "success": False,
                    "status": "failed",
                    "workflow_id": workflow_id,
                    "message": error_message,
                }

            update_step_status(
                current_step["step_id"],
                "completed",
                result=result,
            )

            save_tool_message(
                session_id,
                tool_name,
                result,
            )

            execution_results.append({
                "step_number": planned_step["step_number"],
                "description": planned_step["description"],
                "tool": tool_name,
                "arguments": arguments,
                "result": actual_result,
            })

        except Exception as error:
            error_result = {
                "success": False,
                "status": "execution_error",
                "error": str(error),
            }

            update_step_status(
                current_step["step_id"],
                "failed",
                result=error_result,
                error_message=str(error),
            )

            update_workflow_status(
                workflow_id,
                "failed",
                str(error),
            )

            save_tool_message(
                session_id,
                tool_name,
                error_result,
            )

            return {
                "success": False,
                "status": "failed",
                "workflow_id": workflow_id,
                "message": str(error),
            }

    finalize_workflow(workflow_id)

    final_workflow = get_workflow(workflow_id)
    workflow_status = final_workflow["status"]

    original_request = (
        user_request
        or final_workflow.get("user_request")
        or "Complete the planned business workflow."
    )

    final_response = generate_final_response(
        original_request,
        active_plan,
        execution_results,
        workflow_status,
    )

    save_assistant_message(
        session_id,
        final_response,
    )

    return {
        "success": workflow_status == "completed",
        "status": workflow_status,
        "workflow_id": workflow_id,
        "message": final_response,
        "execution_results": execution_results,
    }


# --------------------------------------------------
# 8. Workflow resumption
# --------------------------------------------------

def resume_workflow(workflow_id):
    workflow = get_workflow(workflow_id)

    if not workflow:
        return {
            "success": False,
            "status": "not_found",
            "message": "Workflow not found.",
        }

    if workflow.get("status") == "completed":
        return {
            "success": True,
            "status": "completed",
            "workflow_id": workflow_id,
            "message": "Workflow is already completed.",
        }

    if workflow.get("status") not in (
        "awaiting_approval",
        "blocked",
    ):
        return {
            "success": False,
            "status": workflow.get("status"),
            "message": "Workflow is not in a resumable state.",
        }

    for step in workflow["steps"]:
        if step["status"] in (
            "failed",
            "blocked",
            "awaiting_approval",
            "running",
        ):
            return {
                "success": False,
                "status": workflow.get("status"),
                "message": (
                    "Workflow cannot resume because a step is failed, "
                    "blocked, running, or awaiting approval."
                ),
            }

    try:
        saved_plan = _decode_plan(
            get_workflow_plan(workflow_id)
        )
    except Exception as error:
        update_workflow_status(
            workflow_id,
            "failed",
            f"Could not load saved plan: {error}",
        )

        return {
            "success": False,
            "status": "failed",
            "message": str(error),
        }

    session_id = workflow.get("session_id")

    if not session_id or not session_exists(session_id):
        update_workflow_status(
            workflow_id,
            "failed",
            "The workflow conversation session is unavailable.",
        )

        return {
            "success": False,
            "status": "failed",
            "message": "The conversation session is unavailable.",
        }

    if not get_next_planned_step(workflow_id):
        finalize_workflow(workflow_id)

        refreshed = get_workflow(workflow_id)

        return {
            "success": refreshed["status"] == "completed",
            "status": refreshed["status"],
            "workflow_id": workflow_id,
            "message": "No remaining planned steps were found.",
        }

    if not record_workflow_resume(workflow_id):
        refreshed = get_workflow(workflow_id)

        return {
            "success": False,
            "status": refreshed.get("status"),
            "message": "Workflow could not be safely claimed for resumption.",
        }

    try:
        return _execute_workflow_plan(
            workflow_id=workflow_id,
            session_id=session_id,
            plan=saved_plan,
            approval_mode="dashboard",
            is_resume=True,
            user_request=workflow.get("user_request"),
        )

    except Exception as error:
        update_workflow_status(
            workflow_id,
            "failed",
            str(error),
        )

        return {
            "success": False,
            "status": "failed",
            "workflow_id": workflow_id,
            "message": f"Workflow resumption failed: {error}",
        }


# --------------------------------------------------
# 9. Approve and execute a pending approval
# --------------------------------------------------

def approve_and_execute_approval(approval_id):
    approval = get_approval_request(approval_id)

    if not approval:
        return {
            "success": False,
            "message": "Approval request not found.",
        }

    if approval["status"] != "pending":
        return {
            "success": False,
            "message": "This request is no longer pending.",
        }

    tool_name = approval["action_type"]

    if tool_name not in PROTECTED_TOOLS:
        return {
            "success": False,
            "message": "This action is not in the protected tool allowlist.",
        }

    try:
        arguments = json.loads(approval["payload_json"])
    except (json.JSONDecodeError, TypeError):
        return {
            "success": False,
            "message": "Approval payload contains invalid JSON.",
        }

    if not isinstance(arguments, dict):
        return {
            "success": False,
            "message": "Approval arguments must be a JSON object.",
        }

    try:
        validate_tool_arguments(
            tool_name,
            arguments,
            get_available_tools(),
        )
    except Exception as error:
        return {
            "success": False,
            "message": f"Approval arguments failed validation: {error}",
        }

    if not review_approval_request(approval_id, "approved"):
        return {
            "success": False,
            "message": "Could not record approval. It may already be reviewed.",
        }

    if not claim_approval_for_execution(approval_id):
        error_result = {
            "error": "Approval could not be claimed for execution."
        }

        sync_approval_with_workflow(
            approval_id,
            tool_name,
            error_result,
            execution_failed=True,
        )

        return {
            "success": False,
            "message": error_result["error"],
        }

    try:
        result = execute_tool(
            tool_name,
            arguments,
        )

        if not _tool_result_succeeded(result):
            error_message = _get_tool_error(result)

            record_execution_failure(
                approval_id,
                error_message,
            )

            sync_approval_with_workflow(
                approval_id,
                tool_name,
                {
                    "error": error_message,
                    "tool_result": result,
                },
                execution_failed=True,
            )

            return {
                "success": False,
                "status": "execution_failed",
                "approval_id": approval_id,
                "message": error_message,
                "tool_result": result,
            }

        if not mark_approval_executed(approval_id):
            error_message = (
                "The action returned, but its execution status "
                "could not be saved."
            )

            sync_approval_with_workflow(
                approval_id,
                tool_name,
                {
                    "error": error_message,
                    "tool_result": result,
                },
                execution_failed=True,
            )

            return {
                "success": False,
                "message": error_message,
                "tool_result": result,
            }

        linked = sync_approval_with_workflow(
            approval_id,
            tool_name,
            result,
        )

        response = {
            "success": True,
            "status": "executed",
            "approval_id": approval_id,
            "tool_result": result,
        }

        if linked and approval.get("workflow_id") is not None:
            resume_result = resume_workflow(
                approval["workflow_id"]
            )

            response["workflow_resume"] = resume_result
            response["workflow_status"] = resume_result.get("status")

            if not resume_result.get("success"):
                response["success"] = False
                response["message"] = (
                    "The approved action executed successfully, "
                    "but workflow resumption did not complete: "
                    + resume_result.get("message", "Unknown error.")
                )

        return response

    except Exception as error:
        record_execution_failure(
            approval_id,
            str(error),
        )

        sync_approval_with_workflow(
            approval_id,
            tool_name,
            {"error": str(error)},
            execution_failed=True,
        )

        return {
            "success": False,
            "status": "execution_failed",
            "approval_id": approval_id,
            "message": str(error),
        }


# --------------------------------------------------
# 10. Reject a pending approval
# --------------------------------------------------

def reject_approval(approval_id):
    approval = get_approval_request(approval_id)

    if not approval or approval["status"] != "pending":
        return False

    rejected = review_approval_request(
        approval_id,
        "rejected",
    )

    if not rejected:
        return False

    sync_approval_with_workflow(
        approval_id,
        approval["action_type"],
        {
            "status": "rejected",
            "approval_id": approval_id,
        },
        execution_rejected=True,
    )

    return True


# --------------------------------------------------
# 11. Conversation helpers
# --------------------------------------------------

def show_saved_conversations():
    sessions = get_sessions()

    if not sessions:
        print("\nNo saved conversations found.")
        return

    print("\nSAVED CONVERSATIONS")
    print("-" * 50)

    for session in sessions:
        print("Session ID:", session["session_id"])
        print("Title:", session["title"])
        print("Updated:", session["updated_at"])
        print("-" * 50)


def start_new_conversation():
    session_id = create_session()

    print("\nNew Nexus conversation started.")
    print("Session ID:", session_id)

    return session_id


# --------------------------------------------------
# 12. Start a new workflow
# --------------------------------------------------

def run_agent(
    user_message,
    session_id,
    approval_mode="terminal",
):
    if not session_exists(session_id):
        raise ValueError("Conversation session does not exist.")

    if not isinstance(user_message, str) or not user_message.strip():
        raise ValueError("Please provide a valid message.")

    if approval_mode not in ("terminal", "dashboard"):
        raise ValueError("Invalid approval mode.")

    save_message(
        session_id,
        {
            "role": "user",
            "content": user_message,
        },
    )

    workflow_id = None

    try:
        plan = create_plan(user_message)

        if approval_mode == "terminal":
            display_plan(plan)

        if plan["requires_clarification"]:
            clarification = (
                "I need one clarification before proceeding:\n\n"
                + plan["clarification_question"]
            )

            save_assistant_message(session_id, clarification)

            return clarification

        workflow_id = create_workflow(
            session_id=session_id,
            user_request=user_message,
            objective=plan["objective"],
            plan=plan,
        )

        if not start_workflow(workflow_id):
            raise RuntimeError("Could not start workflow execution.")

        result = _execute_workflow_plan(
            workflow_id=workflow_id,
            session_id=session_id,
            plan=plan,
            approval_mode=approval_mode,
            is_resume=False,
            user_request=user_message,
        )

        return result.get(
            "message",
            "Workflow processing finished.",
        )

    except Exception as error:
        if workflow_id is not None:
            update_workflow_status(
                workflow_id,
                "failed",
                str(error),
            )

        raise


# --------------------------------------------------
# 13. Terminal chat interface
# --------------------------------------------------

def chat(session_id):
    print("\nNEXUS AI BUSINESS OPERATIONS AGENT")
    print("=" * 50)

    print("Commands:")
    print("  new             - Start a new conversation")
    print("  sessions        - Show saved conversations")
    print("  resume <ID>     - Resume an old conversation")
    print("  exit            - Exit Nexus")

    print("=" * 50)

    while True:
        user_input = input("\nYou: ").strip()

        if not user_input:
            continue

        command = user_input.lower()

        if command == "exit":
            print("\nNexus session closed.")
            break

        if command == "new":
            session_id = start_new_conversation()
            continue

        if command == "sessions":
            show_saved_conversations()
            continue

        if command.startswith("resume "):
            requested_id = user_input[7:].strip()

            if session_exists(requested_id):
                session_id = requested_id
                print("\nResumed conversation:", session_id)
            else:
                print("\nConversation session not found.")

            continue

        try:
            response = run_agent(
                user_input,
                session_id,
                approval_mode="terminal",
            )

            print("\nNexus:", response)

        except Exception as error:
            print("\nAgent error:", str(error))


def main():
    initialize_memory()
    initialize_approval_schema()

    print("\nInitializing Nexus...")

    session_id = start_new_conversation()
    chat(session_id)


if __name__ == "__main__":
    main()
