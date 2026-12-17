import pytest
from django.contrib.auth.models import User


@pytest.fixture
def superuser(db: None) -> User:
    user: User = User.objects.create_superuser("root", "root@example.com", "password")
    return user


@pytest.fixture
def staff_user(db: None) -> User:
    """A staff member without any model permission."""
    user: User = User.objects.create_user("staff", "staff@example.com", "password", is_staff=True)
    return user
