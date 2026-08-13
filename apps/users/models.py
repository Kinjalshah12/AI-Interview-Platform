"""
Custom User model.

We extend AbstractBaseUser (not AbstractUser) to keep full control
over the fields Django ships with. This matters in Phase 2+ when we
add profile data, skills preferences, and AI-related fields.

Key decisions:
- email is the login identifier, not username
- is_active / is_staff / is_superuser for permissions
- BaseUserManager with create_user / create_superuser helpers
"""
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    """Custom manager: email + password instead of username."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email address is required.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)   # hashes the password
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """
    Platform user.

    AbstractBaseUser gives us:
        - password field (hashed)
        - last_login field
        - is_active flag
        - set_password() / check_password() helpers

    PermissionsMixin adds:
        - is_superuser
        - groups / user_permissions (needed for Django admin)
    """

    email = models.EmailField(unique=True, db_index=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)   # can access /admin

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    # Tell Django to use email as the unique identifier for auth
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []   # email+password are enough for createsuperuser

    class Meta:
        db_table = "users"
        verbose_name = "User"
        verbose_name_plural = "Users"
        ordering = ["-created_at"]

    def __str__(self):
        return self.email

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip() or self.email
