"""Database helpers: vendor-specific row estimates."""

from kora.db.counting import approximate_count, estimate_rows, strategy_for

__all__ = ["approximate_count", "estimate_rows", "strategy_for"]
