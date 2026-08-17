import os
import sys
import django

# Ensure the project root is on sys.path so Interview_Platform package is found
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "Interview_Platform.settings"
)

django.setup()

from apps.ai.services.question_generator import generate_questions


questions = generate_questions(
    topic="React",
    difficulty="medium",
    question_count=2,
    description="random questions for junior developer",
)

print(questions)