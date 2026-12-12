
import os
import json
import re
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from database.db import get_connection

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

API_KEY = os.getenv("GROQ_API_KEY")

if not API_KEY:
    raise ValueError("GROQ_API_KEY not found. Check your .env file.")

client = Groq(api_key=API_KEY)
MODEL = "openai/gpt-oss-20b"


def normalize_fact_key(value):
    """Convert a topic or fact key into a consistent identifier."""
    value = str(value or "general").strip().lower()
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_") or "general"


def ensure_memory_schema():
    """
    Add fact_key if it does not already exist.
    Existing memories are preserved.
    """
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(memories)")
        columns = [row["name"] for row in cursor.fetchall()]

        if "fact_key" not in columns:
            cursor.execute(
                "ALTER TABLE memories ADD COLUMN fact_key TEXT"
            )

        # Give older memories a key based on their topic.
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


def classify_conversation(conversation):
    """
    Extract information and identify whether it updates
    an existing fact or introduces a new fact.
    """

    prompt = f"""
You are the Memory Extraction Engine of EverRecall.

Analyze the conversation and divide it into meaningful
information units.

Use exactly three decisions:

1. KEEP:
Preserve critical information word-for-word.

2. SUMMARIZE:
Convert lengthy information into a short, meaningful memory.

3. DISCARD:
Ignore greetings, repeated questions and irrelevant content.

For every information unit, return these fields:

- original_content
- decision
- memory_content
- topic
- fact_key
- importance
- reason

IMPORTANT TEMPORAL MEMORY RULES:

1. Use a stable fact_key for information that describes
   the same changing fact.

2. Example:
   "I want to become a Software Engineer"
   "My goal is now Machine Learning Engineer"
   "I now want to become an AI Engineer"

   All three must use:
   fact_key = "career_goal"

3. Do not use the same fact_key for unrelated facts.

4. When a user clearly changes or updates an earlier fact,
   extract the new fact as KEEP or SUMMARIZE.
   The application will preserve the old value as history
   and mark the new value as current.

5. Do not treat a question as a new fact.

6. Do not invent previous values or assume an update
   unless the conversation clearly says so.

Return ONLY valid JSON in this format:

{{
  "memories": [
    {{
      "original_content": "I now want to become an AI Engineer.",
      "decision": "SUMMARIZE",
      "memory_content": "My long-term career goal is to become an AI Engineer.",
      "topic": "Career Goal",
      "fact_key": "career_goal",
      "importance": 5,
      "reason": "This updates the user's previously stated career goal."
    }}
  ]
}}

Rules:
- Do not invent information.
- Do not combine unrelated facts.
- KEEP must preserve original wording.
- SUMMARIZE must preserve important meaning.
- DISCARD must have empty memory_content.
- Importance must be between 1 and 5.
- Every decision must have a clear reason.
- Include all meaningful information.

CONVERSATION:
{conversation}
"""

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a precise memory extraction system. "
                    "Return valid JSON only."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.1,
        max_completion_tokens=2000
    )

    result = response.choices[0].message.content.strip()

    result = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        result,
        flags=re.IGNORECASE
    )

    data = json.loads(result)

    if not isinstance(data.get("memories"), list):
        raise ValueError("Invalid response: memories list missing.")

    return data["memories"]


def save_memories(memories):
    """
    Save every decision.

    When a new fact updates an existing fact with the same
    fact_key, old memories become inactive but remain stored.
    """

    ensure_memory_schema()

    conn = get_connection()
    cursor = conn.cursor()

    saved_count = 0

    try:
        for item in memories:

            decision = str(item.get("decision", "")).upper()

            if decision not in ["KEEP", "SUMMARIZE", "DISCARD"]:
                continue

            original = str(
                item.get("original_content", "")
            ).strip()

            memory_content = str(
                item.get("memory_content", "")
            ).strip()

            topic = str(
                item.get("topic", "General")
            ).strip()

            reason = str(
                item.get("reason", "")
            ).strip()

            fact_key = normalize_fact_key(
                item.get("fact_key") or topic
            )

            if not original:
                continue

            try:
                importance = int(item.get("importance", 1))
            except (ValueError, TypeError):
                importance = 1

            importance = max(1, min(5, importance))

            # Record every decision, including DISCARD.
            cursor.execute("""
                INSERT INTO memory_decisions
                (original_content, decision, reason, topic)
                VALUES (?, ?, ?, ?)
            """, (original, decision, reason, topic))

            if decision in ["KEEP", "SUMMARIZE"] and memory_content:

                # Preserve older memories but mark them inactive.
                cursor.execute("""
                    UPDATE memories
                    SET is_active = 0
                    WHERE fact_key = ?
                      AND is_active = 1
                """, (fact_key,))

                # Insert the latest value as current.
                cursor.execute("""
                    INSERT INTO memories
                    (content, topic, importance, source, is_active, fact_key)
                    VALUES (?, ?, ?, ?, 1, ?)
                """, (
                    memory_content,
                    topic,
                    importance,
                    "conversation",
                    fact_key
                ))

                saved_count += 1

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

    return saved_count


def process_conversation(conversation):
    memories = classify_conversation(conversation)
    saved_count = save_memories(memories)

    return memories, saved_count


if __name__ == "__main__":

    sample_conversation = """
    My career goal was to become a Software Engineer.
    Later, I wanted to become a Machine Learning Engineer.
    Now I want to become an AI Engineer.
    """

    print("\nEverRecall Temporal Memory Extraction")
    print("=" * 45)

    try:
        results, saved = process_conversation(sample_conversation)

        for item in results:
            print("\nDecision:", item["decision"])
            print("Original:", item["original_content"])
            print("Memory:", item["memory_content"])
            print("Topic:", item["topic"])
            print("Fact key:", item.get("fact_key"))
            print("Reason:", item["reason"])
            print("-" * 45)

        print("\nExtraction completed!")
        print("Useful memories stored:", saved)

    except Exception as error:
        print("\nExtraction failed:", error)
