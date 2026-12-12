
import json
from database.db import get_connection


def get_latest_version(cursor, branch_name):
    """Get the latest version of a branch."""

    cursor.execute("""
        SELECT *
        FROM memory_versions
        WHERE branch_name = ?
        ORDER BY version_number DESC
        LIMIT 1
    """, (branch_name,))

    return cursor.fetchone()


def create_branch(branch_name, base_version_id=None):
    """
    Create a separate branch from an existing version.
    The original branch remains unchanged.
    """

    if not branch_name or branch_name == "main":
        raise ValueError("Choose a valid branch name.")

    conn = get_connection()

    try:
        cursor = conn.cursor()

        # Find the starting version
        if base_version_id is None:
            base = get_latest_version(cursor, "main")
        else:
            cursor.execute("""
                SELECT *
                FROM memory_versions
                WHERE version_id = ?
            """, (base_version_id,))
            base = cursor.fetchone()

        if not base:
            raise ValueError("Base version not found.")

        # Read the base snapshot
        snapshot = base["snapshot"]

        # Register branch
        cursor.execute("""
            INSERT INTO branches (branch_name, base_version_id)
            VALUES (?, ?)
        """, (branch_name, base["version_id"]))

        # Create first version in the new branch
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
            1,
            base["version_id"],
            branch_name,
            snapshot,
            f"Branch created from version {base['version_id']}"
        ))

        conn.commit()

        print(f"Branch '{branch_name}' created successfully!")

        return cursor.lastrowid

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_branches():
    """Display all available branches."""

    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT branch_name, base_version_id, created_at
            FROM branches
            ORDER BY created_at
        """)

        return [dict(row) for row in cursor.fetchall()]

    finally:
        conn.close()


def get_branch_history(branch_name):
    """Display version history of a branch."""

    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT version_id, version_number,
                   parent_version_id, change_summary,
                   created_at
            FROM memory_versions
            WHERE branch_name = ?
            ORDER BY version_number
        """, (branch_name,))

        return [dict(row) for row in cursor.fetchall()]

    finally:
        conn.close()


def update_branch_memory(branch_name, memory_id, new_content):
    """
    Modify a memory inside a branch snapshot.
    This does not modify the main branch or SQLite memories.
    """

    conn = get_connection()

    try:
        cursor = conn.cursor()

        # Find latest branch version
        latest = get_latest_version(cursor, branch_name)

        if not latest:
            raise ValueError("Branch not found.")

        snapshot = json.loads(latest["snapshot"])

        # Find memory to update
        found = False

        for memory in snapshot:
            if memory["memory_id"] == memory_id:
                memory["content"] = new_content
                found = True
                break

        if not found:
            raise ValueError("Memory not found in this branch.")

        # Save a new branch version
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
            latest["version_number"] + 1,
            latest["version_id"],
            branch_name,
            json.dumps(snapshot, ensure_ascii=False),
            f"Updated memory {memory_id} in {branch_name}"
        ))

        conn.commit()

        print(f"Branch '{branch_name}' updated successfully!")

        return cursor.lastrowid

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def merge_branch(source_branch, target_branch="main"):
    """
    Perform a three-way merge using the branch's
    original base snapshot.

    Conflicting changes are rejected rather than
    silently overwriting the target.
    """

    conn = get_connection()

    try:
        cursor = conn.cursor()

        # Find source branch information
        cursor.execute("""
            SELECT base_version_id
            FROM branches
            WHERE branch_name = ?
        """, (source_branch,))

        branch = cursor.fetchone()

        if not branch:
            raise ValueError("Source branch not found.")

        base_id = branch["base_version_id"]

        # Get common base
        cursor.execute("""
            SELECT snapshot
            FROM memory_versions
            WHERE version_id = ?
        """, (base_id,))

        base_row = cursor.fetchone()

        if not base_row:
            raise ValueError("Original base version not found.")

        # Get latest source and target versions
        source = get_latest_version(cursor, source_branch)
        target = get_latest_version(cursor, target_branch)

        if not source or not target:
            raise ValueError("Source or target version not found.")

        base = json.loads(base_row["snapshot"])
        source_data = json.loads(source["snapshot"])
        target_data = json.loads(target["snapshot"])

        base_map = {m["memory_id"]: m for m in base}
        source_map = {m["memory_id"]: m for m in source_data}
        target_map = {m["memory_id"]: m for m in target_data}

        merged = dict(target_map)

        all_ids = set(base_map) | set(source_map) | set(target_map)

        conflicts = []

        for memory_id in all_ids:

            original = base_map.get(memory_id)
            source_value = source_map.get(memory_id)
            target_value = target_map.get(memory_id)

            source_changed = source_value != original
            target_changed = target_value != original

            if source_changed and target_changed:
                if source_value != target_value:
                    conflicts.append(memory_id)
                    continue

            if source_changed:
                if source_value is None:
                    merged.pop(memory_id, None)
                else:
                    merged[memory_id] = source_value

        if conflicts:
            raise ValueError(
                f"Merge conflicts detected for memory IDs: {conflicts}"
            )

        # Save merged snapshot as a new target version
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
            target["version_number"] + 1,
            target["version_id"],
            target_branch,
            json.dumps(
                sorted(
                    merged.values(),
                    key=lambda item: item["memory_id"]
                ),
                ensure_ascii=False
            ),
            f"Merged {source_branch} into {target_branch}"
        ))

        conn.commit()

        print(
            f"Branch '{source_branch}' merged into "
            f"'{target_branch}' successfully!"
        )

        return cursor.lastrowid

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":

    print("\nEVERRECALL BRANCH MANAGEMENT ENGINE")
    print("=" * 50)

    try:
        # Create an experimental branch
        create_branch("mongodb_experiment")

        # Display all branches
        print("\nAVAILABLE BRANCHES:")

        for branch in get_branches():
            print(
                f"Branch: {branch['branch_name']} | "
                f"Base Version: {branch['base_version_id']}"
            )

        # Show branch history
        print("\nBRANCH HISTORY:")

        for version in get_branch_history("mongodb_experiment"):
            print(
                f"V{version['version_number']} | "
                f"{version['change_summary']}"
            )

        print("\nBranch management test completed!")

    except Exception as error:
        print("\nBranch management failed:", error)
