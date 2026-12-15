from database.workflows import get_workflow


workflow_id = 15

workflow = get_workflow(workflow_id)

if not workflow:
    print(f"Workflow {workflow_id} not found.")
else:
    print("\nWORKFLOW DETAILS")
    print("=" * 50)

    print("Workflow ID:", workflow["workflow_id"])
    print("Status:", workflow["status"])
    print("Objective:", workflow["objective"])

    print("\nWORKFLOW STEPS")
    print("=" * 50)

    for step in workflow["steps"]:
        print(
            f'{step["step_number"]}. '
            f'{step["description"]}'
        )
        print("Tool:", step["tool_name"])
        print("Status:", step["status"])
        print("-" * 30)