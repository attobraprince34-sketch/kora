import django
import pytest
from django.contrib import admin
from django.contrib.auth.models import Group, User

from kora import compat


def test_django_version_is_major_minor() -> None:
    assert django.VERSION[:2] == compat.DJANGO_VERSION


def test_get_registry_is_a_read_only_view() -> None:
    site = admin.AdminSite(name="compat_test")
    site.register(Group)
    registry = compat.get_registry(site)
    assert list(registry) == [Group]
    with pytest.raises(TypeError):
        registry[User] = admin.ModelAdmin(User, site)  # type: ignore[index]  # asserting the view is read-only


def test_replace_registered_admin() -> None:
    site = admin.AdminSite(name="compat_test")
    site.register(Group)
    replacement = admin.ModelAdmin(Group, site)
    compat.replace_registered_admin(site, Group, replacement)
    assert compat.get_registry(site)[Group] is replacement


def test_replace_unregistered_model_raises() -> None:
    site = admin.AdminSite(name="compat_test")
    with pytest.raises(KeyError):
        compat.replace_registered_admin(site, User, admin.ModelAdmin(User, site))
