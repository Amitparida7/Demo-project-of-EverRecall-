
import os
from dotenv import load_dotenv
from groq import Groq

# Load API key from .env
load_dotenv()

api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    print("ERROR: Groq API key not found!")
    print("Check your .env file.")
    raise SystemExit(1)

try:
    # Connect to Groq
    client = Groq(api_key=api_key)

    print("Connecting to Groq...")

    # Send a test message
    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {
                "role": "user",
                "content": "Hello! Introduce yourself in one sentence."
            }
        ],
        temperature=0.3,
        max_completion_tokens=100
    )

    print("\nSUCCESS! Groq connection established.")
    print("\nAI Response:")
    print(response.choices[0].message.content)

    print("\nModel:", response.model)

except Exception as error:
    print("\nGroq connection failed.")
    print("Error:", str(error))
