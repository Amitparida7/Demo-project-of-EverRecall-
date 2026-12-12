
from database.db import get_connection
import json

conn = get_connection()

cursor = conn.cursor()

cursor.execute("""
    SELECT version_id, version_number,
           branch_name, change_summary, snapshot
    FROM memory_versions
    WHERE branch_name = 'main'
    ORDER BY version_number
""")

versions = cursor.fetchall()

print("\nEVERRECALL MERGE VERIFICATION")
print("=" * 45)

for version in versions:
    print(f"\nVersion: V{version['version_number']}")
    print(f"Summary: {version['change_summary']}")

    memories = json.loads(version["snapshot"])

    for memory in memories:
        print(f"Memory: {memory['content']}")

conn.close()
