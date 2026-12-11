import os
from pathlib import Path

from dotenv import load_dotenv
from elevenlabs import ElevenLabs


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

api_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
agent_id = os.getenv("ELEVENLABS_AGENT_ID", "").strip()

if not api_key:
    raise SystemExit("ELEVENLABS_API_KEY is not set in .env or the environment")
if not agent_id:
    raise SystemExit("ELEVENLABS_AGENT_ID is not set in .env or the environment")

client = ElevenLabs(api_key=api_key)
client.conversational_ai.agents.update(
    agent_id=agent_id,
    conversation_config={
        "agent": {
            "first_message": (
                "Thank you for calling customer support! "
                "How can I help you today?"
            )
        }
    },
)

print(f"Updated the first message for ElevenLabs agent {agent_id}.")
