
import sqlite3
from pathlib import Path

db_path = Path("data/nexus.db")

if not db_path.exists():
    print("Database not found! Initialize it first.")
else:
    connection = sqlite3.connect(db_path)

    query = """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
    """

    tables = connection.execute(query).fetchall()

    print("\nNEXUS DATABASE VERIFICATION")
    print("---------------------------")

    for table in tables:
        print("Table:", table[0])

    connection.close()
