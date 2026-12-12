
import json
import uuid

import pandas as pd
import streamlit as st

from database.db import get_connection, initialize_database
from memory_engine.extractor import process_conversation
from memory_engine.retriever import answer_with_memory
from version_control.version_manager import (
    create_version,
    restore_version,
    compare_versions,
)
from version_control.branch_manager import (
    create_branch,
    get_branches,
    get_branch_history,
    update_branch_memory,
    merge_branch,
)

# =========================================================
# PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="EverRecall | Intelligent Memory",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# =========================================================
# PROFESSIONAL UI THEME
# =========================================================

st.markdown("""
<style>

/* Main background */
.stApp {
    background: #0B0D17;
    color: #F1F3FA;
}

/* Main content */
.block-container {
    max-width: 1450px;
    padding-top: 2rem;
    padding-bottom: 3rem;
}

/* Sidebar */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #171827 0%, #101321 100%);
    border-right: 1px solid #292D43;
}

[data-testid="stSidebar"] > div:first-child {
    padding-top: 2rem;
}

[data-testid="stSidebar"] h1 {
    color: #F5F3FF;
    font-size: 1.7rem;
    font-weight: 800;
}

[data-testid="stSidebar"] p {
    color: #A5A8C3;
}

/* Sidebar radio navigation */
[data-testid="stSidebar"] [data-testid="stRadio"] label {
    padding: 9px 12px;
    border-radius: 10px;
    transition: 0.2s ease;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
    background: #292B43;
}

/* Headings */
h1 {
    color: #F8FAFF !important;
    font-weight: 800 !important;
    letter-spacing: -0.7px;
}

h2, h3 {
    color: #E5E7F5 !important;
    font-weight: 650 !important;
}

/* Metric cards */
[data-testid="stMetric"] {
    background: linear-gradient(145deg, #1B1E31, #151829);
    border: 1px solid #30334D;
    padding: 20px;
    border-radius: 16px;
    box-shadow: 0 8px 25px rgba(0,0,0,0.16);
}

[data-testid="stMetricLabel"] {
    color: #AEB3D0 !important;
}

[data-testid="stMetricValue"] {
    color: #C4B5FD !important;
    font-weight: 750;
}

/* Containers */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: #151827;
    border: 1px solid #30334A;
    border-radius: 15px;
}

/* Buttons */
.stButton > button,
.stFormSubmitButton > button {
    background: linear-gradient(135deg, #7563E8, #5546C7);
    color: white;
    border: 1px solid #8B7CF0;
    border-radius: 10px;
    padding: 0.55rem 1.1rem;
    font-weight: 600;
    transition: all 0.2s ease;
}

.stButton > button:hover,
.stFormSubmitButton > button:hover {
    background: linear-gradient(135deg, #8B7CF0, #6756DA);
    border-color: #B2A7FF;
    color: white;
    transform: translateY(-1px);
}

/* Inputs */
.stTextInput input,
.stTextArea textarea,
.stSelectbox div[data-baseweb="select"] {
    background: #1B1E30 !important;
    border: 1px solid #383B55 !important;
    border-radius: 10px !important;
    color: #F5F5FA !important;
}

/* Chat messages */
[data-testid="stChatMessage"] {
    background: #171A2A;
    border: 1px solid #2D3047;
    border-radius: 15px;
    padding: 15px;
    margin-bottom: 12px;
}

/* Chat input */
[data-testid="stChatInput"] {
    border: 1px solid #5146A8;
    border-radius: 14px;
    background: #171A2A;
}

/* Tables */
[data-testid="stDataFrame"] {
    border: 1px solid #30334A;
    border-radius: 12px;
    overflow: hidden;
}

/* Expanders */
[data-testid="stExpander"] {
    background: #171A2A;
    border: 1px solid #30334A;
    border-radius: 12px;
}

/* Alerts */
[data-testid="stAlert"] {
    border-radius: 12px;
}

/* Dividers */
hr {
    border-color: #30334A !important;
}

/* Captions */
[data-testid="stCaptionContainer"] {
    color: #9CA3BD !important;
}

/* Scrollbar */
::-webkit-scrollbar {
    width: 8px;
}

::-webkit-scrollbar-track {
    background: #101220;
}

::-webkit-scrollbar-thumb {
    background: #454565;
    border-radius: 10px;
}

::-webkit-scrollbar-thumb:hover {
    background: #7563E8;
}

</style>
""", unsafe_allow_html=True)


# =========================================================
# DATABASE HELPERS
# =========================================================

@st.cache_resource
def ensure_database_initialized():
    """Initialize SQLite tables once per server startup."""
    initialize_database()
    return True


ensure_database_initialized()


def get_dashboard_data():
    conn = get_connection()

    try:
        cur = conn.cursor()

        cur.execute(
            "SELECT COUNT(*) FROM memories WHERE is_active = 1"
        )
        total_memories = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM memory_versions")
        total_versions = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM branches")
        total_branches = cur.fetchone()[0] + 1

        cur.execute("""
            SELECT * FROM memories
            WHERE is_active = 1
            ORDER BY memory_id
        """)
        memories = [dict(row) for row in cur.fetchall()]

        cur.execute("""
            SELECT version_id, version_number, parent_version_id,
                   branch_name, change_summary, created_at
            FROM memory_versions
            ORDER BY version_id DESC
        """)
        versions = [dict(row) for row in cur.fetchall()]

        cur.execute("""
            SELECT * FROM branches
            ORDER BY created_at DESC
        """)
        branches = [dict(row) for row in cur.fetchall()]

        cur.execute("""
            SELECT * FROM memory_decisions
            ORDER BY decision_id DESC
        """)
        decisions = [dict(row) for row in cur.fetchall()]

        return {
            "memories": memories,
            "versions": versions,
            "branches": branches,
            "decisions": decisions,
            "total_memories": total_memories,
            "total_versions": total_versions,
            "total_branches": total_branches,
        }

    finally:
        conn.close()


def get_chat_sessions():
    conn = get_connection()

    try:
        rows = conn.execute("""
            SELECT
                session_id,
                MIN(created_at) AS started_at,
                MAX(created_at) AS last_activity,
                MIN(user_message) AS first_message,
                COUNT(*) AS turn_count
            FROM conversations
            GROUP BY session_id
            ORDER BY MAX(created_at) DESC
        """).fetchall()

        sessions = []

        for row in rows:
            item = dict(row)
            first = (
                item.get("first_message") or "New conversation"
            ).strip()

            item["label"] = (
                first[:42] + ("..." if len(first) > 42 else "")
            )

            sessions.append(item)

        return sessions

    finally:
        conn.close()


def load_chat(session_id):
    conn = get_connection()

    try:
        rows = conn.execute("""
            SELECT user_message, ai_response
            FROM conversations
            WHERE session_id = ?
            ORDER BY conversation_id
        """, (session_id,)).fetchall()

        messages = []

        for row in rows:
            if row["user_message"]:
                messages.append({
                    "role": "user",
                    "content": row["user_message"],
                })

            if row["ai_response"]:
                messages.append({
                    "role": "assistant",
                    "content": row["ai_response"],
                })

        return messages

    finally:
        conn.close()


def save_chat_turn(session_id, user_message, ai_response):
    conn = get_connection()

    try:
        conn.execute("""
            INSERT INTO conversations
            (session_id, user_message, ai_response)
            VALUES (?, ?, ?)
        """, (session_id, user_message, ai_response))

        conn.commit()

    finally:
        conn.close()


def delete_chat(session_id):
    conn = get_connection()

    try:
        conn.execute(
            "DELETE FROM conversations WHERE session_id = ?",
            (session_id,),
        )
        conn.commit()

    finally:
        conn.close()


def delete_one_memory(memory_id):
    conn = get_connection()

    try:
        cur = conn.cursor()

        cur.execute(
            "SELECT content FROM memories WHERE memory_id = ?",
            (memory_id,),
        )

        row = cur.fetchone()

        if not row:
            raise ValueError("Memory not found.")

        old_content = row["content"]

        cur.execute(
            "DELETE FROM memories WHERE memory_id = ?",
            (memory_id,),
        )

        # Remove this memory from saved snapshots.
        cur.execute(
            "SELECT version_id, snapshot FROM memory_versions"
        )

        saved_versions = cur.fetchall()

        for version in saved_versions:
            try:
                snapshot = json.loads(version["snapshot"])

                snapshot = [
                    item for item in snapshot
                    if item.get("memory_id") != memory_id
                ]

                cur.execute("""
                    UPDATE memory_versions
                    SET snapshot = ?
                    WHERE version_id = ?
                """, (
                    json.dumps(snapshot, ensure_ascii=False),
                    version["version_id"],
                ))

            except (json.JSONDecodeError, TypeError):
                continue

        cur.execute(
            "DELETE FROM memory_decisions WHERE original_content = ?",
            (old_content,),
        )

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def clear_all_data():
    conn = get_connection()

    try:
        conn.execute("PRAGMA foreign_keys = OFF")

        cur = conn.cursor()

        cur.execute("DELETE FROM conversations")
        cur.execute("DELETE FROM branches")
        cur.execute("DELETE FROM memory_versions")
        cur.execute("DELETE FROM memory_decisions")
        cur.execute("DELETE FROM memories")

        cur.execute("""
            DELETE FROM sqlite_sequence
            WHERE name IN (
                'conversations',
                'branches',
                'memory_versions',
                'memory_decisions',
                'memories'
            )
        """)

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_snapshot(version_id):
    conn = get_connection()

    try:
        row = conn.execute("""
            SELECT snapshot
            FROM memory_versions
            WHERE version_id = ?
        """, (version_id,)).fetchone()

        if not row:
            return []

        return json.loads(row["snapshot"])

    finally:
        conn.close()


def get_latest_branch_snapshot(branch_name):
    conn = get_connection()

    try:
        row = conn.execute("""
            SELECT snapshot, version_number
            FROM memory_versions
            WHERE branch_name = ?
            ORDER BY version_number DESC
            LIMIT 1
        """, (branch_name,)).fetchone()

        if not row:
            return None, None

        return json.loads(row["snapshot"]), row["version_number"]

    finally:
        conn.close()


# =========================================================
# SESSION STATE
# =========================================================

if "active_chat_id" not in st.session_state:
    st.session_state.active_chat_id = str(uuid.uuid4())

if "messages" not in st.session_state:
    st.session_state.messages = []

if "loaded_chat_id" not in st.session_state:
    st.session_state.loaded_chat_id = None


# =========================================================
# SIDEBAR
# =========================================================

st.sidebar.markdown("# 🧠 EverRecall")
st.sidebar.caption("INTELLIGENT MEMORY MANAGEMENT")

st.sidebar.markdown("---")

page = st.sidebar.radio(
    "NAVIGATION",
    [
        "Dashboard",
        "AI Assistant",
        "Memory Explorer",
        "Version History",
        "Branch Manager",
        "Memory Decisions",
        "Data Management",
    ],
)

st.sidebar.markdown("---")

st.sidebar.success("● Database Connected")

if st.sidebar.button(
    "↻ Refresh Data",
    use_container_width=True,
):
    st.rerun()

st.sidebar.markdown("---")

st.sidebar.caption("EVERRECALL")
st.sidebar.caption("Intelligent Context Memory")
st.sidebar.caption("Proof of Concept")


# =========================================================
# LOAD DATABASE
# =========================================================

try:
    data = get_dashboard_data()

except Exception as error:
    st.error(f"Database error: {error}")
    st.stop()


# =========================================================
# DASHBOARD
# =========================================================

if page == "Dashboard":

    st.title("🧠 EverRecall")
    st.subheader("Intelligent Memory Management System")

    st.markdown(
        "Efficient, transparent and user-controllable memory "
        "for long-running AI agents."
    )

    st.markdown("")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Active Memories",
        data["total_memories"],
    )

    c2.metric(
        "Total Versions",
        data["total_versions"],
    )

    c3.metric(
        "Active Branches",
        data["total_branches"],
    )

    c4.metric(
        "Token Reduction",
        "Not measured",
        help="Live token reduction evaluation has not been implemented yet.",
    )

    st.divider()

    st.subheader("📌 Recent Memories")

    if data["memories"]:

        for memory in reversed(data["memories"][-5:]):

            with st.container(border=True):

                st.markdown(
                    f"**{memory['content']}**"
                )

                st.caption(
                    f"Topic: {memory['topic']}  |  "
                    f"Importance: {memory['importance']}/5"
                )

    else:
        st.info(
            "No active memories yet. Start a conversation in AI Assistant."
        )

    st.divider()

    st.subheader("📊 System Overview")

    left, right = st.columns(2)

    with left:
        st.markdown("**Memory System**")
        st.write(f"Stored memories: {data['total_memories']}")
        st.write(f"Saved versions: {data['total_versions']}")

    with right:
        st.markdown("**Branch System**")
        st.write(f"Experimental branches: {len(data['branches'])}")
        st.write("Main branch: Active")


# =========================================================
# AI ASSISTANT
# =========================================================

elif page == "AI Assistant":

    st.title("🤖 EverRecall AI")
    st.caption("Your persistent memory-powered assistant.")

    sessions = get_chat_sessions()

    top_left, top_right = st.columns([5, 1])

    with top_left:
        st.caption("CONVERSATION HISTORY")

    with top_right:

        if st.button(
            "＋ New Chat",
            use_container_width=True,
        ):

            st.session_state.active_chat_id = str(uuid.uuid4())
            st.session_state.messages = []
            st.session_state.loaded_chat_id = (
                st.session_state.active_chat_id
            )

            st.session_state.pop(
                "chat_history_selector",
                None,
            )

            st.rerun()

    session_options = ["Current / New Chat"] + [
        f"{s['label']} · {s['session_id'][:8]}"
        for s in sessions
    ]

    option_to_id = {
        f"{s['label']} · {s['session_id'][:8]}": s["session_id"]
        for s in sessions
    }

    selected_label = st.selectbox(
        "Open previous conversation",
        session_options,
        key="chat_history_selector",
    )

    if selected_label == "Current / New Chat":

        if (
            st.session_state.loaded_chat_id
            != st.session_state.active_chat_id
        ):

            st.session_state.messages = []

            st.session_state.loaded_chat_id = (
                st.session_state.active_chat_id
            )

    else:

        selected_id = option_to_id[selected_label]

        if selected_id != st.session_state.active_chat_id:

            st.session_state.active_chat_id = selected_id
            st.session_state.messages = load_chat(selected_id)
            st.session_state.loaded_chat_id = selected_id

            st.rerun()

    if selected_label != "Current / New Chat":

        selected_id = option_to_id[selected_label]

        if st.button("🗑️ Delete This Conversation"):

            delete_chat(selected_id)

            if st.session_state.active_chat_id == selected_id:

                st.session_state.active_chat_id = str(uuid.uuid4())
                st.session_state.messages = []
                st.session_state.loaded_chat_id = (
                    st.session_state.active_chat_id
                )

            st.success("Conversation deleted.")

            st.session_state.pop(
                "chat_history_selector",
                None,
            )

            st.rerun()

    st.divider()

    if not st.session_state.messages:

        st.markdown("### 👋 Welcome to EverRecall")

        st.write(
            "Start a conversation. Your chats will remain "
            "available in conversation history."
        )

    else:

        for message in st.session_state.messages:

            with st.chat_message(message["role"]):
                st.markdown(message["content"])

    user_input = st.chat_input("Message EverRecall...")

    if user_input:

        st.session_state.messages.append({
            "role": "user",
            "content": user_input,
        })

        with st.chat_message("user"):
            st.markdown(user_input)

        with st.chat_message("assistant"):

            with st.spinner("EverRecall is thinking..."):

                try:

                    previous_turns = (
                        st.session_state.messages[:-1]
                    )

                    history_text = "\n".join(
                        f"{item['role'].upper()}: {item['content']}"
                        for item in previous_turns
                    )

                    if history_text:

                        question_for_ai = (
                            f"Conversation history:\n{history_text}\n\n"
                            f"Current user question:\n{user_input}"
                        )

                    else:
                        question_for_ai = user_input

                    result = answer_with_memory(question_for_ai)

                    response = result["answer"]

                    st.markdown(response)

                    with st.expander("🔍 Retrieved Memories"):

                        if result.get("memories"):

                            for memory in result["memories"]:

                                st.write(
                                    f"• [{memory.get('topic', 'General')}] "
                                    f"{memory['content']}"
                                )

                        else:
                            st.info(
                                "No relevant stored memories were found."
                            )

                except Exception as error:

                    response = (
                        "I couldn't complete that request because "
                        f"an error occurred: {error}"
                    )

                    st.error(response)

        st.session_state.messages.append({
            "role": "assistant",
            "content": response,
        })

        save_chat_turn(
            st.session_state.active_chat_id,
            user_input,
            response,
        )

        st.session_state.loaded_chat_id = (
            st.session_state.active_chat_id
        )

        # Automatically extract useful information.
        try:

            extracted, saved_count = process_conversation(user_input)

            if saved_count > 0:

                create_version(
                    f"Automatically saved {saved_count} memories "
                    "from a conversation."
                )

        except Exception as extraction_error:

            st.warning(
                "Your chat was saved, but automatic memory extraction "
                f"failed: {extraction_error}"
            )

        st.rerun()


# =========================================================
# MEMORY EXPLORER
# =========================================================

elif page == "Memory Explorer":

    st.title("🧠 Memory Explorer")

    st.caption(
        "Inspect, search and manage information stored by EverRecall."
    )

    memories = data["memories"]

    st.metric(
        "Active Stored Memories",
        len(memories),
    )

    search = st.text_input(
        "🔍 Search Memories",
        placeholder="Search memory content or topic...",
    )

    filtered = [
        memory for memory in memories
        if search.lower() in (
            str(memory["content"]) + " " + str(memory["topic"])
        ).lower()
    ]

    st.write(f"Showing {len(filtered)} memories")

    for memory in filtered:

        with st.container(border=True):

            left, right = st.columns([5, 1])

            with left:

                st.subheader(
                    f"Memory #{memory['memory_id']}"
                )

                st.write(memory["content"])

                st.caption(
                    f"Topic: {memory['topic']} | "
                    f"Source: {memory['source']} | "
                    f"Created: {memory['created_at']}"
                )

            with right:

                st.metric(
                    "Importance",
                    f"{memory['importance']}/5",
                )

                if st.button(
                    "Delete",
                    key=f"delete_memory_{memory['memory_id']}",
                ):

                    st.session_state[
                        f"confirm_delete_memory_{memory['memory_id']}"
                    ] = True

            if st.session_state.get(
                f"confirm_delete_memory_{memory['memory_id']}",
                False,
            ):

                st.warning(
                    "This permanently removes the memory and its "
                    "copies from saved version snapshots."
                )

                yes, no = st.columns(2)

                with yes:

                    if st.button(
                        "Confirm Delete",
                        key=f"confirm_yes_{memory['memory_id']}",
                    ):

                        delete_one_memory(memory["memory_id"])

                        st.session_state.pop(
                            f"confirm_delete_memory_{memory['memory_id']}",
                            None,
                        )

                        st.success("Memory deleted.")
                        st.rerun()

                with no:

                    if st.button(
                        "Cancel",
                        key=f"confirm_no_{memory['memory_id']}",
                    ):

                        st.session_state.pop(
                            f"confirm_delete_memory_{memory['memory_id']}",
                            None,
                        )

                        st.rerun()


# =========================================================
# VERSION HISTORY
# =========================================================

elif page == "Version History":

    st.title("🕒 Version History")

    st.caption(
        "Inspect, compare and restore saved memory snapshots."
    )

    versions = data["versions"]

    if versions:

        st.dataframe(
            pd.DataFrame(versions),
            use_container_width=True,
            hide_index=True,
        )

        version_ids = [
            version["version_id"]
            for version in versions
        ]

        selected_version = st.selectbox(
            "Inspect a Version",
            version_ids,
            format_func=lambda value: next(
                (
                    f"V{version['version_number']} — "
                    f"{version['change_summary']} "
                    f"(ID {version['version_id']})"
                    for version in versions
                    if version["version_id"] == value
                ),
                str(value),
            ),
        )

        snapshot = get_snapshot(selected_version)

        st.subheader(
            f"Snapshot: Version ID {selected_version}"
        )

        if snapshot:

            for item in snapshot:
                st.write(f"- {item['content']}")

        else:
            st.info("This version contains no memories.")

        st.divider()

        st.subheader("Compare Two Versions")

        if len(version_ids) >= 2:

            a, b = st.columns(2)

            with a:

                version_a = st.selectbox(
                    "Earlier Version",
                    version_ids,
                    index=len(version_ids) - 1,
                    key="compare_version_a",
                )

            with b:

                version_b = st.selectbox(
                    "Compare With",
                    version_ids,
                    index=0,
                    key="compare_version_b",
                )

            if st.button("Compare Versions"):

                try:

                    diff = compare_versions(
                        version_a,
                        version_b,
                    )

                    st.markdown("**Added Memories**")
                    st.json(diff["added"])

                    st.markdown("**Removed Memories**")
                    st.json(diff["removed"])

                    st.markdown("**Updated Memories**")
                    st.json(diff["updated"])

                except Exception as error:
                    st.error(str(error))

        st.divider()

        st.subheader("Restore a Version")

        st.warning(
            "Restoring changes the active memory set. "
            "A new version is created to record the restoration."
        )

        restore_confirm = st.checkbox(
            f"Confirm restoration from version ID {selected_version}",
            key="restore_confirm",
        )

        if st.button(
            "Restore Selected Version",
            disabled=not restore_confirm,
        ):

            try:

                restore_version(selected_version)

                st.success("Version restored successfully.")
                st.rerun()

            except Exception as error:
                st.error(f"Restore failed: {error}")

    else:
        st.info("No versions created yet.")


# =========================================================
# BRANCH MANAGER
# =========================================================

elif page == "Branch Manager":

    st.title("🌿 Branch Manager")

    st.caption(
        "Branches are alternative memory timelines. "
        "They are not separate chats."
    )

    branches = get_branches()

    st.metric(
        "Experimental Branches",
        len(branches),
    )

    st.markdown("### Main Branch")
    st.caption("The primary memory timeline.")

    st.divider()

    st.subheader("Create a Branch")

    with st.form("create_branch_form"):

        branch_name = st.text_input(
            "Branch Name",
            placeholder="e.g. testing_new_memory_policy",
        )

        create_submitted = st.form_submit_button(
            "＋ Create Branch"
        )

    if create_submitted:

        try:

            if not branch_name.strip():

                st.error("Enter a branch name.")

            else:

                create_branch(branch_name.strip())

                st.success(
                    f"Branch '{branch_name.strip()}' created."
                )

                st.rerun()

        except Exception as error:

            st.error(
                f"Could not create branch: {error}"
            )

    st.divider()

    st.subheader("Available Branches")

    branches = get_branches()

    if not branches:

        st.info(
            "No experimental branches yet. Create one above."
        )

    else:

        branch_names = [
            branch["branch_name"]
            for branch in branches
        ]

        selected_branch = st.selectbox(
            "Select a Branch",
            branch_names,
        )

        selected_info = next(
            branch for branch in branches
            if branch["branch_name"] == selected_branch
        )

        st.caption(
            f"Base Version ID: {selected_info['base_version_id']} | "
            f"Created: {selected_info['created_at']}"
        )

        branch_snapshot, branch_version = (
            get_latest_branch_snapshot(selected_branch)
        )

        st.markdown(
            f"**Latest Branch Version: V{branch_version}**"
        )

        if branch_snapshot:

            for item in branch_snapshot:

                with st.container(border=True):

                    st.markdown(
                        f"**Memory #{item['memory_id']}**"
                    )

                    st.write(item["content"])

                    st.caption(
                        f"Topic: {item.get('topic', 'General')} | "
                        f"Importance: {item.get('importance', 1)}/5"
                    )

            st.subheader("Edit a Memory in This Branch")

            memory_ids = [
                memory["memory_id"]
                for memory in branch_snapshot
            ]

            if memory_ids:

                selected_memory_id = st.selectbox(
                    "Choose Memory ID",
                    memory_ids,
                    key="branch_memory_id",
                )

                current_memory = next(
                    memory for memory in branch_snapshot
                    if memory["memory_id"] == selected_memory_id
                )

                edited_content = st.text_area(
                    "Updated Memory Content",
                    value=current_memory["content"],
                    key=(
                        f"branch_edit_{selected_branch}_"
                        f"{selected_memory_id}"
                    ),
                )

                if st.button("Save Branch Memory Change"):

                    try:

                        update_branch_memory(
                            selected_branch,
                            selected_memory_id,
                            edited_content.strip(),
                        )

                        st.success(
                            "Branch memory updated. "
                            "Main branch is unchanged."
                        )

                        st.rerun()

                    except Exception as error:

                        st.error(
                            f"Update failed: {error}"
                        )

        else:

            st.info("This branch has an empty snapshot.")

        st.subheader("Branch History")

        history = get_branch_history(selected_branch)

        if history:

            st.dataframe(
                pd.DataFrame(history),
                use_container_width=True,
                hide_index=True,
            )

        st.subheader("Merge Into Main")

        st.warning(
            "Merging adds the branch's changes to main. "
            "Conflicting edits may be rejected."
        )

        merge_confirm = st.checkbox(
            f"Confirm merge of '{selected_branch}' into main",
            key=f"merge_confirm_{selected_branch}",
        )

        if st.button(
            "Merge Branch Into Main",
            disabled=not merge_confirm,
        ):

            try:

                merge_branch(
                    selected_branch,
                    "main",
                )

                st.success(
                    "Branch merged into main successfully."
                )

                st.rerun()

            except Exception as error:

                st.error(
                    f"Merge failed: {error}"
                )


# =========================================================
# MEMORY DECISIONS
# =========================================================

elif page == "Memory Decisions":

    st.title("⚖️ Memory Decisions")

    st.caption(
        "Understand why EverRecall keeps, summarizes or discards information."
    )

    decisions = data["decisions"]

    if decisions:

        filter_choice = st.selectbox(
            "Filter Decisions",
            ["All", "KEEP", "SUMMARIZE", "DISCARD"],
        )

        shown = [
            item for item in decisions
            if (
                filter_choice == "All"
                or item["decision"] == filter_choice
            )
        ]

        st.write(f"Showing {len(shown)} decisions")

        for decision in shown:

            with st.container(border=True):

                st.markdown(
                    f"### {decision['decision']}"
                )

                st.write(decision["original_content"])

                st.caption(
                    f"Topic: {decision['topic']}"
                )

                st.info(
                    decision["reason"] or "No reason recorded."
                )

    else:

        st.info(
            "No memory decisions have been recorded yet."
        )


# =========================================================
# DATA MANAGEMENT
# =========================================================

elif page == "Data Management":

    st.title("⚙️ Data Management")

    st.caption(
        "Manage your EverRecall database and saved information."
    )

    conn = get_connection()

    try:

        counts = {}

        tables = [
            "conversations",
            "memories",
            "memory_versions",
            "branches",
            "memory_decisions",
        ]

        for table in tables:

            counts[table] = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

    finally:
        conn.close()

    st.subheader("Database Overview")

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Conversations",
        counts["conversations"],
    )

    c2.metric(
        "Memories",
        counts["memories"],
    )

    c3.metric(
        "Versions",
        counts["memory_versions"],
    )

    c4, c5 = st.columns(2)

    c4.metric(
        "Experimental Branches",
        counts["branches"],
    )

    c5.metric(
        "Memory Decisions",
        counts["memory_decisions"],
    )

    st.divider()

    st.subheader("Refresh Database")

    st.write(
        "Refresh the application to load the latest database information."
    )

    if st.button("↻ Refresh Application"):

        st.rerun()

    st.divider()

    st.subheader("Complete Data Reset")

    st.warning(
        "This action permanently deletes all saved conversations, "
        "memories, memory decisions, branches and version history. "
        "This action cannot be undone."
    )

    st.write(
        "Your Python files, project folders, virtual environment "
        "and .env API key will not be deleted."
    )

    confirm_reset = st.checkbox(
        "I understand and want to permanently delete all EverRecall data.",
        key="confirm_complete_reset",
    )

    if st.button(
        "🗑️ Delete All Data",
        disabled=not confirm_reset,
        type="primary",
    ):

        try:

            clear_all_data()

            st.session_state.clear()

            st.success(
                "All EverRecall database records have been deleted."
            )

            st.rerun()

        except Exception as error:

            st.error(
                f"Could not reset database: {error}"
            )


# =========================================================
# FOOTER
# =========================================================

st.markdown("---")

st.markdown(
    """
    <div style="
        text-align:center;
        color:#858AA8;
        padding:10px;
        font-size:12px;
    ">
        🧠 <b>EverRecall</b> | Intelligent Context Memory System
        <br>
        Efficient • Transparent • User-Controlled
    </div>
    """,
    unsafe_allow_html=True,
)
