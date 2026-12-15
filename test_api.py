
import os
from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables
load_dotenv()

api_key = os.getenv("GROQ_API_KEY")
model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

if not api_key:
    raise ValueError("GROQ_API_KEY not found in .env")

# Connect to Groq using the OpenAI-compatible API
client = OpenAI(
    api_key=api_key,
    base_url="https://api.groq.com/openai/v1"
)

def test_connection():
    print("Connecting to Groq AI...")

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": "Reply with exactly: Nexus AI connection successful."
                }
            ],
            temperature=0
        )

        print("\nSUCCESS!")
        print(response.choices[0].message.content)

    except Exception as error:
        print("\nAPI CONNECTION FAILED")
        print("Error:", error)


if __name__ == "__main__":
    test_connection()
