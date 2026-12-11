from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user with a role.

    Defined at the very start of the project because Django does not allow
    swapping the user model after the first migration.
    """

    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MANAGER = "manager", "Manager"
        STAFF = "staff", "Staff"
        CUSTOMER = "customer", "Customer"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    phone = models.CharField(max_length=20, blank=True)

    @property
    def is_manager(self) -> bool:
        return self.is_superuser or self.role in {self.Role.ADMIN, self.Role.MANAGER}

    @property
    def is_staff_member(self) -> bool:
        return self.is_manager or self.role == self.Role.STAFF

    def __str__(self) -> str:
        return f"{self.username} ({self.get_role_display()})"
