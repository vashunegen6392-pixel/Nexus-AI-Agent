
import unittest

from database.db import (
    get_connection,
    initialize_database,
)


class DatabaseSchemaTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Initialize the database before testing.
        initialize_database()

    def test_required_tables_exist(self):

        expected_tables = {
            "customers",
            "tasks",
            "activity_logs",
            "approval_requests",
            "workflow_executions",
            "workflow_steps",
        }

        connection = get_connection()

        try:
            rows = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = ?
                ORDER BY name
                """,
                ("table",)
            ).fetchall()

            actual_tables = {
                row["name"] for row in rows
            }

            missing_tables = expected_tables - actual_tables

            self.assertFalse(
                missing_tables,
                f"Missing database tables: {missing_tables}"
            )

            print("\nVerified database tables:")

            for table in sorted(expected_tables):
                print(f"  [OK] {table}")

        finally:
            connection.close()

    def test_workflow_steps_foreign_key(self):

        connection = get_connection()

        try:
            rows = connection.execute(
                "PRAGMA foreign_key_list(workflow_steps)"
            ).fetchall()

            foreign_key_tables = {
                row["table"] for row in rows
            }

            self.assertIn(
                "workflow_executions",
                foreign_key_tables,
                "Workflow steps must reference workflow executions."
            )

        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
