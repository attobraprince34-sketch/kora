from collections.abc import Iterator

import pytest
from django.contrib.auth.models import Permission, User
from django.core.cache import cache


@pytest.fixture
def superuser(db: None) -> User:
    user: User = User.objects.create_superuser("root", "root@example.com", "password")
    return user


@pytest.fixture
def staff_user(db: None) -> User:
    """A staff member without any model permission."""
    user: User = User.objects.create_user("staff", "staff@example.com", "password", is_staff=True)
    return user


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    """Kora caches row counts: never leak them between tests."""
    cache.clear()
    yield
    cache.clear()


def grant(user: User, *codenames: str) -> User:
    """Give ``user`` the permissions ``codenames`` and return a fresh instance."""
    user.user_permissions.add(*Permission.objects.filter(codename__in=codenames))
    return User.objects.get(pk=user.pk)
