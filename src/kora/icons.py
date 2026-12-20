"""Icons for models, chosen from their names (zero configuration).

Icons are Lucide symbols (ISC licence) compiled into ``static/kora/icons.svg`` by
``frontend/build.mjs``; every name used here must be in that sprite (a test checks
it). A ``ModelAdmin`` may set ``kora_icon = "truck"`` to choose its own.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from django.db.models import Model

logger = logging.getLogger("kora")

DEFAULT_ICON: Final = "box"

# Keyword -> icon, tried in order on the words of the model's class and verbose
# names (whole words, singular or plural): the first keyword found wins, so more
# specific words come first ("category" before "product").
KEYWORDS: Final[tuple[tuple[tuple[str, ...], str], ...]] = (
    (("logentry", "log", "history", "audit"), "activity"),
    (("permission", "role", "token", "apikey", "credential", "session"), "key-round"),
    (("group", "team"), "users"),
    (("category", "categorie", "tag", "label", "genre", "taxonomy"), "tags"),
    (("orderline", "lineitem", "cartitem", "line"), "list"),
    (("order", "cart", "purchase", "checkout", "basket"), "shopping-cart"),
    (("invoice", "receipt", "bill"), "receipt"),
    (("payment", "transaction", "charge", "refund", "payout"), "credit-card"),
    (("wallet", "balance"), "wallet"),
    (("price", "fee", "plan", "currency", "expense", "income"), "banknote"),
    (("coupon", "discount", "promo", "voucher", "gift"), "gift"),
    (("shipment", "shipping", "delivery", "parcel"), "truck"),
    (("warehouse", "inventory", "stock"), "warehouse"),
    (("product", "item", "sku"), "package"),
    (("shop", "store", "vendor", "merchant", "seller", "supplier"), "store"),
    (
        ("company", "organization", "organisation", "business", "tenant", "agency", "branch"),
        "building-2",
    ),
    (("address", "location", "place", "city", "country", "region"), "map-pin"),
    (("site", "domain", "website", "url", "link"), "globe"),
    (
        (
            "customer",
            "client",
            "member",
            "user",
            "person",
            "profile",
            "account",
            "contact",
            "employee",
            "staff",
            "author",
            "student",
            "patient",
        ),
        "user-round",
    ),
    (
        ("booking", "reservation", "appointment", "event", "schedule", "calendar", "meeting"),
        "calendar-days",
    ),
    (("comment", "message", "chat", "review", "feedback", "reply"), "message-square"),
    (("email", "mail", "newsletter"), "mail"),
    (("notification", "alert", "reminder"), "bell"),
    (("setting", "config", "preference", "option", "parameter"), "settings"),
    (("post", "page", "article", "blog", "news", "story"), "newspaper"),
    (("document", "file", "attachment", "report", "contract"), "file-text"),
    (("image", "photo", "picture", "media", "gallery", "avatar"), "image"),
    (("video", "movie", "film"), "video"),
    (("song", "music", "track", "album", "playlist"), "music"),
    (("course", "lesson", "school", "class", "exam"), "graduation-cap"),
    (("task", "todo", "checklist"), "list-checks"),
    (("project", "job", "position", "vacancy"), "briefcase"),
    (("ticket", "issue", "support"), "ticket"),
    (("favorite", "favourite", "wishlist", "like"), "heart"),
    (("rating", "score", "star"), "star"),
    (("vehicle", "car", "fleet"), "car"),
    (("flight", "trip", "travel", "journey"), "plane"),
    (("book", "library", "chapter"), "book-open"),
    (("recipe", "menu", "meal", "restaurant", "food"), "utensils"),
)

ICONS: Final = frozenset(
    {DEFAULT_ICON, *(icon for _, icon in KEYWORDS)}
    | {
        # Interface icons used by templates and scripts.
        "house",
        "layout-dashboard",
        "search",
        "panel-left",
        "chart-line",
        "plus",
        "pencil",
        "trash-2",
        "eye",
        "eye-off",
        "arrow-right",
        "arrow-up-right",
        "arrow-down-right",
        "move-right",
        "log-out",
        "external-link",
        "lock",
        "user",
        "sparkles",
        "circle-alert",
        "command",
        "chevron-down",
        "x",
        "sun",
        "moon",
        "monitor",
        "folder",
        "shield-check",
        "zap",
        "trending-up",
        "trending-down",
        "grip-vertical",
        "sliders-horizontal",
        "check",
    }
)
"""Every icon of the sprite."""

APP_ICONS: Final = {"auth": "shield-check", "admin": "activity", "sites": "globe"}

_CAMEL: Final = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_SEPARATOR: Final = re.compile(r"[^a-z0-9]+")


def _words(model: type[Model]) -> set[str]:
    """Lower-case words of the model's names, plus its class name as one word."""
    meta = model._meta
    object_name = meta.object_name or ""
    text = " ".join(
        (_CAMEL.sub(" ", object_name), str(meta.verbose_name), str(meta.verbose_name_plural))
    )
    words = {word for word in _SEPARATOR.split(text.lower()) if word}
    words.add(object_name.lower())
    return words


def _forms(keyword: str) -> tuple[str, ...]:
    """Return a keyword in the singular and plural ("category" also matches "categories")."""
    forms = (keyword, keyword + "s", keyword + "es")
    return (*forms, keyword[:-1] + "ies") if keyword.endswith("y") else forms


def icon_for_model(model: type[Model], admin: object = None) -> str:
    """Return the icon of ``model``: its admin's ``kora_icon`` if valid, else a guess."""
    chosen = getattr(type(admin), "kora_icon", None) if admin is not None else None
    if isinstance(chosen, str) and chosen:
        if chosen in ICONS:
            return chosen
        logger.warning("Kora has no icon named %r (%s); using a guess.", chosen, model._meta.label)
    words = _words(model)
    for keywords, icon in KEYWORDS:
        if any(not words.isdisjoint(_forms(keyword)) for keyword in keywords):
            return icon
    return DEFAULT_ICON


def icon_for_app(app_label: str) -> str:
    """Return the icon of an application: a few known Django apps, else a folder."""
    return APP_ICONS.get(app_label, "folder")
