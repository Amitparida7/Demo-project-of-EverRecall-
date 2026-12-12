
import os
from pathlib import Path

import tiktoken
from dotenv import load_dotenv
from groq import Groq

# Load environment variables
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

API_KEY = os.getenv("GROQ_API_KEY")

if not API_KEY:
    raise ValueError("GROQ_API_KEY not found in .env")

client = Groq(api_key=API_KEY)

MODEL = "openai/gpt-oss-20b"


def count_tokens(text):
    """Estimate the number of tokens using tiktoken."""

    encoding = tiktoken.get_encoding("cl100k_base")
    return len(encoding.encode(text))


def compress_conversation(conversation):
    """
    Compress a long conversation while preserving
    important facts and requirements.
    """

    original_tokens = count_tokens(conversation)

    prompt = f"""
You are the Memory Compression Engine of EverRecall.

Your task is to compress the following conversation.

Rules:
1. Preserve important facts and technical details.
2. Preserve project names, technologies and requirements.
3. Never invent new information.
4. Remove repetition and unnecessary wording.
5. Do not remove important constraints or decisions.
6. Keep the original meaning.
7. Return only the compressed context.

CONVERSATION:

{conversation}
"""

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": "You are a precise conversation compression engine."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.1,
        max_completion_tokens=1000
    )

    compressed_text = response.choices[0].message.content.strip()

    compressed_tokens = count_tokens(compressed_text)

    tokens_saved = original_tokens - compressed_tokens

    if original_tokens > 0:
        reduction = (tokens_saved / original_tokens) * 100
    else:
        reduction = 0

    return {
        "original_text": conversation,
        "compressed_text": compressed_text,
        "original_tokens": original_tokens,
        "compressed_tokens": compressed_tokens,
        "tokens_saved": tokens_saved,
        "reduction_percentage": round(reduction, 2)
    }


if __name__ == "__main__":

    sample_conversation = """
    I am developing an expense tracker using Python and Flask.
    I have selected PostgreSQL as my database.
    I want to generate monthly expense reports.
    I also want charts to display expenses.
    Users should be able to filter expenses by category.
    I want to track monthly savings.
    I have decided to use Flask for the backend.
    """

    print("\nEVERRECALL MEMORY COMPRESSION ENGINE")
    print("=" * 50)

    try:
        result = compress_conversation(sample_conversation)

        print("\nBEFORE COMPRESSION:")
        print(result["original_text"])

        print("\nAFTER COMPRESSION:")
        print(result["compressed_text"])

        print("\nCOMPRESSION STATISTICS")
        print("-" * 35)

        print("Original Tokens:",
              result["original_tokens"])

        print("Compressed Tokens:",
              result["compressed_tokens"])

        print("Tokens Saved:",
              result["tokens_saved"])

        print("Reduction:",
              str(result["reduction_percentage"]) + "%")

        print("\nCompression completed successfully!")

    except Exception as error:
        print("\nCompression failed:", error)
