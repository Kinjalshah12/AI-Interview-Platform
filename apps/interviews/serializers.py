"""
Interview serializers.

One serializer per model, plus a few purpose-specific variants:

    EvaluationSerializer            — read-only, returned inside results
    UserAnswerSerializer            — read (nested eval) + write (submit answer)
    QuestionSerializer              — read (nested answer+eval) + write (add question)
    InterviewSessionSerializer      — list/create (shallow)
    InterviewSessionDetailSerializer — retrieve (full nested tree)
    SubmitAnswerSerializer          — focused write serializer for POST /questions/{id}/answer/
    InterviewResultsSerializer      — read-only summary for GET /interviews/{id}/results/

Design principles used here:
-  Separate read vs write serializers where the shapes differ significantly.
   This avoids a single serializer that does too much and is hard to reason about.
-  Nested reads are read_only=True so we never accidentally write to child
   models through a parent serializer.
-  `session` and `question` FKs are set from the URL in the view
   (via `perform_create`), never from request body — prevents object
   injection attacks.
-  `user` is always set from request.user in the view, never from body.
"""
from decimal import Decimal
from rest_framework import serializers

from .models import (
    Difficulty,
    EvaluationStatus,
    ExperienceLevel,
    Evaluation,
    InterviewSession,
    Question,
    QuestionType,
    SessionStatus,
    UserAnswer,
)


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

class EvaluationSerializer(serializers.ModelSerializer):
    """
    Read-only.  Returned nested inside UserAnswerSerializer.

    In Phase 1: status=pending, score=null, feedback/strengths/improvements empty.
    In Phase 2: AI populates these fields asynchronously.
    """
    class Meta:
        model = Evaluation
        fields = [
            "id",
            "status",
            "score",
            "feedback",
            "strengths",
            "improvements",
            "ai_model_used",
            "evaluated_at",
            "created_at",
        ]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# UserAnswer
# ---------------------------------------------------------------------------

class UserAnswerSerializer(serializers.ModelSerializer):
    """
    Read representation of a submitted answer.
    Includes the nested evaluation (may be None if not yet evaluated).
    """
    evaluation = EvaluationSerializer(read_only=True)

    class Meta:
        model = UserAnswer
        fields = [
            "id",
            "answer_text",
            "time_taken_seconds",
            "submitted_at",
            "evaluation",
        ]
        read_only_fields = fields


class SubmitAnswerSerializer(serializers.ModelSerializer):
    """
    Write serializer for POST /api/questions/{id}/answer/

    Accepts:
        {
            "answer_text": "select_related performs SQL JOINs ...",
            "time_taken_seconds": 90          # optional
        }

    The view:
        1. Creates UserAnswer with question set from the URL param
        2. Creates a pending Evaluation automatically
    """
    class Meta:
        model = UserAnswer
        fields = ["answer_text", "time_taken_seconds"]

    def validate_answer_text(self, value):
        if not value.strip():
            raise serializers.ValidationError("Answer text cannot be blank.")
        return value

    def create(self, validated_data):
        question = self.context["question"]

        # Guard: one answer per question
        if hasattr(question, "user_answer"):
            raise serializers.ValidationError("This question has already been answered.")

        answer = UserAnswer.objects.create(question=question, **validated_data)

        # Immediately create a pending evaluation slot.
        # Phase 2 will fill this in with real AI feedback.
        Evaluation.objects.create(
            answer=answer,
            status=EvaluationStatus.PENDING,
        )

        return answer


# ---------------------------------------------------------------------------
# Question
# ---------------------------------------------------------------------------

class QuestionSerializer(serializers.ModelSerializer):
    """
    Read representation — full detail including the user's answer + evaluation.
    Used inside InterviewSessionDetailSerializer and GET /interviews/{id}/questions/
    """
    user_answer = UserAnswerSerializer(read_only=True)

    class Meta:
        model = Question
        fields = [
            "id",
            "text",
            "question_type",
            "expected_answer",
            "order",
            "user_answer",
            "created_at",
        ]
        read_only_fields = fields


class AddQuestionSerializer(serializers.ModelSerializer):
    """
    Write serializer for POST /api/interviews/{id}/questions/

    Accepts:
        {
            "text": "What is select_related?",
            "question_type": "theoretical",
            "expected_answer": "select_related performs SQL JOINs...",  # optional
            "order": 1                                                    # optional
        }

    `session` is injected by the view via context — it is never taken from
    the request body.
    """
    class Meta:
        model = Question
        fields = ["id", "text", "question_type", "expected_answer", "order"]
        read_only_fields = ["id"]

    def validate_text(self, value):
        if not value.strip():
            raise serializers.ValidationError("Question text cannot be blank.")
        return value

    def create(self, validated_data):
        session = self.context["session"]
        return Question.objects.create(session=session, **validated_data)


# ---------------------------------------------------------------------------
# GenerateQuestions — input for POST /api/interviews/{id}/questions/generate/
# ---------------------------------------------------------------------------

class GenerateQuestionsSerializer(serializers.Serializer):
    """
    Input-only serializer for the AI question generation endpoint.

    Accepts an optional `question_count` (1–20, default 5).
    """
    question_count = serializers.IntegerField(min_value=1, max_value=20, default=5)


# ---------------------------------------------------------------------------
# InterviewSession — List / Create
# ---------------------------------------------------------------------------

class InterviewSessionSerializer(serializers.ModelSerializer):
    """
    Shallow serializer used for:
        GET  /api/interviews/         (list)
        POST /api/interviews/         (create)

    On create: user is injected from request.user in the view.

    `question_count` is a read-only computed field so the list view
    is immediately useful without loading the full nested tree.
    """
    question_count = serializers.SerializerMethodField()

    class Meta:
        model = InterviewSession
        fields = [
            "id",
            "role",
            "experience_level",
            "difficulty",
            "skills",
            "status",
            "question_count",
            "started_at",
            "ended_at",
            "created_at",
        ]
        read_only_fields = ["id", "status", "question_count", "started_at", "ended_at", "created_at"]

    def get_question_count(self, obj) -> int:
        return obj.questions.count()

    def validate_skills(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Skills must be a list of strings.")
        cleaned = [s.strip() for s in value if isinstance(s, str) and s.strip()]
        if not cleaned:
            raise serializers.ValidationError("Provide at least one skill.")
        return cleaned

    def create(self, validated_data):
        user = self.context["request"].user
        return InterviewSession.objects.create(user=user, **validated_data)


# ---------------------------------------------------------------------------
# InterviewSession — Retrieve (full detail)
# ---------------------------------------------------------------------------

class InterviewSessionDetailSerializer(serializers.ModelSerializer):
    """
    Deep nested read — used for GET /api/interviews/{id}/

    Returns the full tree:
        session → questions → user_answer → evaluation

    Always read-only: this serializer is never used for writes.
    """
    questions = QuestionSerializer(many=True, read_only=True)

    class Meta:
        model = InterviewSession
        fields = [
            "id",
            "role",
            "experience_level",
            "difficulty",
            "skills",
            "status",
            "questions",
            "started_at",
            "ended_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Results summary — GET /api/interviews/{id}/results/
# ---------------------------------------------------------------------------

class QuestionResultSerializer(serializers.ModelSerializer):
    """
    Per-question result: the question text + the candidate's answer + evaluation.
    Used only inside InterviewResultsSerializer.
    """
    answer_text = serializers.SerializerMethodField()
    score       = serializers.SerializerMethodField()
    feedback    = serializers.SerializerMethodField()
    strengths   = serializers.SerializerMethodField()
    improvements = serializers.SerializerMethodField()
    eval_status  = serializers.SerializerMethodField()

    class Meta:
        model = Question
        fields = [
            "id",
            "order",
            "text",
            "question_type",
            "expected_answer",
            "answer_text",
            "score",
            "feedback",
            "strengths",
            "improvements",
            "eval_status",
        ]

    def _get_answer(self, obj):
        return getattr(obj, "user_answer", None)

    def _get_evaluation(self, obj):
        answer = self._get_answer(obj)
        if answer is None:
            return None
        return getattr(answer, "evaluation", None)

    def get_answer_text(self, obj):
        answer = self._get_answer(obj)
        return answer.answer_text if answer else None

    def get_score(self, obj):
        evaluation = self._get_evaluation(obj)
        return float(evaluation.score) if evaluation and evaluation.score is not None else None

    def get_feedback(self, obj):
        evaluation = self._get_evaluation(obj)
        return evaluation.feedback if evaluation else None

    def get_strengths(self, obj):
        evaluation = self._get_evaluation(obj)
        return evaluation.strengths if evaluation else []

    def get_improvements(self, obj):
        evaluation = self._get_evaluation(obj)
        return evaluation.improvements if evaluation else []

    def get_eval_status(self, obj):
        evaluation = self._get_evaluation(obj)
        return evaluation.status if evaluation else "not_answered"


class InterviewResultsSerializer(serializers.ModelSerializer):
    """
    High-level results summary for GET /api/interviews/{id}/results/

    Includes:
        - session metadata
        - per-question breakdown
        - aggregate stats (total questions, answered, average score)

    In Phase 1 scores are all null/pending — the structure is ready
    for Phase 2 to populate real data without any serializer changes.
    """
    questions        = QuestionResultSerializer(many=True, read_only=True)
    total_questions  = serializers.SerializerMethodField()
    answered_count   = serializers.SerializerMethodField()
    average_score    = serializers.SerializerMethodField()
    pending_evaluations = serializers.SerializerMethodField()

    class Meta:
        model = InterviewSession
        fields = [
            "id",
            "role",
            "experience_level",
            "difficulty",
            "skills",
            "status",
            "started_at",
            "ended_at",
            "total_questions",
            "answered_count",
            "average_score",
            "pending_evaluations",
            "questions",
        ]
        read_only_fields = fields

    def get_total_questions(self, obj) -> int:
        return obj.questions.count()

    def get_answered_count(self, obj) -> int:
        return obj.questions.filter(user_answer__isnull=False).count()

    def get_average_score(self, obj):
        """Returns float average of all DONE evaluations, or null."""
        scores = (
            obj.questions
            .filter(user_answer__evaluation__status=EvaluationStatus.DONE)
            .values_list("user_answer__evaluation__score", flat=True)
        )
        scored = [s for s in scores if s is not None]
        if not scored:
            return None
        return round(float(sum(scored)) / len(scored), 2)

    def get_pending_evaluations(self, obj) -> int:
        return (
            obj.questions
            .filter(user_answer__evaluation__status=EvaluationStatus.PENDING)
            .count()
        )
