from rest_framework import generics, permissions, viewsets
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .models import User
from .permissions import IsManager
from .serializers import RegisterSerializer, StaffUserSerializer, UserSerializer


class RegisterView(generics.CreateAPIView):
    """Create a customer account. No login required."""

    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"


class LoginView(TokenObtainPairView):
    """Exchange username + password for an access token and a refresh token."""

    throttle_scope = "auth"


class RefreshView(TokenRefreshView):
    """Exchange a refresh token for a new access token."""


class MeView(generics.RetrieveUpdateAPIView):
    """View or update the profile of the logged-in user."""

    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class UserViewSet(viewsets.ModelViewSet):
    """Managers manage staff and customer accounts."""

    queryset = User.objects.all().order_by("id")
    serializer_class = StaffUserSerializer
    permission_classes = [IsManager]
    filterset_fields = ("role", "is_active")
    search_fields = ("username", "email", "first_name", "last_name")
