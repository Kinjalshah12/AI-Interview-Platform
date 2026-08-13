"""
Auth views.

RegisterView   POST /api/auth/register/
LoginView      POST /api/auth/login/
RefreshView    POST /api/auth/refresh/   (delegated to SimpleJWT)
MeView         GET  /api/auth/me/        (returns current user profile)

Design note:
- RegisterView and LoginView are AllowAny — no JWT required
- MeView is IsAuthenticated — requires a valid Bearer token
- We generate JWT tokens manually after register/login so the client
  immediately gets access without a second request
"""
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView  # re-exported

from .models import User
from .serializers import LoginSerializer, RegisterSerializer, UserSerializer


def _get_tokens_for_user(user: User) -> dict:
    """
    Generate an access + refresh token pair for a given user.
    Called after successful register or login.
    """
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

    Response 201:
        {
            "user": { ...UserSerializer fields... },
            "tokens": { "access": "...", "refresh": "..." }
        }
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        tokens = _get_tokens_for_user(user)
        user_data = UserSerializer(user).data

        return Response(
            {"user": user_data, "tokens": tokens},
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """
    POST /api/auth/login/

    Request body:
        { "email": "alice@example.com", "password": "securepass123" }

    Response 200:
        {
            "user": { ...UserSerializer fields... },
            "tokens": { "access": "...", "refresh": "..." }
        }

    Response 400:
        { "detail": "Invalid email or password." }
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        tokens = _get_tokens_for_user(user)
        user_data = UserSerializer(user).data

        return Response(
            {"user": user_data, "tokens": tokens},
            status=status.HTTP_200_OK,
        )


class MeView(APIView):
    """
    GET /api/auth/me/

    Returns the profile of the currently authenticated user.
    Requires:  Authorization: Bearer <access_token>
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data, status=status.HTTP_200_OK)


# Re-export SimpleJWT's refresh view so our urls.py stays clean
class RefreshView(TokenRefreshView):
    """
    POST /api/auth/refresh/

    Request body:  { "refresh": "<refresh_token>" }
    Response 200:  { "access": "<new_access_token>" }
    """
    pass
