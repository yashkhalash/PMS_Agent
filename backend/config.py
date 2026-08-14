import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Settings:
    PMS_POLICY_URL: str = os.getenv(
        "PMS_POLICY_URL",
        "https://pms1.nyusoft.in"
    )
    PMS_USERNAME: str = os.getenv("PMS_USERNAME", "")
    PMS_PASSWORD: str = os.getenv("PMS_PASSWORD", "")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
    # Groq offers a free, OpenAI-compatible API. Get a free key at https://console.groq.com/keys
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    CHROMA_PATH: str = os.getenv("CHROMA_PATH", "./data/chroma")
    COLLECTION_NAME: str = os.getenv("COLLECTION_NAME", "nyusoft_policies")

settings = Settings()
