"""
Interview domain models.

The chain:

    User
     └── InterviewSession        (one session per attempt)
              ├── role            "Python Backend Developer"
              ├── experience_level "1-2 years"
              ├── difficulty       easy / medium / hard
              ├── status           draft → in_progress → completed
              └── Question         (questions belonging to this session)
                      └── UserAnswer      (the candidate's answer)
                               └── Evaluation   (score + feedback, filled by AI in Phase 2)

Why is Question linked to InterviewSession and NOT globally?
    A question can be reused across sessions, but its context (order,
    whether it was answered, which session it belongs to) is per-session.
    We use a M2M-style through relationship: Question has a FK to
    InterviewSession to keep it simple for Phase 1.

Why is UserAnswer separate from Question?
    Question is the prompt — it exists whether or not the candidate
    answered it.  UserAnswer is the candidate's response and may not
    exist at all (skipped question).  Separating them lets us query
    "how many questions were left unanswered?" cleanly.

Why is Evaluation separate from UserAnswer?
    Evaluation will be populated asynchronously by AI (Phase 2+).
    Keeping it separate means UserAnswer is always immediately writable
    without waiting for AI, and we can re-evaluate without touching the
    original answer.
"""
from django.conf import settings
from django.db import models


# ---------------------------------------------------------------------------
# Choices — defined as classes so they are reusable in serializers/views
# ---------------------------------------------------------------------------

class ExperienceLevel(models.TextChoices):
    JUNIOR = "junior", "Junior (0-1 years)"
    MID    = "mid",    "Mid (1-3 years)"
    SENIOR = "senior", "Senior (3-6 years)"
    LEAD   = "lead",   "Lead (6+ years)"


class Difficulty(models.TextChoices):
    EASY   = "easy",   "Easy"
    MEDIUM = "medium", "Medium"
    HARD   = "hard",   "Hard"


class SessionStatus(models.TextChoices):
    DRAFT       = "draft",       "Draft"
    IN_PROGRESS = "in_progress", "In Progress"
    COMPLETED   = "completed",   "Completed"
    CANCELLED   = "cancelled",   "Cancelled"


class QuestionType(models.TextChoices):
    THEORETICAL = "theoretical", "Theoretical"
    PRACTICAL   = "practical",   "Practical"
    BEHAVIORAL  = "behavioral",  "Behavioral"
    SYSTEM_DESIGN = "system_design", "System Design"


class EvaluationStatus(models.TextChoices):
    PENDING    = "pending",    "Pending"        # waiting for AI
    PROCESSING = "processing", "Processing"     # AI is working (Phase 6)
    DONE       = "done",       "Done"           # AI finished
    FAILED     = "failed",     "Failed"         # AI error


# ---------------------------------------------------------------------------
# InterviewSession
# ---------------------------------------------------------------------------

class InterviewSession(models.Model):
    """
    Represents one interview attempt by a user.

    A user can have many sessions.  Each session targets a specific role
    at a specific experience level and difficulty.

    The `skills` field stores a JSON list, e.g. ["Python", "Django", "PostgreSQL"].
    We use JSONField here so Phase 4/5 can evolve it into structured data
    (skill + weight) without a migration-heavy schema change.
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="interview_sessions",
    )

    # What the session is about
    role             = models.CharField(max_length=255)
    experience_level = models.CharField(max_length=20, choices=ExperienceLevel.choices, default=ExperienceLevel.MID)
    difficulty       = models.CharField(max_length=10, choices=Difficulty.choices, default=Difficulty.MEDIUM)
    skills           = models.JSONField(default=list, blank=True)   # ["Python", "Django"]

    # Lifecycle
    status     = models.CharField(max_length=20, choices=SessionStatus.choices, default=SessionStatus.DRAFT)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at   = models.DateTimeField(null=True, blank=True)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "interview_sessions"
        verbose_name = "Interview Session"
        verbose_name_plural = "Interview Sessions"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.email} — {self.role} ({self.status})"


# ---------------------------------------------------------------------------
# Question
# ---------------------------------------------------------------------------

class Question(models.Model):
    """
    A single interview question belonging to a session.

    `expected_answer` holds the model/correct answer.  In Phase 1 this is
    filled manually; in Phase 2 it will be generated by AI.

    `order` lets us present questions in a deterministic sequence.
    """
    session = models.ForeignKey(
        InterviewSession,
        on_delete=models.CASCADE,
        related_name="questions",
    )

    text            = models.TextField()
    question_type   = models.CharField(max_length=20, choices=QuestionType.choices, default=QuestionType.THEORETICAL)
    expected_answer = models.TextField(blank=True)   # model answer / rubric
    order           = models.PositiveIntegerField(default=0)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "questions"
        verbose_name = "Question"
        verbose_name_plural = "Questions"
        ordering = ["order", "created_at"]

    def __str__(self):
        snippet = self.text[:60] + ("..." if len(self.text) > 60 else "")
        return f"Q{self.order}: {snippet}"


# ---------------------------------------------------------------------------
# UserAnswer
# ---------------------------------------------------------------------------

class UserAnswer(models.Model):
    """
    The candidate's response to a specific question.

    One-to-one with Question: each question has at most one answer per
    session (the question already belongs to one session).

    `time_taken_seconds` is optional now; in Phase 6 the frontend will
    track elapsed time and send it here.
    """
    question = models.OneToOneField(
        Question,
        on_delete=models.CASCADE,
        related_name="user_answer",
    )

    answer_text        = models.TextField()
    time_taken_seconds = models.PositiveIntegerField(null=True, blank=True)

    # Timestamps
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "user_answers"
        verbose_name = "User Answer"
        verbose_name_plural = "User Answers"

    def __str__(self):
        return f"Answer to Q{self.question.order} — session {self.question.session_id}"


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

class Evaluation(models.Model):
    """
    AI-generated evaluation of a UserAnswer.

    Phase 1: created with status=pending, score=null, feedback=null.
    Phase 2: AI fills score (0-10), feedback, strengths, improvements.

    We store strengths/improvements as JSONField (list of strings) so
    the AI can return structured data and the frontend can render bullets.

    `score` is a DecimalField 0.00–10.00 for precision.
    """
    answer = models.OneToOneField(
        UserAnswer,
        on_delete=models.CASCADE,
        related_name="evaluation",
    )

    status      = models.CharField(max_length=20, choices=EvaluationStatus.choices, default=EvaluationStatus.PENDING)
    score       = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)   # 0.00 – 10.00
    feedback    = models.TextField(blank=True)
    strengths   = models.JSONField(default=list, blank=True)    # ["Good explanation of X"]
    improvements = models.JSONField(default=list, blank=True)   # ["Could mention Y"]

    # Phase 2+: which AI model produced this evaluation
    ai_model_used = models.CharField(max_length=100, blank=True)

    evaluated_at = models.DateTimeField(null=True, blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "evaluations"
        verbose_name = "Evaluation"
        verbose_name_plural = "Evaluations"

    def __str__(self):
        return f"Eval for answer {self.answer_id} — score: {self.score or 'pending'}"
