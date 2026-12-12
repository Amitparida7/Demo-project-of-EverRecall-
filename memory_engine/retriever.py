
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from database.db import get_connection


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

API_KEY = os.getenv("GROQ_API_KEY")

if not API_KEY:
    raise ValueError("GROQ_API_KEY not found in .env")

client = Groq(api_key=API_KEY)

MODEL = "openai/gpt-oss-20b"


# ==========================================
# DATABASE MIGRATION
# ==========================================

def normalize_fact_key(value):

    value = str(value or "general").strip().lower()
    value = re.sub(r"[^a-z0-9]+", "_", value)

    return value.strip("_") or "general"


def ensure_memory_schema():

    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("PRAGMA table_info(memories)")

        columns = [row["name"] for row in cursor.fetchall()]

        if "fact_key" not in columns:
            cursor.execute("""
                ALTER TABLE memories
                ADD COLUMN fact_key TEXT
            """)

        cursor.execute("""
            SELECT memory_id, topic
            FROM memories
            WHERE fact_key IS NULL OR fact_key = ''
        """)

        old_memories = cursor.fetchall()

        for memory in old_memories:

            key = normalize_fact_key(memory["topic"])

            cursor.execute("""
                UPDATE memories
                SET fact_key = ?
                WHERE memory_id = ?
            """, (key, memory["memory_id"]))

        conn.commit()

    finally:
        conn.close()


# ==========================================
# TEMPORAL QUESTION DETECTION
# ==========================================

def detect_temporal_question(question):

    q = question.lower()

    history_words = [
        "previous", "previously", "before",
        "earlier", "past", "used to",
        "old", "history", "changed", "first"
    ]

    current_words = [
        "current", "currently", "now",
        "latest", "present", "today"
    ]

    asks_history = any(word in q for word in history_words)
    asks_current = any(word in q for word in current_words)

    return asks_history, asks_current


# ==========================================
# PREFERENCE DETECTION
# ==========================================

def detect_preference_relations(memories):

    preferences = []

    patterns = [
        r"prefer(?:s|red|ring)?\s+(?:using\s+)?(.+?)\s+instead of\s+(.+)",
        r"prefer(?:s|red|ring)?\s+(?:using\s+)?(.+?)\s+over\s+(.+)",
        r"choose\s+(.+?)\s+instead of\s+(.+)",
        r"use\s+(.+?)\s+instead of\s+(.+)",
        r"like\s+(.+?)\s+instead of\s+(.+)"
    ]

    for memory in memories:

        content = str(memory.get("content") or "").strip()
        text = content.lower()

        for pattern in patterns:

            match = re.search(pattern, text)

            if match:

                preferred = match.group(1).strip()
                avoided = match.group(2).strip()

                preferred = re.sub(r"[.!?,;]+$", "", preferred)
                avoided = re.sub(r"[.!?,;]+$", "", avoided)

                preferences.append({
                    "preferred": preferred,
                    "avoided": avoided,
                    "source": content,
                    "memory_id": memory["memory_id"],
                    "is_active": memory.get("is_active", 1)
                })

                break

    # Latest preference first
    preferences.sort(
        key=lambda item: (
            bool(item["is_active"]),
            item["memory_id"]
        ),
        reverse=True
    )

    return preferences


# ==========================================
# MEMORY RETRIEVAL
# ==========================================

def retrieve_memories(question, limit=10):

    ensure_memory_schema()

    stop_words = {
        "how", "can", "i", "my", "the", "a", "an",
        "is", "are", "do", "does", "what", "where",
        "when", "why", "to", "for", "of", "in",
        "on", "and", "with", "me", "it", "this",
        "did", "have", "had", "was", "were",
        "am", "be", "become", "want", "who",
        "which", "tell", "about"
    }

    words = re.findall(
        r"\b[a-zA-Z0-9_]+\b",
        question.lower()
    )

    keywords = list(dict.fromkeys(
        word for word in words
        if word not in stop_words and len(word) > 2
    ))

    asks_history, asks_current = detect_temporal_question(question)

    conn = get_connection()

    try:

        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                memory_id,
                content,
                topic,
                importance,
                is_active,
                created_at,
                fact_key
            FROM memories
        """)

        all_memories = [
            dict(row) for row in cursor.fetchall()
        ]

    finally:
        conn.close()

    ranked_memories = []

    for memory in all_memories:

        content = str(memory.get("content") or "").lower()
        topic = str(memory.get("topic") or "").lower()
        fact_key = str(memory.get("fact_key") or "").lower()

        is_active = memory.get("is_active", 1)

        if not asks_history and not is_active:
            continue

        score = sum(
            1
            for keyword in keywords
            if (
                keyword in content
                or keyword in topic
                or keyword in fact_key
            )
        )

        if score > 0:

            memory["_score"] = score
            ranked_memories.append(memory)

    # Include preference memories for preference questions.
    preference_question = any(
        word in question.lower()
        for word in [
            "prefer", "preference", "avoid",
            "framework", "instead of"
        ]
    )

    if preference_question:

        for memory in all_memories:

            if not asks_history and not memory.get("is_active", 1):
                continue

            content = str(memory.get("content") or "").lower()

            if (
                "prefer" in content
                or "instead of" in content
                or " over " in content
            ):

                if not any(
                    item["memory_id"] == memory["memory_id"]
                    for item in ranked_memories
                ):

                    memory["_score"] = 1
                    ranked_memories.append(memory)

    if asks_history:

        ranked_memories.sort(
            key=lambda memory: (
                str(memory.get("created_at") or ""),
                memory["memory_id"]
            )
        )

    else:

        ranked_memories.sort(
            key=lambda memory: (
                bool(memory.get("is_active")),
                memory.get("_score", 0),
                memory.get("importance", 1),
                str(memory.get("created_at") or "")
            ),
            reverse=True
        )

    return ranked_memories[:limit]


# ==========================================
# CONTEXT RECONSTRUCTION
# ==========================================

def reconstruct_context(memories):

    if not memories:
        return "No relevant memories were found."

    context = []

    for memory in memories:

        status = (
            "CURRENT"
            if memory.get("is_active")
            else "HISTORICAL"
        )

        context.append(
            f"Memory ID: {memory['memory_id']}\n"
            f"Status: {status}\n"
            f"Topic: {memory['topic']}\n"
            f"Fact Key: {memory.get('fact_key') or 'Unknown'}\n"
            f"Created: {memory.get('created_at') or 'Unknown'}\n"
            f"Importance: {memory.get('importance', 1)}/5\n"
            f"Memory: {memory['content']}"
        )

    return "\n\n".join(context)


# ==========================================
# AI ANSWER GENERATION
# ==========================================

def generate_answer(
    question,
    context,
    conversation_history="",
    preferences=None
):

    preferences = preferences or []

    preference_context = "No explicit preference relationship detected."

    if preferences:

        preference_lines = []

        for item in preferences:

            preference_lines.append(
                f"Preferred option: {item['preferred']}\n"
                f"Avoided alternative: {item['avoided']}\n"
                f"Original memory: {item['source']}"
            )

        preference_context = "\n\n".join(preference_lines)

    prompt = f"""
You are EverRecall, an AI assistant with persistent and versioned memory.

RETRIEVED MEMORIES:
{context}

DETECTED PREFERENCE RELATIONSHIPS:
{preference_context}

PREVIOUS CONVERSATION:
{conversation_history}

CURRENT USER QUESTION:
{question}

IMPORTANT RULES:

1. CURRENT means the latest stored information.

2. HISTORICAL means information stored earlier
   that is no longer the current value.

3. Never describe a historical value as current.

4. When the user asks about previous and current
   information, clearly separate the two.

5. When the user asks what changed, explain
   the progression from old to new.

6. Use creation dates to establish chronology
   when available.

7. Do not invent missing information.

8. If historical information is unavailable,
   clearly mention that.

9. If multiple unrelated projects or facts are
   retrieved, do not confuse them.

10. Understand preference relationships correctly.

11. VERY IMPORTANT PREFERENCE RULE:

If a stored memory says:
"I prefer using PyTorch instead of TensorFlow
for machine learning projects"

You MUST interpret it as:

Preferred framework: PyTorch
Avoided framework: TensorFlow

The phrase "instead of" means the first option
is preferred and the second option is the alternative
the user does not prefer.

Similarly:
"I prefer Python over Java"
means Python is preferred and Java is the alternative.

12. Do not say that no framework is avoided when
the stored memory explicitly says "instead of".

13. If the user asks for only one answer,
give only one answer.

14. Keep answers simple, direct and accurate.

EXAMPLE FORMAT:

Preferred framework: PyTorch
Avoided framework: TensorFlow

Only use information supported by the memories.
"""

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are EverRecall. Distinguish current facts "
                    "from historical facts and correctly interpret "
                    "stored preferences."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.1,
        max_completion_tokens=600
    )

    return response.choices[0].message.content.strip()


# ==========================================
# MAIN MEMORY ANSWERING FUNCTION
# ==========================================

def answer_with_memory(
    question,
    conversation_history=""
):

    memories = retrieve_memories(question)

    context = reconstruct_context(memories)

    preferences = detect_preference_relations(memories)

    if not memories:

        answer = (
            "I couldn't find relevant information "
            "in your stored memories. "
            "Could you provide more details?"
        )

    else:

        answer = generate_answer(
            question,
            context,
            conversation_history,
            preferences
        )

    return {
        "memories": memories,
        "context": context,
        "answer": answer
    }


# ==========================================
# TESTING
# ==========================================

if __name__ == "__main__":

    question = (
        "Which machine learning framework do I prefer "
        "and which framework do I avoid?"
    )

    print("\nEVERRECALL MEMORY RETRIEVAL")
    print("=" * 55)

    try:

        result = answer_with_memory(question)

        print("\nUSER QUESTION:")
        print(question)

        print("\nRETRIEVED MEMORIES:")

        for memory in result["memories"]:

            status = (
                "CURRENT"
                if memory.get("is_active")
                else "HISTORICAL"
            )

            print(
                f"\n[{status}] "
                f"[{memory['topic']}] "
                f"{memory['content']}"
            )

        print("\nRECONSTRUCTED CONTEXT:")
        print(result["context"])

        print("\nAI RESPONSE:")
        print(result["answer"])

        print("\nRetrieval completed successfully!")

    except Exception as error:

        print("\nRetrieval failed:", error)
