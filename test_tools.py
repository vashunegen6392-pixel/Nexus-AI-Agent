
from tools.business_tools import (
    execute_tool,
    TOOL_DEFINITIONS
)

print("\n===== NEXUS TOOL TEST =====")

# Check available tools
print("\nRegistered tools:")

for tool in TOOL_DEFINITIONS:
    print("-", tool["function"]["name"])

# Test retrieving customers
print("\nTesting customer retrieval:")

customers = execute_tool("get_customers", {})

for customer in customers:
    print(customer)

# Test retrieving tasks
print("\nTesting task retrieval:")

tasks = execute_tool("get_tasks", {})

for task in tasks:
    print(task)

# Test security: reject an unknown tool
print("\nTesting unknown tool rejection:")

try:
    execute_tool("delete_all_data", {})
except ValueError as error:
    print("Correctly rejected:", error)

print("\n===== TOOL TEST COMPLETED =====")
