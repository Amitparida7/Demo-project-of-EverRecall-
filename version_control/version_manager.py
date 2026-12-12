
import json
from database.db import get_connection


def get_memory_snapshot(cursor):
    """Get all currently active memories."""

    cursor.execute("""
        SELECT memory_id, content, topic, importance, source, is_active
        FROM memories
        WHERE is_active = 1
        ORDER BY memory_id
    """)

    return [dict(row) for row in cursor.fetchall()]


def create_version(change_summary, branch_name="main"):
    """
    Create a new version of the current memory state.
    """

    conn = get_connection()

    try:
        cursor = conn.cursor()

        # Get latest version in this branch
        cursor.execute("""
            SELECT version_id, version_number
            FROM memory_versions
            WHERE branch_name = ?
            ORDER BY version_number DESC
            LIMIT 1
        """, (branch_name,))

        previous = cursor.fetchone()

        if previous:
            parent_id = previous["version_id"]
            version_number = previous["version_number"] + 1
        else:
            parent_id = None
            version_number = 1

        # Capture current memory state
        snapshot = get_memory_snapshot(cursor)

        snapshot_json = json.dumps(snapshot, ensure_ascii=False)

        # Save new version
        cursor.execute("""
            INSERT INTO memory_versions (
                version_number,
                parent_version_id,
                branch_name,
                snapshot,
                change_summary
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            version_number,
            parent_id,
            branch_name,
            snapshot_json,
            change_summary
        ))

        version_id = cursor.lastrowid

        conn.commit()

        print(f"Version V{version_number} created successfully!")

        return version_id

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_version_history(branch_name="main"):
    """Display all versions in a branch."""

    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT version_id, version_number,
                   parent_version_id, branch_name,
                   change_summary, created_at
            FROM memory_versions
            WHERE branch_name = ?
            ORDER BY version_number ASC
        """, (branch_name,))

        return [dict(row) for row in cursor.fetchall()]

    finally:
        conn.close()


def restore_version(version_id):
    """
    Restore memories from an earlier version.
    A restoration creates a new version instead
    of deleting existing history.
    """

    conn = get_connection()

    try:
        cursor = conn.cursor()

        # Find requested version
        cursor.execute("""
            SELECT *
            FROM memory_versions
            WHERE version_id = ?
        """, (version_id,))

        target = cursor.fetchone()

        if not target:
            raise ValueError("Requested version not found.")

        snapshot = json.loads(target["snapshot"])

        # Find latest version in the target branch
        branch_name = target["branch_name"]

        cursor.execute("""
            SELECT version_id, version_number
            FROM memory_versions
            WHERE branch_name = ?
            ORDER BY version_number DESC
            LIMIT 1
        """, (branch_name,))

        latest = cursor.fetchone()

        parent_id = latest["version_id"] if latest else None
        new_number = latest["version_number"] + 1 if latest else 1

        # Deactivate current memories
        cursor.execute("""
            UPDATE memories
            SET is_active = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE is_active = 1
        """)

        # Restore memories from snapshot
        for memory in snapshot:

            cursor.execute("""
                SELECT memory_id
                FROM memories
                WHERE memory_id = ?
            """, (memory["memory_id"],))

            existing = cursor.fetchone()

            if existing:
                cursor.execute("""
                    UPDATE memories
                    SET content = ?,
                        topic = ?,
                        importance = ?,
                        source = ?,
                        is_active = 1,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE memory_id = ?
                """, (
                    memory["content"],
                    memory["topic"],
                    memory["importance"],
                    memory["source"],
                    memory["memory_id"]
                ))

            else:
                cursor.execute("""
                    INSERT INTO memories (
                        memory_id, content, topic,
                        importance, source, is_active
                    )
                    VALUES (?, ?, ?, ?, ?, 1)
                """, (
                    memory["memory_id"],
                    memory["content"],
                    memory["topic"],
                    memory["importance"],
                    memory["source"]
                ))

        # Save restoration as a NEW version
        restored_snapshot = get_memory_snapshot(cursor)

        cursor.execute("""
            INSERT INTO memory_versions (
                version_number,
                parent_version_id,
                branch_name,
                snapshot,
                change_summary
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            new_number,
            parent_id,
            branch_name,
            json.dumps(restored_snapshot, ensure_ascii=False),
            f"Restored from Version V{target['version_number']}"
        ))

        new_version_id = cursor.lastrowid

        conn.commit()

        print(
            f"Successfully restored Version V"
            f"{target['version_number']}!"
        )
        print(f"New restoration version: V{new_number}")

        return new_version_id

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def compare_versions(version_id_1, version_id_2):
    """Compare the memories of two versions."""

    conn = get_connection()

    try:
        cursor = conn.cursor()

        snapshots = []

        for version_id in (version_id_1, version_id_2):

            cursor.execute("""
                SELECT snapshot
                FROM memory_versions
                WHERE version_id = ?
            """, (version_id,))

            row = cursor.fetchone()

            if not row:
                raise ValueError(
                    f"Version {version_id} not found."
                )

            snapshots.append(json.loads(row["snapshot"]))

        old = {
            item["memory_id"]: item
            for item in snapshots[0]
        }

        new = {
            item["memory_id"]: item
            for item in snapshots[1]
        }

        old_ids = set(old)
        new_ids = set(new)

        added = [
            new[i] for i in sorted(new_ids - old_ids)
        ]

        removed = [
            old[i] for i in sorted(old_ids - new_ids)
        ]

        updated = []

        for memory_id in sorted(old_ids & new_ids):

            if old[memory_id] != new[memory_id]:
                updated.append({
                    "before": old[memory_id],
                    "after": new[memory_id]
                })

        return {
            "added": added,
            "removed": removed,
            "updated": updated
        }

    finally:
        conn.close()


if __name__ == "__main__":

    print("\nEVERRECALL VERSION MANAGEMENT ENGINE")
    print("=" * 50)

    try:
        # Create first snapshot
        version_id = create_version(
            "Initial memory snapshot"
        )

        # Display history
        print("\nVERSION HISTORY:")

        history = get_version_history()

        for version in history:
            print(
                f"V{version['version_number']} | "
                f"{version['change_summary']} | "
                f"{version['created_at']}"
            )

        print("\nVersion management test completed!")

    except Exception as error:
        print("\nVersion management failed:", error)
