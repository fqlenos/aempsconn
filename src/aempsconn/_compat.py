"""Helpers for the deprecated 1.1.1 compatibility layer."""

import warnings

__all__ = ["MIGRATION_GUIDE_URL", "warn_deprecated"]

MIGRATION_GUIDE_URL = "https://github.com/fqlenos/aempsconn/blob/main/MIGRATION.md"
"""Published location of the migration guide, linked from every deprecation warning."""


def warn_deprecated(old: str, new: str) -> None:
    """Emit a ``DeprecationWarning`` for a 1.1.1 name that has a replacement.

    The warning points at the caller of the function that calls this helper
    (``stacklevel=3``), so that users see their own code in the warning.

    Args:
        old: The deprecated name, for example ``aempsconn.filter``.
        new: What to use instead, already formatted, for example
            ``"`aempsconn.query`"``. It only names public API.
    """
    warnings.warn(
        f"`{old}` is deprecated; use {new}. See {MIGRATION_GUIDE_URL}",
        DeprecationWarning,
        stacklevel=3,
    )
