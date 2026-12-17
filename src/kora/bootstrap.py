"""Start-up orchestration: settings, system checks (augmentation comes in later phases).

Everything here is wrapped in a fail-safe boundary: Kora must never prevent the
project from starting.
"""

from __future__ import annotations

import logging

from django.core import checks

from kora.checks import check_installed_apps, check_model_admins, check_settings
from kora.conf import get_settings

logger = logging.getLogger("kora")


def run() -> None:
    """Register Kora's system checks and load its settings, never raising."""
    try:
        checks.register(check_installed_apps, checks.Tags.compatibility)
        checks.register(check_settings, checks.Tags.compatibility)
        checks.register(check_model_admins, checks.Tags.admin)
        get_settings()
    except Exception:
        logger.exception("Kora failed to start; the Django admin is left untouched.")
