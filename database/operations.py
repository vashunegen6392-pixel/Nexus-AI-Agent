
import sqlite3
from database.db import get_connection


def add_customer(name, email=None, company=None, phone=None):
    """Add a new customer to the database."""

    if not name or not name.strip():
        raise ValueError("Customer name is required.")

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO customers (name, email, company, phone)
            VALUES (?, ?, ?, ?)
            """,
            (name.strip(), email, company, phone)
        )

        customer_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO activity_logs (action, details, customer_id)
            VALUES (?, ?, ?)
            """,
            (
                "customer_created",
                f"Customer {name} was added.",
                customer_id
            )
        )

        connection.commit()
        return customer_id

    except sqlite3.IntegrityError:
        connection.rollback()
        raise ValueError("A customer with this email may already exist.")

    finally:
        connection.close()


def get_customers():
    """Retrieve all customers."""

    connection = get_connection()

    try:
        rows = connection.execute(
            "SELECT * FROM customers ORDER BY customer_id DESC"
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def create_task(title, description=None, customer_id=None, due_date=None):
    """Create a business task."""

    if not title or not title.strip():
        raise ValueError("Task title is required.")

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO tasks
            (title, description, customer_id, due_date)
            VALUES (?, ?, ?, ?)
            """,
            (title.strip(), description, customer_id, due_date)
        )

        task_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO activity_logs (action, details, task_id, customer_id)
            VALUES (?, ?, ?, ?)
            """,
            (
                "task_created",
                f"Task {title} was created.",
                task_id,
                customer_id
            )
        )

        connection.commit()
        return task_id

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise ValueError(f"Could not create task: {error}")

    finally:
        connection.close()


def get_tasks(status=None):
    """Retrieve tasks, optionally filtered by status."""

    connection = get_connection()

    try:
        if status:
            rows = connection.execute(
                """
                SELECT tasks.*, customers.name AS customer_name
                FROM tasks
                LEFT JOIN customers
                    ON tasks.customer_id = customers.customer_id
                WHERE tasks.status = ?
                ORDER BY tasks.task_id DESC
                """,
                (status,)
            ).fetchall()
        else:
            rows = connection.execute(
                """
                SELECT tasks.*, customers.name AS customer_name
                FROM tasks
                LEFT JOIN customers
                    ON tasks.customer_id = customers.customer_id
                ORDER BY tasks.task_id DESC
                """
            ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def update_task_status(task_id, new_status):
    """Update the status of an existing task."""

    allowed_statuses = ["pending", "in_progress", "completed"]

    if new_status not in allowed_statuses:
        raise ValueError("Invalid task status.")

    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            UPDATE tasks
            SET status = ?
            WHERE task_id = ?
            """,
            (new_status, task_id)
        )

        if cursor.rowcount == 0:
            raise ValueError("Task not found.")

        connection.execute(
            """
            INSERT INTO activity_logs (action, details, task_id)
            VALUES (?, ?, ?)
            """,
            (
                "task_status_updated",
                f"Task status changed to {new_status}.",
                task_id
            )
        )

        connection.commit()
        return True

    finally:
        connection.close()


def get_activity_logs(limit=20):
    """Retrieve the latest activity records."""

    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT *
            FROM activity_logs
            ORDER BY log_id DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()
