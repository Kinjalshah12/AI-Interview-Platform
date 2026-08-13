"""
Interview views.

Endpoint map:

    POST   /api/interviews/                    InterviewListCreateView
    GET    /api/interviews/                    InterviewListCreateView
    GET    /api/interviews/{id}/               InterviewDetailView
    POST   /api/interviews/{id}/questions/     QuestionListCreateView
    GET    /api/interviews/{id}/questions/     QuestionListCreateView
    POST   /api/questions/{id}/answer/         SubmitAnswerView
    GET    /api/interviews/{id}/results/       InterviewResultsView

Ownership model
---------------
Every InterviewSession has a `user` FK.  We enforce ownership at two levels:

1. QuerySet level (list views):
       queryset = InterviewSession.objects.filter(user=request.user)
   → User A can never see User B's sessions in a list.

2. Object level (detail views):
       self.check_object_permissions(request, obj)
   → Even if User B guesses a valid session ID they get 403.

The same principle applies to questions: a question belongs to a session
which belongs to a user.  We always walk the chain back to verify ownership.

Select-related / prefetch strategy
-----------------------------------
We use select_related / prefetch_related on detail endpoints to avoid
N+1 queries.  For Phase 1 with small datasets this is optional, but
we build the habit now so it's already in place when data grows.
"""
from django.utils import timezone
from rest_framework import status
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import InterviewSession, Question, SessionStatus
from .permissions import IsInterviewOwner, IsQuestionSessionOwner
from .serializers import (
    AddQuestionSerializer,
    InterviewResultsSerializer,
    InterviewSessionDetailSerializer,
    InterviewSessionSerializer,
    QuestionSerializer,
    SubmitAnswerSerializer,
)


# ---------------------------------------------------------------------------
# POST /api/interviews/   GET /api/interviews/
# ---------------------------------------------------------------------------

class InterviewListCreateView(APIView):
    """
    GET  — list all sessions owned by the current user (newest first)
    POST — create a new session

    POST body:
        {
            "role": "Python Backend Developer",
            "experience_level": "mid",
            "difficulty": "medium",
            "skills": ["Python", "Django", "PostgreSQL"]
        }

    POST response 201:
        {
            "id": 1,
            "role": "...",
            "experience_level": "mid",
            "difficulty": "medium",
            "skills": [...],
            "status": "draft",
            "question_count": 0,
            "started_at": null,
            "ended_at": null,
            "created_at": "..."
        }
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Only this user's sessions — never cross-user
        sessions = (
            InterviewSession.objects
            .filter(user=request.user)
            .prefetch_related("questions")   # for question_count
        )
        serializer = InterviewSessionSerializer(sessions, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = InterviewSessionSerializer(
            data=request.data,
            context={"request": request},   # serializer.create() uses request.user
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# GET /api/interviews/{id}/
# ---------------------------------------------------------------------------

class InterviewDetailView(APIView):
    """
    Returns the full session tree:
        session → questions → user_answer → evaluation

    Only the session owner can access this endpoint.

    Example 403 scenario:
        User A creates session 1.
        User B sends GET /api/interviews/1/
        → 403 Forbidden ("You do not have permission to access this interview session.")
    """
    permission_classes = [IsAuthenticated, IsInterviewOwner]

    def get(self, request, session_id):
        session = get_object_or_404(InterviewSession, pk=session_id)
        self.check_object_permissions(request, session)   # ownership check → 403 if not owner

        # Efficient: prefetch the full chain in 3 queries instead of N+1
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
        return Response(serializer.data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# POST /api/interviews/{id}/questions/
# GET  /api/interviews/{id}/questions/
# ---------------------------------------------------------------------------

class QuestionListCreateView(APIView):
    """
    GET  — list all questions for a session (with answers + evaluations)
    POST — add a question to a session

    POST body:
        {
            "text": "What is select_related in Django?",
            "question_type": "theoretical",
            "expected_answer": "select_related performs a SQL JOIN...",
            "order": 1
        }

    Why is the session_id in the URL?
        REST convention: the question is a sub-resource of the session.
        Also prevents a client from adding questions to someone else's
        session by injecting a different session_id in the body.
    """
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
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, session_id):
        session = self._get_session(request, session_id)

        serializer = AddQuestionSerializer(
            data=request.data,
            context={"session": session},   # used inside serializer.create()
        )
        serializer.is_valid(raise_exception=True)
        question = serializer.save()

        # Return full read representation (includes empty user_answer slot)
        return Response(
            QuestionSerializer(question).data,
            status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# POST /api/questions/{id}/answer/
# ---------------------------------------------------------------------------

class SubmitAnswerView(APIView):
    """
    Submit the candidate's answer to a specific question.

    POST body:
        {
            "answer_text": "select_related performs SQL JOINs to fetch related objects...",
            "time_taken_seconds": 90
        }

    Response 201: the saved UserAnswer + the freshly created pending Evaluation.

    Ownership check:
        We verify that the question belongs to a session owned by the
        requesting user.  A user cannot answer questions from someone
        else's interview.

    Idempotency:
        A question can only be answered once.  If a UserAnswer already
        exists the serializer raises a 400 ValidationError.

    Side effect:
        Automatically creates an Evaluation with status=pending.
        In Phase 2 this will trigger an async AI evaluation task.
        In Phase 6 it will enqueue a Celery job.
    """
    permission_classes = [IsAuthenticated, IsQuestionSessionOwner]

    def post(self, request, question_id):
        question = get_object_or_404(
            Question.objects.select_related("session"),
            pk=question_id,
        )
        self.check_object_permissions(request, question)   # walk FK to session.user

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

        # Return the full answer + pending evaluation
        from .serializers import UserAnswerSerializer
        return Response(
            UserAnswerSerializer(answer).data,
            status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# GET /api/interviews/{id}/results/
# ---------------------------------------------------------------------------

class InterviewResultsView(APIView):
    """
    Returns the complete results summary for a session.

    Includes:
        - Session metadata (role, level, difficulty)
        - Per-question breakdown: question text, answer, evaluation
        - Aggregate stats: total_questions, answered_count, average_score,
          pending_evaluations

    In Phase 1 scores are all null (evaluations are pending).
    The endpoint already returns the right structure for Phase 2 to fill in.

    Also marks the session as `completed` if all questions have been answered.
    This is a lightweight way to auto-complete sessions without a background job.
    """
    permission_classes = [IsAuthenticated, IsInterviewOwner]

    def get(self, request, session_id):
        session = get_object_or_404(InterviewSession, pk=session_id)
        self.check_object_permissions(request, session)

        # Efficient prefetch for the full results tree
        session = (
            InterviewSession.objects
            .prefetch_related(
                "questions",
                "questions__user_answer",
                "questions__user_answer__evaluation",
            )
            .get(pk=session_id)
        )

        # Auto-complete: if every question has been answered, mark session done
        total     = session.questions.count()
        answered  = session.questions.filter(user_answer__isnull=False).count()

        if total > 0 and answered == total and session.status == SessionStatus.IN_PROGRESS:
            session.status   = SessionStatus.COMPLETED
            session.ended_at = timezone.now()
            session.save(update_fields=["status", "ended_at"])

        serializer = InterviewResultsSerializer(session)
        return Response(serializer.data, status=status.HTTP_200_OK)
