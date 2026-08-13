"""
User serializers.

RegisterSerializer   — validate + create a new user
UserSerializer       — safe read-only representation (no password)
LoginSerializer      — validate credentials, return tokens
"""
from django.contrib.auth import authenticate
from rest_framework import serializers
from .models import User


class RegisterSerializer(serializers.ModelSerializer):
    """
    Handles new user registration.

    - password is write-only (never returned in response)
    - password_confirm is a virtual field used only for validation
    - on create, we call User.objects.create_user() so the password
      is properly hashed — we never store plaintext
    """
    password = serializers.CharField(
        write_only=True,
        min_length=8,
        style={"input_type": "password"},
    )
    password_confirm = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "password", "password_confirm"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        return attrs

    def create(self, validated_data):
        # Remove the confirmation field — it's not a model field
        validated_data.pop("password_confirm")
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class UserSerializer(serializers.ModelSerializer):
    """
    Read-only representation of the authenticated user.
    Returned after register / login and in /me endpoints (Phase 2+).
    """
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "full_name", "created_at"]
        read_only_fields = fields


class LoginSerializer(serializers.Serializer):
    """
    Validates email/password credentials.
    Returns the User instance on success; raises ValidationError on failure.

    Note: we don't subclass ModelSerializer here because login is not
    about creating/updating a model row — it's a pure action.
    """
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate(self, attrs):
        email = attrs.get("email")
        password = attrs.get("password")

        # authenticate() calls check_password() internally
        user = authenticate(
            request=self.context.get("request"),
            username=email,
            password=password,
        )

        if not user:
            raise serializers.ValidationError(
                {"detail": "Invalid email or password."}
            )

        if not user.is_active:
            raise serializers.ValidationError(
                {"detail": "This account has been deactivated."}
            )

        attrs["user"] = user
        return attrs
