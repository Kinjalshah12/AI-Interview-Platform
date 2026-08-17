from apps.ai.clients.groq_client import get_groq_client


def generate_questions(
    topic: str,
    difficulty: str,
    question_count: int,
    description: str = "",
):
    client = get_groq_client()

    prompt = f"""
Generate {question_count} {difficulty} level questions about:

Topic: {topic}

Additional context:
{description or "No additional context provided."}

Return the questions as a numbered list.
"""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an expert question generator. "
                    "Generate clear, relevant, and accurate questions."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        temperature=0.7,
    )

    return response.choices[0].message.content