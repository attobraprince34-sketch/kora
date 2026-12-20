"""One object seen from the admin: its related objects and a quick look at its fields."""

from kora.objects.access import find_object
from kora.objects.peek import MAX_FIELDS, Peek, PeekField, peek
from kora.objects.related import MAX_GROUPS, RelatedGroup, related_groups

__all__ = [
    "MAX_FIELDS",
    "MAX_GROUPS",
    "Peek",
    "PeekField",
    "RelatedGroup",
    "find_object",
    "peek",
    "related_groups",
]
