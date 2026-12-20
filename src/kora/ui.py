"""Template context for Kora's theme, added to the admin site's ``each_context``."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

from django.conf import global_settings
from django.conf import settings as django_settings
from django.templatetags.static import static
from django.urls import NoReverseMatch, reverse
from django.utils.translation import get_language, get_language_info, gettext

from kora import __version__
from kora.dashboard import dashboard_view
from kora.design import design_payload
from kora.icons import icon_for_app, icon_for_model

if TYPE_CHECKING:
    from django.contrib.admin import AdminSite
    from django.http import HttpRequest

    from kora.conf import KoraSettings
    from kora.dashboard import DashboardView

logger = logging.getLogger("kora")


def _logo_url(path: str | None) -> str | None:
    if not path:
        return None
    try:
        return static(path)
    except ValueError:
        logger.warning("Kora logo %r is missing from the static files manifest.", path)
        return None


def _static_or_empty(path: str) -> str:
    """URL of one of Kora's static files; empty (icons simply absent) if not collected."""
    try:
        return static(path)
    except ValueError:
        logger.warning("Kora's %r is missing from the static files manifest.", path)
        return ""


class LazyDashboard:
    """The index dashboard, computed on first use by a template, then remembered.

    Templates call it when they resolve ``kora.dashboard`` (Django calls callables),
    so pages that never mention it pay nothing. A failure is logged and yields
    ``None``: the index then renders Django's own content.
    """

    def __init__(self, request: HttpRequest, site: AdminSite, settings: KoraSettings) -> None:
        self._arguments = (request, site, settings)
        self._computed = False
        self._value: DashboardView | None = None

    def __call__(self) -> DashboardView | None:
        """Return the dashboard, computing it on the first call."""
        if not self._computed:
            self._computed = True
            try:
                self._value = dashboard_view(*self._arguments)
            except Exception:
                logger.exception("Kora could not build the dashboard; stock index page.")
        return self._value


def _palette_items(site: AdminSite, available_apps: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Navigation entries: home, then each model's list and add page the user may open."""
    items = [{"label": gettext("Home"), "group": "", "url": reverse(f"{site.name}:index")}]
    for app in available_apps:
        for model in app.get("models", ()):
            name = str(model.get("name", ""))
            if model.get("admin_url"):
                items.append({"label": name, "group": str(app["name"]), "url": model["admin_url"]})
            if model.get("add_url"):
                verbose = model["model"]._meta.verbose_name if "model" in model else name
                items.append(
                    {
                        "label": gettext("Add %(model)s") % {"model": verbose},
                        "group": str(app["name"]),
                        "url": model["add_url"],
                    }
                )
    return items


def _commands(*, doctor_url: str, shortcuts: bool) -> list[dict[str, str]]:
    """Actions of the palette: a ``command`` run by ``palette.js``, or a ``url``."""
    commands = [{"label": gettext("Switch the theme"), "command": "theme"}]
    if shortcuts:
        commands.append({"label": gettext("Keyboard shortcuts"), "command": "shortcuts"})
    if doctor_url:
        commands.append({"label": gettext("Kora Doctor"), "url": doctor_url})
    commands.append({"label": gettext("Log out"), "command": "logout"})
    return commands


def palette_context(  # noqa: PLR0913 - every argument is one optional part of the palette
    site: AdminSite,
    available_apps: list[dict[str, Any]],
    views_key: str = "",
    *,
    recent_key: str = "",
    doctor_url: str = "",
    shortcuts: bool = False,
) -> dict[str, object]:
    """Build the command palette data, passed to ``palette.js`` with ``json_script``."""
    return {
        "searchUrl": reverse(f"{site.name}:kora_search"),
        "items": _palette_items(site, available_apps),
        "commands": _commands(doctor_url=doctor_url, shortcuts=shortcuts),
        "viewsKey": views_key,
        "recentKey": recent_key,
        "strings": {
            "recent": gettext("Recently viewed"),
            "pages": gettext("Pages"),
            "views": gettext("Saved views"),
            "actions": gettext("Actions"),
            "objects": gettext("Objects"),
            "searching": gettext("Searching…"),
            "noResults": gettext("No results."),
            "truncated": gettext("Only the first results are shown: refine your search."),
            "error": gettext("The search failed."),
            "count": gettext("Results: %(count)s"),
        },
    }


def annotate_icons(site: AdminSite, available_apps: list[dict[str, Any]]) -> None:
    """Add ``kora_icon`` to each app and model entry of Django's app list (in place)."""
    for app in available_apps:
        app["kora_icon"] = icon_for_app(str(app.get("app_label", "")))
        for entry in app.get("models", ()):
            model = entry.get("model")
            if model is None:
                continue
            entry["kora_icon"] = icon_for_model(model, site._registry.get(model))


def storage_key(site: AdminSite, request: HttpRequest | None, name: str) -> str:
    """Return a ``localStorage`` key of the user (``kora.<name>.<site>.<pk>``), or "".

    One key per site and user, so that people sharing a browser keep their own data.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return ""
    return f"kora.{name}.{site.name}.{user.pk}"


def views_key(site: AdminSite, request: HttpRequest | None) -> str:
    """Return the ``localStorage`` key of the user's saved views; "" without a user."""
    return storage_key(site, request, "views")


def shortcuts_context(site: AdminSite) -> dict[str, object]:
    """Build the data of the keyboard shortcuts (``shortcuts.js``) and their help."""
    return {
        "home": _kora_url(site, "index"),
        "strings": {
            "title": gettext("Keyboard shortcuts"),
            "close": gettext("Close"),
            "then": gettext("then"),
            "palette": gettext("Open the command palette"),
            "search": gettext("Search the list"),
            "rows": gettext("Next or previous row"),
            "open": gettext("Open the row"),
            "select": gettext("Select the row"),
            "peek": gettext("Quick look at the row"),
            "add": gettext("Add an object"),
            "home": gettext("Go to the dashboard"),
            "save": gettext("Save and continue editing"),
            "help": gettext("Show this help"),
        },
    }


def views_context(key: str) -> dict[str, object]:
    """Build the data of the saved views bar, passed to ``views.js`` with ``json_script``."""
    return {
        "key": key,
        "strings": {
            "label": gettext("Saved views"),
            "save": gettext("Save view"),
            "saveHint": gettext("Filter, search or sort the list, then save it as a view."),
            "name": gettext("View name"),
            "confirm": gettext("Save"),
            "cancel": gettext("Cancel"),
            "delete": gettext("Delete the view %(name)s"),
            "full": gettext("This list already has %(count)s views: delete one first."),
            "storage": gettext("Your browser does not let Kora keep views."),
        },
    }


def _kora_url(site: AdminSite, name: str) -> str:
    """Return the URL of the view ``name`` of ``site``; empty if its URLs are not installed."""
    try:
        return reverse(f"{site.name}:{name}", current_app=site.name)
    except NoReverseMatch:
        return ""


def _locale_middleware() -> bool:
    return any(path.endswith(".LocaleMiddleware") for path in django_settings.MIDDLEWARE)


def _local_name(code: str, name: object) -> str:
    """Name of a language in itself ("Français"), else the label of ``LANGUAGES``."""
    try:
        local = str(get_language_info(code)["name_local"])
    except KeyError:
        local = str(name)
    return local[:1].upper() + local[1:]


def languages_context(site: AdminSite) -> dict[str, object] | None:
    """Choices of the user menu's language switcher, or ``None`` when it would do nothing.

    The language follows the user only with ``LocaleMiddleware``; Django's default
    ``LANGUAGES`` (every language) is not a list worth showing, so the project must set it.
    """
    languages = list(django_settings.LANGUAGES)
    if not _locale_middleware() or languages == list(global_settings.LANGUAGES):
        return None
    url = _kora_url(site, "kora_language")
    if len(languages) < 2 or not url:
        return None
    current = (get_language() or "").lower()
    return {
        "url": url,
        "choices": [
            {"code": code, "name": _local_name(code, name), "current": code.lower() == current}
            for code, name in languages
        ],
    }


def related_context(url: str) -> dict[str, object]:
    """Build the data of the related objects panel, for ``related.js``."""
    return {
        "url": url,
        "strings": {
            "error": gettext("The related objects could not be loaded."),
            "add": gettext("Add"),
            "addTo": gettext("Add to %(name)s"),
        },
    }


def peek_context(url: str) -> dict[str, object]:
    """Build the data of the quick look, for ``peek.js``."""
    return {
        "url": url,
        "strings": {
            "button": gettext("Quick look at %(name)s"),
            "title": gettext("Quick look"),
            "close": gettext("Close"),
            "loading": gettext("Loading…"),
            "error": gettext("The object could not be loaded."),
            "open": gettext("Open"),
            "empty": gettext("No field to show."),
        },
    }


def build_ui_context(
    site: AdminSite,
    settings: KoraSettings,
    request: HttpRequest | None = None,
    available_apps: list[dict[str, Any]] | None = None,
) -> dict[str, object]:
    """Values used by Kora's templates; their presence marks a page as Kora-enabled."""
    tokens = design_payload(settings.accent)
    context: dict[str, object] = {
        "brand": settings.brand or str(site.site_header),
        "logo_url": _logo_url(settings.logo),
        "accent": tokens["light"]["accent"],
        "accent_fg": tokens["light"]["accent-fg"],
        "design_tokens": json.dumps(tokens, separators=(",", ":")),
        "version": __version__,
        "icons": _static_or_empty("kora/icons.svg"),
    }
    if settings.doctor and getattr(getattr(request, "user", None), "is_superuser", False):
        context["doctor_url"] = _kora_url(site, "kora_doctor")
    if request is not None and settings.language_switcher:
        languages = languages_context(site)
        if languages:
            context["languages"] = languages
    if request is not None and settings.dashboard:
        context["dashboard"] = LazyDashboard(request, site, settings)
    if available_apps:
        try:
            annotate_icons(site, available_apps)
        except Exception:
            logger.exception("Kora could not choose the model icons.")
    related_url = _kora_url(site, "kora_related") if settings.related_objects else ""
    if related_url:
        context["related"] = related_context(related_url)
    peek_url = _kora_url(site, "kora_peek") if settings.quick_peek else ""
    if peek_url:
        context["peek"] = peek_context(peek_url)
    key = views_key(site, request) if settings.saved_views else ""
    if key:
        context["views"] = views_context(key)
    shortcuts = settings.keyboard_shortcuts and request is not None
    if shortcuts:
        context["shortcuts"] = shortcuts_context(site)
    if settings.command_palette and available_apps:
        recent = storage_key(site, request, "recent")
        context["recent_key"] = recent
        context["palette"] = palette_context(
            site,
            available_apps,
            key,
            recent_key=recent,
            doctor_url=str(context.get("doctor_url", "")),
            shortcuts=shortcuts,
        )
    return context
