import sqlite3
from pathlib import Path

path = Path(__file__).parent / "database" / "bankscript.db"
if not path.exists():
    raise SystemExit("No database yet. Tick 'Save to SQLite' in the app, then click Run.")

connection = sqlite3.connect(path)
for table in ("accounts", "transactions"):
    cursor = connection.execute(f"SELECT * FROM {table}")
    print(f"\n=== {table} ===")
    print(" | ".join(column[0] for column in cursor.description))
    for row in cursor:
        print(" | ".join(str(value) for value in row))
connection.close()