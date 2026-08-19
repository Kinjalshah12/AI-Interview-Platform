"""
Interview views.

Endpoint map:

    POST   /api/interviews/                            InterviewListCreateView
    GET    /api/interviews/                            InterviewListCreateView
    GET    /api/interviews/{id}/                       InterviewDetailView
    POST   /api/interviews/{id}/questions/             QuestionListCreateView
    GET    /api/interviews/{id}/questions/             QuestionListCreateView
    POST   /api/interviews/{id}/questions/generate/   GenerateQuestionsView
    POST   /api/questions/{id}/answer/                SubmitAnswerView
    GET    /api/interviews/{id}/results/               InterviewResultsView

All responses use the standard envelope from apps.core.response:

    {
        "success": true,
        "status":  <http_status_code>,
        "message": "<human-readable message>",
        "data":    <payload>
    }
"""
from django.utils import timezone
from rest_framework import status
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.ai.services.question_generator import generate_questions
from apps.core.response import api_response

from .models import InterviewSession, Question, SessionStatus
from .permissions import IsInterviewOwner, IsQuestionSessionOwner
from .serializers import (
    AddQuestionSerializer,
    GenerateQuestionsSerializer,
    InterviewResultsSerializer,
    InterviewSessionDetailSerializer,
    InterviewSessionSerializer,
    QuestionSerializer,
    SubmitAnswerSerializer,
    UserAnswerSerializer,
)


# ---------------------------------------------------------------------------
# POST /api/interviews/   GET /api/interviews/
# ---------------------------------------------------------------------------

class InterviewListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        sessions = (
            InterviewSession.objects
            .filter(user=request.user)
            .prefetch_related("questions")
        )
        serializer = InterviewSessionSerializer(sessions, many=True)
        return api_response(
            "Interview sessions retrieved successfully.",
            data=serializer.data,
            status_code=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = InterviewSessionSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(
            "Interview session created successfully.",
            data=serializer.data,
            status_code=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# GET /api/interviews/{id}/
# ---------------------------------------------------------------------------

class InterviewDetailView(APIView):
    permission_classes = [IsAuthenticated, IsInterviewOwner]

    def get(self, request, session_id):
        session = get_object_or_404(InterviewSession, pk=session_id)
        self.check_object_permissions(request, session)

        session = (
            InterviewSession.objects
            .prefetch_related(
                "questions",
                "questions__user_answer",
                "questions__user_answer__evaluation",
            )
            .get(pk=session_id)
        )
        serializer = InterviewSessionDetailSerializer(session)
        return api_response(
            "Interview session retrieved successfully.",
            data=serializer.data,
            status_code=status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# POST /api/interviews/{id}/questions/
# GET  /api/interviews/{id}/questions/
# ---------------------------------------------------------------------------

class QuestionListCreateView(APIView):
    permission_classes = [IsAuthenticated, IsInterviewOwner]

    def _get_session(self, request, session_id):
        session = get_object_or_404(InterviewSession, pk=session_id)
        self.check_object_permissions(request, session)
        return session

    def get(self, request, session_id):
        session = self._get_session(request, session_id)
        questions = (
            session.questions
            .prefetch_related("user_answer", "user_answer__evaluation")
            .order_by("order", "created_at")
        )
        serializer = QuestionSerializer(questions, many=True)
        return api_response(
            "Questions retrieved successfully.",
            data=serializer.data,
            status_code=status.HTTP_200_OK,
        )

    def post(self, request, session_id):
        session = self._get_session(request, session_id)
        serializer = AddQuestionSerializer(
            data=request.data,
            context={"session": session},
        )
        serializer.is_valid(raise_exception=True)
        question = serializer.save()
        return api_response(
            "Question added successfully.",
            data=QuestionSerializer(question).data,
            status_code=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# POST /api/questions/{id}/answer/
# ---------------------------------------------------------------------------

class SubmitAnswerView(APIView):
    permission_classes = [IsAuthenticated, IsQuestionSessionOwner]

    def post(self, request, question_id):
        question = get_object_or_404(
            Question.objects.select_related("session"),
            pk=question_id,
        )
        self.check_object_permissions(request, question)

        serializer = SubmitAnswerSerializer(
            data=request.data,
            context={"question": question},
        )
        serializer.is_valid(raise_exception=True)
        answer = serializer.save()

        # Update session status to in_progress on first answer
        session = question.session
        if session.status == SessionStatus.DRAFT:
            session.status = SessionStatus.IN_PROGRESS
            session.started_at = timezone.now()
            session.save(update_fields=["status", "started_at"])

        return api_response(
            "Answer submitted successfully.",
            data=UserAnswerSerializer(answer).data,
            status_code=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# POST /api/interviews/{id}/questions/generate/
# ---------------------------------------------------------------------------

class GenerateQuestionsView(APIView):
    """
    AI-powered question generation for an interview session.

    Reads the session's role, difficulty, skills, and experience_level to
    build the prompt.  Accepts an optional `question_count` override (default 5).

    On success, bulk-creates the generated questions and returns them.
    """
    permission_classes = [IsAuthenticated, IsInterviewOwner]

    def post(self, request, session_id):
        session = get_object_or_404(InterviewSession, pk=session_id)
        self.check_object_permissions(request, session)

        serializer = GenerateQuestionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        question_count = serializer.validated_data["question_count"]

        try:
            generated = generate_questions(
                role=session.role,
                difficulty=session.difficulty,
                question_count=question_count,
                skills=session.skills or [],
                experience_level=session.experience_level,
            )
        except ValueError as exc:
            return api_response(
                str(exc),
                data=None,
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        # Determine the starting order (after any existing questions)
        existing_max = (
            session.questions.order_by("-order").values_list("order", flat=True).first()
        )
        start_order = (existing_max + 1) if existing_max is not None else 1

        questions = Question.objects.bulk_create([
            Question(
                session=session,
                text=q["text"],
                question_type=q["question_type"],
                expected_answer=q["expected_answer"],
                order=start_order + idx,
            )
            for idx, q in enumerate(generated)
        ])

        return api_response(
            f"{len(questions)} questions generated successfully.",
            data=QuestionSerializer(questions, many=True).data,
            status_code=status.HTTP_201_CREATED,
        )


class InterviewResultsView(APIView):
    permission_classes = [IsAuthenticated, IsInterviewOwner]

    def get(self, request, session_id):
        session = get_object_or_404(InterviewSession, pk=session_id)
        self.check_object_permissions(request, session)

        session = (
            InterviewSession.objects
            .prefetch_related(
                "questions",
                "questions__user_answer",
                "questions__user_answer__evaluation",
            )
            .get(pk=session_id)
        )

        # Auto-complete: mark session done if every question has been answered
        total    = session.questions.count()
        answered = session.questions.filter(user_answer__isnull=False).count()

        if total > 0 and answered == total and session.status == SessionStatus.IN_PROGRESS:
            session.status   = SessionStatus.COMPLETED
            session.ended_at = timezone.now()
            session.save(update_fields=["status", "ended_at"])

        serializer = InterviewResultsSerializer(session)
        return api_response(
            "Interview results retrieved successfully.",
            data=serializer.data,
            status_code=status.HTTP_200_OK,
        )
