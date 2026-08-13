"""
Register interview models with Django admin.
Inline editing: Questions inside Session, UserAnswer inside Question, Evaluation inside Answer.
"""
from django.contrib import admin
from .models import Evaluation, InterviewSession, Question, UserAnswer


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 0
    fields = ["order", "question_type", "text", "expected_answer"]
    show_change_link = True


class UserAnswerInline(admin.StackedInline):
    model = UserAnswer
    extra = 0
    fields = ["answer_text", "time_taken_seconds", "submitted_at"]
    readonly_fields = ["submitted_at"]
    show_change_link = True


class EvaluationInline(admin.StackedInline):
    model = Evaluation
    extra = 0
    fields = ["status", "score", "feedback", "strengths", "improvements", "ai_model_used", "evaluated_at"]
    readonly_fields = ["evaluated_at", "created_at"]


@admin.register(InterviewSession)
class InterviewSessionAdmin(admin.ModelAdmin):
    list_display  = ["id", "user", "role", "experience_level", "difficulty", "status", "created_at"]
    list_filter   = ["status", "difficulty", "experience_level"]
    search_fields = ["user__email", "role"]
    ordering      = ["-created_at"]
    inlines       = [QuestionInline]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display  = ["id", "order", "session", "question_type", "text"]
    list_filter   = ["question_type"]
    search_fields = ["text", "session__role"]
    ordering      = ["session", "order"]
    inlines       = [UserAnswerInline]


@admin.register(UserAnswer)
class UserAnswerAdmin(admin.ModelAdmin):
    list_display  = ["id", "question", "submitted_at"]
    readonly_fields = ["submitted_at"]
    inlines       = [EvaluationInline]


@admin.register(Evaluation)
class EvaluationAdmin(admin.ModelAdmin):
    list_display  = ["id", "answer", "status", "score", "evaluated_at"]
    list_filter   = ["status"]
    readonly_fields = ["created_at", "updated_at"]
