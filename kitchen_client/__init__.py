# kitchen_client/__init__.py
from .client import KitchenClient, KitchenAuthError, KitchenApiError # Renamed classes

__all__ = ["KitchenClient", "KitchenAuthError", "KitchenApiError"]