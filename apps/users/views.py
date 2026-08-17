"""
Auth views.

RegisterView   POST /api/auth/register/
LoginView      POST /api/auth/login/
RefreshView    POST /api/auth/refresh/
MeView         GET  /api/auth/me/

All responses use the standard envelope from apps.core.response:

    {
        "success": true,
        "status":  <http_status_code>,
        "message": "<human-readable message>",
        "data":    <payload>
    }
"""
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.core.response import api_response

from .models import User
from .serializers import LoginSerializer, RegisterSerializer, UserSerializer


def _get_tokens_for_user(user: User) -> dict:
    """Generate an access + refresh token pair for a given user."""
    refresh = RefreshToken.for_user(user)
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


class RegisterView(APIView):
    """
    POST /api/auth/register/

    Request body:
        {
            "email": "alice@example.com",
            "first_name": "Alice",
            "last_name": "Smith",
            "password": "securepass123",
            "password_confirm": "securepass123"
        }
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        return api_response(
            "Registration successful.",
            data={
                "user": UserSerializer(user).data,
                "tokens": _get_tokens_for_user(user),
            },
            status_code=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """
    POST /api/auth/login/

    Request body:
        { "email": "alice@example.com", "password": "securepass123" }
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        return api_response(
            "Login successful.",
            data={
                "user": UserSerializer(user).data,
                "tokens": _get_tokens_for_user(user),
            },
            status_code=status.HTTP_200_OK,
        )


class MeView(APIView):
    """
    GET /api/auth/me/

    Returns the profile of the currently authenticated user.
    Requires:  Authorization: Bearer <access_token>
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return api_response(
            "User profile retrieved successfully.",
            data=UserSerializer(request.user).data,
            status_code=status.HTTP_200_OK,
        )


class RefreshView(TokenRefreshView):
    """
    POST /api/auth/refresh/

    Thin wrapper around SimpleJWT's TokenRefreshView.
    Note: SimpleJWT returns its own response shape for this endpoint
    ({ "access": "..." }) — we leave it as-is since it's a standard
    token-exchange contract that clients expect.
    """
    pass
