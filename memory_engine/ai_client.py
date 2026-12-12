
import os
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq

# Load environment variables
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Initialize Groq
api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    raise ValueError("GROQ_API_KEY not found in .env file")

client = Groq(api_key=api_key)

MODEL = "openai/gpt-oss-20b"


def get_ai_response(user_message, memories=None, history=None):

    # Prepare previous memories
    memory_context = ""

    if memories:
        memory_context = "\n".join(
            [f"- {memory}" for memory in memories]
        )

    system_prompt = f"""
    You are EverRecall, an intelligent AI assistant.

    Use the following stored memories to understand
    the user's previous conversations.

    STORED MEMORIES:
    {memory_context}

    Give helpful, accurate and simple answers.
    Maintain continuity across conversations.
    If information is not available, do not invent it.
    """

    messages = [
        {"role": "system", "content": system_prompt}
    ]

    if history:
        messages.extend(history)

    messages.append({
        "role": "user",
        "content": user_message
    })

    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=0.3,
        max_completion_tokens=500
    )

    return response.choices[0].message.content


if __name__ == "__main__":

    print("Testing EverRecall AI...")

    answer = get_ai_response(
        "Hello! What is EverRecall?"
    )

    print("\nAI Response:")
    print(answer)

    print("\nAI connection successful!")
