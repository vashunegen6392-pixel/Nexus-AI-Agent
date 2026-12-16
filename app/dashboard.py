
import json
import os
import streamlit as st
import pandas as pd

from database.db import initialize_database, get_connection
from database.operations import (
    get_customers,
    get_tasks,
    get_activity_logs,
)
from database.approvals import (
    initialize_approval_schema,
    get_pending_approvals,
)
from database.workflows import (
    get_workflow,
    get_workflow_history,
)

from agent.memory import (
    initialize_memory,
    create_session,
    get_sessions,
    get_history,
)

from agent.engine import (
    run_agent,
    approve_and_execute_approval,
    reject_approval,
)


# --------------------------------------------------
# 1. Page configuration and initialization
# --------------------------------------------------

st.set_page_config(
    page_title="Nexus | AI Business Operations",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def initialize_nexus():
    initialize_database()
    initialize_memory()
    initialize_approval_schema()
    return True


initialize_nexus()


# --------------------------------------------------
# 2. Premium dark visual styling
# --------------------------------------------------

st.markdown(
    """
    <style>
    .stApp {
        background-color: #0B1120;
        color: #E5EAF3;
    }

    [data-testid="stSidebar"] {
        background-color: #101A2B;
        border-right: 1px solid #24334A;
    }

    [data-testid="stSidebar"] h1 {
        color: #F0F6FF;
    }

    h1, h2, h3 {
        color: #F0F6FF !important;
    }

    p, label {
        color: #B8C5D8;
    }

    [data-testid="stMetric"] {
        background: #152238;
        border: 1px solid #263A55;
        padding: 18px;
        border-radius: 12px;
    }

    [data-testid="stMetricValue"] {
        color: #73B7FF;
    }

    [data-testid="stChatMessage"] {
        background-color: #152238;
        border: 1px solid #263A55;
        border-radius: 14px;
        padding: 12px;
    }

    .nexus-card {
        background: #152238;
        border: 1px solid #263A55;
        border-radius: 14px;
        padding: 16px;
        margin-bottom: 12px;
    }

    .nexus-muted {
        color: #91A3BB;
        font-size: 13px;
    }

    .nexus-title {
        color: #75B9FF;
        font-weight: 700;
        font-size: 20px;
    }

    div.stButton > button {
        border-radius: 9px;
        border: 1px solid #345579;
        background-color: #1B3555;
        color: #EAF4FF;
    }

    div.stButton > button:hover {
        border-color: #64AEFF;
        color: white;
    }

    [data-testid="stDataFrame"] {
        border: 1px solid #263A55;
        border-radius: 10px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------
# 3. Database data helpers
# --------------------------------------------------

def get_all_approvals():

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT *
            FROM approval_requests
            ORDER BY created_at DESC
            """
        )

        return [
            dict(row)
            for row in cursor.fetchall()
        ]

    finally:
        connection.close()


def get_tool_activity(session_id):

    history = get_history(session_id, limit=40)

    activities = []

    for message in history:

        if message.get("role") == "tool":

            activities.append({
                "tool": message.get("name", "Unknown tool"),
                "result": message.get("content", "")
            })

    return activities


# --------------------------------------------------
# 4. Sidebar navigation
# --------------------------------------------------

st.sidebar.markdown(
    """
    <div style="padding: 8px 0 22px 0;">
        <div style="font-size:27px;font-weight:800;color:#F0F6FF;">
            🤖 Nexus
        </div>
        <div style="font-size:13px;color:#91A3BB;">
            AI Business Operations
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

page = st.sidebar.radio(
    "WORKSPACE",
    [
        "Overview",
        "AI Workspace",
        "Customers",
        "Tasks",
        "Approvals",
        "Workflow History",
        "Activity Logs",
    ],
)

st.sidebar.divider()

st.sidebar.markdown(
    """
    <div style="font-size:12px;color:#91A3BB;">
        LOCAL MVP · SQLITE DATABASE<br><br>
        Nexus AI Business Operations Agent
    </div>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------
# 5. Load business records
# --------------------------------------------------

customers = get_customers()
tasks = get_tasks()
activities = get_activity_logs(limit=50)
approvals = get_all_approvals()
pending_approvals = get_pending_approvals()


# --------------------------------------------------
# 6. Overview
# --------------------------------------------------

if page == "Overview":

    st.title("Business Overview")

    st.caption(
        "Your business operations at a glance."
    )

    pending_tasks = sum(
        1 for task in tasks
        if task["status"] == "pending"
    )

    in_progress_tasks = sum(
        1 for task in tasks
        if task["status"] == "in_progress"
    )

    completed_tasks = sum(
        1 for task in tasks
        if task["status"] == "completed"
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Customers", len(customers))
    col2.metric("Total Tasks", len(tasks))
    col3.metric("Pending Tasks", pending_tasks)
    col4.metric("Pending Approvals", len(pending_approvals))

    st.divider()

    left, right = st.columns(2)

    with left:

        st.subheader("Task Status")

        status_df = pd.DataFrame({
            "Status": ["Pending", "In Progress", "Completed"],
            "Count": [
                pending_tasks,
                in_progress_tasks,
                completed_tasks
            ]
        })

        st.bar_chart(
            status_df.set_index("Status")
        )

    with right:

        st.subheader("Recent Tasks")

        if tasks:

            task_df = pd.DataFrame(tasks)

            columns = [
                c for c in [
                    "task_id",
                    "title",
                    "customer_name",
                    "status",
                    "due_date"
                ]
                if c in task_df.columns
            ]

            st.dataframe(
                task_df[columns].head(5),
                use_container_width=True,
                hide_index=True,
            )

        else:

            st.info("No tasks available.")

    st.subheader("Recent Activity")

    if activities:

        st.dataframe(
            pd.DataFrame(activities).head(10),
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.info("No activity available.")


# --------------------------------------------------
# 7. AI Workspace — Three-panel layout
# --------------------------------------------------

elif page == "AI Workspace":

    st.title("Nexus AI Workspace")

    st.caption(
        "Your AI business operations assistant."
    )

    if "active_session_id" not in st.session_state:

        st.session_state.active_session_id = create_session()

    sessions = get_sessions()

    session_ids = [
        item["session_id"]
        for item in sessions
    ]

    active_id = st.session_state.active_session_id

    if active_id not in session_ids:

        st.session_state.active_session_id = create_session()
        active_id = st.session_state.active_session_id

    left, center, right = st.columns(
        [0.75, 2.0, 0.9],
        gap="medium"
    )

    # LEFT PANEL — Conversation history

    with left:

        st.markdown("### Conversations")

        if st.button(
            "+ New chat",
            use_container_width=True
        ):

            st.session_state.active_session_id = create_session()
            st.rerun()

        for index, session in enumerate(sessions):

            session_id = session["session_id"]

            if st.button(
                f"Chat {index + 1}",
                key=f"session_{session_id}",
                use_container_width=True,
            ):

                st.session_state.active_session_id = session_id
                st.rerun()

        st.divider()

        st.markdown("### Agent")

        st.success("Groq connection configured")

        st.caption(
            "Model: " + str(
                os.getenv(
                    "GROQ_MODEL",
                    "openai/gpt-oss-120b"
                )
            )
        )

    # CENTER PANEL — Chat

    with center:

        st.markdown("### Conversation")

        st.caption(
            "Ask Nexus to analyze records or perform business operations."
        )

        active_id = st.session_state.active_session_id

        history = get_history(
            active_id,
            limit=40
        )

        chat_container = st.container(
            height=480,
            border=True
        )

        with chat_container:

            if not history:

                st.markdown(
                    """
                    <div style="text-align:center;padding:55px 10px;">
                        <div style="font-size:42px;">🤖</div>
                        <h3>Welcome to Nexus</h3>
                        <p style="color:#91A3BB;">
                            Your AI-powered business operations assistant.
                        </p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            for message in history:

                role = message.get("role")

                if role not in ("user", "assistant"):
                    continue

                content = message.get("content")

                if not content:
                    continue

                with st.chat_message(
                    role,
                    avatar="🤖" if role == "assistant" else "👤"
                ):

                    st.markdown(content)

        prompt = st.chat_input(
            "Message Nexus...",
            key="nexus_chat_input"
        )

        if prompt:

            try:

                with st.spinner("Nexus is thinking..."):

                    run_agent(
                        prompt,
                        active_id,
                        approval_mode="dashboard"
                    )

                st.rerun()

            except Exception as error:

                st.error(
                    f"Agent error: {error}"
                )

    # RIGHT PANEL — Agent activity and approvals

    with right:

        st.markdown("### Agent Activity")

        active_id = st.session_state.active_session_id

        tool_activities = get_tool_activity(active_id)

        if tool_activities:

            for activity in reversed(tool_activities[-8:]):

                st.markdown(
                    f"""
                    <div class="nexus-card">
                        <div style="color:#75B9FF;font-weight:700;">
                            {activity["tool"]}
                        </div>
                        <div class="nexus-muted">
                            Tool execution recorded
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        else:

            st.info("No tool activity yet.")

        st.divider()

        st.markdown("### Pending Approvals")

        current_pending = get_pending_approvals()

        if current_pending:

            for approval in current_pending:

                approval_id = approval["approval_id"]

                st.markdown(
                    f"""
                    <div class="nexus-card">
                        <div style="font-weight:700;">
                            Approval #{approval_id}
                        </div>
                        <div style="color:#75B9FF;">
                            {approval["action_type"]}
                        </div>
                        <div class="nexus-muted">
                            Awaiting your decision
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                col_a, col_b = st.columns(2)

                with col_a:

                    if st.button(
                        "Approve",
                        key=f"workspace_approve_{approval_id}",
                        use_container_width=True,
                    ):

                        result = approve_and_execute_approval(
                            approval_id
                        )

                        if result["success"]:
                            st.success("Action executed successfully.")
                        else:
                            st.error(
                                result.get(
                                    "message",
                                    "Execution failed."
                                )
                            )

                        st.rerun()

                with col_b:

                    if st.button(
                        "Reject",
                        key=f"workspace_reject_{approval_id}",
                        use_container_width=True,
                    ):

                        rejected = reject_approval(approval_id)

                        if rejected:
                            st.warning("Request rejected.")
                        else:
                            st.error("Could not reject this request.")

                        st.rerun()

        else:

            st.success("No pending approvals.")


# --------------------------------------------------
# 8. Customers
# --------------------------------------------------

elif page == "Customers":

    st.title("Customer Management")

    st.caption("Registered business customers.")

    if customers:

        st.metric("Total Customers", len(customers))

        st.dataframe(
            pd.DataFrame(customers),
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.info("No customers registered yet.")


# --------------------------------------------------
# 9. Tasks
# --------------------------------------------------

elif page == "Tasks":

    st.title("Task Management")

    st.caption("Track business tasks and progress.")

    if tasks:

        task_df = pd.DataFrame(tasks)

        selected_status = st.selectbox(
            "Filter by status",
            ["All", "pending", "in_progress", "completed"]
        )

        if selected_status != "All":

            task_df = task_df[
                task_df["status"] == selected_status
            ]

        st.dataframe(
            task_df,
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.info("No tasks available.")


# --------------------------------------------------
# 10. Approvals
# --------------------------------------------------

elif page == "Approvals":

    st.title("Human Approval Center")

    st.caption(
        "Review and control AI-requested business operations."
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("Awaiting Review", len(pending_approvals))

    col2.metric(
        "Rejected",
        sum(1 for a in approvals if a["status"] == "rejected")
    )

    col3.metric(
        "Executed",
        sum(1 for a in approvals if a["status"] == "executed")
    )

    st.divider()

    st.subheader("Requests Awaiting Review")

    if pending_approvals:

        for approval in pending_approvals:

            approval_id = approval["approval_id"]

            with st.container(border=True):

                st.markdown(
                    f"**Approval #{approval_id} — {approval['action_type']}**"
                )

                try:
                    payload = json.loads(approval["payload_json"])
                    st.json(payload)
                except (ValueError, TypeError):
                    st.text(approval["payload_json"])

                col_a, col_b = st.columns(2)

                with col_a:

                    if st.button(
                        "Approve and execute",
                        key=f"approve_{approval_id}",
                        use_container_width=True,
                    ):

                        result = approve_and_execute_approval(
                            approval_id
                        )

                        if result["success"]:
                            st.success("Approved and executed.")
                        else:
                            st.error(
                                result.get(
                                    "message",
                                    "Execution failed."
                                )
                            )

                        st.rerun()

                with col_b:

                    if st.button(
                        "Reject request",
                        key=f"reject_{approval_id}",
                        use_container_width=True,
                    ):

                        rejected = reject_approval(approval_id)

                        if rejected:
                            st.warning("Request rejected.")
                        else:
                            st.error("Could not reject request.")

                        st.rerun()

    else:

        st.success("No pending approval requests.")

    st.divider()

    st.subheader("Approval History")

    if approvals:

        st.dataframe(
            pd.DataFrame(approvals),
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.info("No approval history available.")


# --------------------------------------------------
# 11. Workflow History
# --------------------------------------------------

elif page == "Workflow History":

    st.title("Workflow History")

    st.caption(
        "Monitor Nexus workflows, execution progress, and individual steps."
    )

    try:

        workflows = get_workflow_history(limit=100)

    except Exception as error:

        workflows = []
        st.error(f"Could not load workflow history: {error}")

    if workflows:

        completed_count = sum(
            1 for item in workflows
            if item.get("status") == "completed"
        )

        running_count = sum(
            1 for item in workflows
            if item.get("status") == "running"
        )

        attention_count = sum(
            1 for item in workflows
            if item.get("status") in (
                "failed",
                "blocked",
                "awaiting_approval"
            )
        )

        metric1, metric2, metric3, metric4 = st.columns(4)

        metric1.metric("Total Workflows", len(workflows))
        metric2.metric("Completed", completed_count)
        metric3.metric("Running", running_count)
        metric4.metric("Needs Attention", attention_count)

        st.divider()

        st.subheader("Recent Workflows")

        workflow_rows = []

        for item in workflows:

            workflow_rows.append({
                "Workflow ID": item.get("workflow_id"),
                "Objective": item.get("objective"),
                "Status": item.get("status"),
                "Created": item.get("created_at"),
                "Started": item.get("started_at"),
                "Completed": item.get("completed_at"),
            })

        st.dataframe(
            pd.DataFrame(workflow_rows),
            use_container_width=True,
            hide_index=True,
        )

        st.divider()

        st.subheader("Workflow Details")

        workflow_ids = [
            item.get("workflow_id")
            for item in workflows
        ]

        # Format labels separately instead of using a multiline f-string.
        def format_workflow_label(workflow_id):

            workflow_status = next(
                (
                    item.get("status", "unknown")
                    for item in workflows
                    if item.get("workflow_id") == workflow_id
                ),
                "unknown",
            )

            return f"Workflow #{workflow_id} - {workflow_status}"

        selected_workflow_id = st.selectbox(
            "Select a workflow",
            workflow_ids,
            format_func=format_workflow_label,
        )

        selected_workflow = get_workflow(
            selected_workflow_id
        )

        if selected_workflow:

            status = selected_workflow.get(
                "status",
                "unknown"
            )

            st.markdown(
                f"### Workflow #{selected_workflow.get('workflow_id')} "
                f"— {status.replace('_', ' ').title()}"
            )

            detail_col1, detail_col2 = st.columns(2)

            with detail_col1:

                st.markdown("**Original request**")

                st.write(
                    selected_workflow.get("user_request")
                    or "Not available"
                )

                st.markdown("**Objective**")

                st.write(
                    selected_workflow.get("objective")
                    or "Not available"
                )

            with detail_col2:

                st.markdown("**Session ID**")

                st.code(
                    str(
                        selected_workflow.get("session_id")
                        or "Not available"
                    )
                )

                st.markdown("**Created**")

                st.write(
                    selected_workflow.get("created_at")
                    or "Not available"
                )

                st.markdown("**Started**")

                st.write(
                    selected_workflow.get("started_at")
                    or "Not started"
                )

                st.markdown("**Completed**")

                st.write(
                    selected_workflow.get("completed_at")
                    or "Not completed"
                )

            if selected_workflow.get("error_message"):

                st.error(
                    selected_workflow["error_message"]
                )

            st.markdown("#### Execution Steps")

            steps = selected_workflow.get("steps", [])

            if steps:

                for step in steps:

                    step_status = step.get(
                        "status",
                        "unknown"
                    )

                    step_title = (
                        f"Step {step.get('step_number', '?')}: "
                        f"{step.get('description', 'Untitled step')} — "
                        f"{step_status.replace('_', ' ').title()}"
                    )

                    with st.expander(
                        step_title,
                        expanded=step_status in (
                            "failed",
                            "blocked",
                            "awaiting_approval"
                        )
                    ):

                        st.write(
                            "**Tool:**",
                            step.get("tool_name") or "No tool required"
                        )

                        st.write(
                            "**Reason:**",
                            step.get("reason") or "Not provided"
                        )

                        arguments_json = step.get("arguments_json")

                        if arguments_json:

                            st.write("**Arguments**")

                            try:
                                st.json(json.loads(arguments_json))
                            except (ValueError, TypeError):
                                st.code(str(arguments_json))

                        result_json = step.get("result_json")

                        if result_json:

                            st.write("**Result**")

                            try:
                                st.json(json.loads(result_json))
                            except (ValueError, TypeError):
                                st.code(str(result_json))

                        if step.get("error_message"):

                            st.error(
                                step["error_message"]
                            )

                        step_col1, step_col2 = st.columns(2)

                        with step_col1:

                            st.caption(
                                f"Started: {step.get('started_at') or '—'}"
                            )

                        with step_col2:

                            st.caption(
                                f"Completed: {step.get('completed_at') or '—'}"
                            )

            else:

                st.info(
                    "No execution steps are recorded for this workflow."
                )

    else:

        st.info(
            "No workflows have been recorded yet. "
            "Run a request in AI Workspace to create your first workflow."
        )


# --------------------------------------------------
# 12. Activity Logs
# --------------------------------------------------

elif page == "Activity Logs":

    st.title("Business Activity")

    st.caption("Review recorded business operations.")

    if activities:

        st.dataframe(
            pd.DataFrame(activities),
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.info("No activity logs available.")
