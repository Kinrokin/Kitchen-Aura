"""Compatibility alias for the authenticated chef dependency."""
from backend.api.dependencies import get_current_chef as get_current_user

__all__ = ["get_current_user"]
