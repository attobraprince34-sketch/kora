"""Searches exposed to the admin: foreign key autocomplete and the palette's search."""

from kora.search.fk_search import FkSearchQuery, FkSearchResult, search_related
from kora.search.global_search import (
    MAX_TERM_LENGTH,
    MIN_TERM_LENGTH,
    SearchHit,
    SearchResult,
    search_objects,
)

__all__ = [
    "MAX_TERM_LENGTH",
    "MIN_TERM_LENGTH",
    "FkSearchQuery",
    "FkSearchResult",
    "SearchHit",
    "SearchResult",
    "search_objects",
    "search_related",
]
