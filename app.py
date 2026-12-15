

import streamlit as st

from database.db import initialize_database
from database.approvals import initialize_approval_schema
from agent.memory import initialize_memory


@st.cache_resource
def initialize_nexus():

    initialize_database()
    initialize_memory()
    initialize_approval_schema()

    return True


initialize_nexus()

# Execute dashboard in the current application context.
exec(
    compile(
        open("app/dashboard.py", encoding="utf-8").read(),
        "app/dashboard.py",
        "exec"
    )
)
