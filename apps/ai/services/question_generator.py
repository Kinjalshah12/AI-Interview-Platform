import json
import re
import unicodedata

from apps.ai.clients.groq_client import get_groq_client

_VALID_TYPES = {"theoretical", "practical", "behavioral", "system_design"}

# Map common Unicode typographic characters to plain ASCII equivalents
# before falling back to NFKD normalisation.
_UNICODE_REPLACEMENTS = str.maketrans(
    {
        "\u2011": "-",   # non-breaking hyphen
        "\u2012": "-",   # figure dash
        "\u2013": "-",   # en dash
        "\u2014": "-",   # em dash
        "\u2015": "-",   # horizontal bar
        "\u2018": "'",   # left single quotation mark
        "\u2019": "'",   # right single quotation mark
        "\u201a": ",",   # single low-9 quotation mark
        "\u201c": '"',   # left double quotation mark
        "\u201d": '"',   # right double quotation mark
        "\u2026": "...", # horizontal ellipsis
        "\u00a0": " ",   # non-breaking space
        "\u200b": "",    # zero-width space
        "\u200c": "",    # zero-width non-joiner
        "\u200d": "",    # zero-width joiner
        "\ufeff": "",    # BOM
    }
)


def _sanitize(text: str) -> str:
    """
    Normalise a string so it is safe to store in a WIN1252-encoded PostgreSQL
    database.  Steps:
      1. Apply known typographic-character substitutions.
      2. NFKD-normalise and drop combining marks.
      3. Encode to WIN1252, replacing anything still unmappable with '?'.
      4. Decode back to str.
    """
    text = text.translate(_UNICODE_REPLACEMENTS)
    # NFKD decomposes characters; the encode/ignore then removes combining marks
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("win_1252", errors="replace").decode("win_1252")
    return text


def generate_questions(
    role: str,
    difficulty: str,
    question_count: int,
    skills: list[str] | None = None,
    experience_level: str = "",
) -> list[dict]:
    """
    Call the AI model and return a list of structured question dicts.

    Each dict has:
        text            (str)  — the question text
        question_type   (str)  — one of theoretical / practical / behavioral / system_design
        expected_answer (str)  — a model/reference answer

    Raises:
        ValueError: if the AI response cannot be parsed into the expected structure.
    """
    client = get_groq_client()

    skills_str = ", ".join(skills) if skills else role
    experience_str = f" at {experience_level} level" if experience_level else ""

    prompt = f"""
You are an expert technical interviewer.

Generate exactly {question_count} interview questions for a {role}{experience_str} role.
Difficulty: {difficulty}
Skills to cover: {skills_str}

Return ONLY a valid JSON array (no markdown, no explanation).
Each element must have these exact keys:
  - "text": the interview question (string)
  - "question_type": one of "theoretical", "practical", "behavioral", "system_design"
  - "expected_answer": a concise model answer or evaluation rubric (string)

Example format:
[
  {{
    "text": "What is the difference between a list and a tuple in Python?",
    "question_type": "theoretical",
    "expected_answer": "Lists are mutable; tuples are immutable. ..."
  }}
]
"""

    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an expert technical interviewer. "
                    "Always respond with valid JSON only — no markdown fences, no commentary."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        temperature=0.7,
    )

    raw = response.choices[0].message.content.strip()

    # Strip markdown code fences if the model adds them despite instructions
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    try:
        questions = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"AI returned non-JSON response: {raw[:200]}") from exc

    if not isinstance(questions, list):
        raise ValueError("AI response is not a JSON array.")

    validated = []
    for i, q in enumerate(questions):
        if not isinstance(q, dict):
            raise ValueError(f"Question at index {i} is not an object.")
        text = str(q.get("text", "")).strip()
        question_type = str(q.get("question_type", "theoretical")).strip().lower()
        expected_answer = str(q.get("expected_answer", "")).strip()

        if not text:
            raise ValueError(f"Question at index {i} has empty text.")
        if question_type not in _VALID_TYPES:
            question_type = "theoretical"

        validated.append(
            {
                "text": _sanitize(text),
                "question_type": question_type,
                "expected_answer": _sanitize(expected_answer),
            }
        )

    return validated