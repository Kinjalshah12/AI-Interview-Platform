"""
Custom DRF permissions for the interviews app.

IsInterviewOwner
    Object-level permission that checks whether the requesting user
    is the owner of an InterviewSession.

    Used on:
        GET  /api/interviews/{id}/
        POST /api/interviews/{id}/questions/
        GET  /api/interviews/{id}/results/

IsQuestionSessionOwner
    Walks the FK chain  Question → InterviewSession → user
    to verify ownership before allowing answer submission.

    Used on:
        POST /api/questions/{id}/answer/

Why a separate permission class instead of filtering querysets?
    QuerySet filtering (only returning rows owned by the user) handles
    the *list* case automatically.  For *detail* endpoints we also need
    to return 403 (not 404) when the object exists but belongs to someone
    else — that requires an explicit object-level check.

    Returning 403 vs 404:
        We intentionally return 403 here.  Some APIs return 404 to avoid
        revealing that a resource exists.  For an interview platform where
        IDs are not guessable (we'll switch to UUIDs in a later phase),
        403 is clearer for clients and easier to debug during development.
"""
from rest_framework.permissions import BasePermission


class IsInterviewOwner(BasePermission):
    """
    Object-level permission: allow access only if request.user == session.user.
    View-level authentication is enforced by IsAuthenticated (listed first in the view).
    """
    message = "You do not have permission to access this interview session."

    def has_object_permission(self, request, view, obj):
        return obj.user_id == request.user.id


class IsQuestionSessionOwner(BasePermission):
    """
    Object-level permission: allow access only if request.user owns the
    InterviewSession that this Question belongs to.
    """
    message = "You do not have permission to answer this question."

    def has_object_permission(self, request, view, obj):
        # obj is a Question — walk FK chain to session owner
        return obj.session.user_id == request.user.id
