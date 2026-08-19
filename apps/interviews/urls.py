"""
Interview URL patterns — all mounted under /api/interviews/ in config/urls.py

Note on /api/questions/{id}/answer/:
    This endpoint is registered under the interviews namespace but its
    URL prefix is /api/interviews/questions/{id}/answer/ — this keeps
    the entire interview domain under one namespace while still being
    semantically clear that we're acting on a specific question.
"""
from django.urls import path
from .views import (
    GenerateQuestionsView,
    InterviewDetailView,
    InterviewListCreateView,
    InterviewResultsView,
    QuestionListCreateView,
    SubmitAnswerView,
)

app_name = "interviews"

urlpatterns = [
    # Session endpoints
    path("", InterviewListCreateView.as_view(), name="interview-list-create"),
    path("<int:session_id>/", InterviewDetailView.as_view(), name="interview-detail"),
    path("<int:session_id>/results/", InterviewResultsView.as_view(), name="interview-results"),

    # Question endpoints (sub-resource of session)
    path("<int:session_id>/questions/", QuestionListCreateView.as_view(), name="question-list-create"),
    path("<int:session_id>/questions/generate/", GenerateQuestionsView.as_view(), name="question-generate"),

    # Answer submission (acts on a specific question)
    path("questions/<int:question_id>/answer/", SubmitAnswerView.as_view(), name="submit-answer"),
]
