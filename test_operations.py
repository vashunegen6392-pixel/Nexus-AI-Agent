
from datetime import date, timedelta

from database.operations import (
    add_customer,
    get_customers,
    create_task,
    get_tasks,
    update_task_status,
    get_activity_logs
)

print("\n===== NEXUS DATABASE TEST =====")

# 1. Add a customer (reuse the demo customer if it exists)
customers = get_customers()

customer = next(
    (c for c in customers if c["email"] == "demo@nexus.example"),
    None
)

if customer:
    customer_id = customer["customer_id"]
    print("Existing customer found:", customer["name"])
else:
    customer_id = add_customer(
        name="ABC Technologies",
        email="demo@nexus.example",
        company="ABC Technologies",
        phone="9876543210"
    )
    print("Customer created:", customer_id)

# 2. Create a task
due_date = (date.today() + timedelta(days=1)).isoformat()

task_id = create_task(
    title="Follow up with ABC Technologies",
    description="Schedule an introductory business meeting.",
    customer_id=customer_id,
    due_date=due_date
)

print("Task created:", task_id)

# 3. Retrieve customers
print("\nCUSTOMERS:")
for customer in get_customers():
    print(customer)

# 4. Retrieve tasks
print("\nTASKS:")
for task in get_tasks():
    print(task)

# 5. Update task status
update_task_status(task_id, "in_progress")
print("\nTask status updated successfully.")

# 6. Retrieve activity logs
print("\nACTIVITY LOGS:")
for log in get_activity_logs():
    print(log)

print("\n===== ALL TESTS COMPLETED =====")
