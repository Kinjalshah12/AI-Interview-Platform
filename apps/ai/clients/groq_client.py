import os

from groq import Groq


def get_groq_client() -> Groq:
    """
    Build and return a configured Groq client.

    Reads GROQ_API_KEY from the environment, which is loaded once
    at Django startup via load_dotenv() in settings.py.

    Raises:
        ValueError: if GROQ_API_KEY is not set.
    """
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise ValueError("GROQ_API_KEY is not configured")

    return Groq(api_key=api_key)
