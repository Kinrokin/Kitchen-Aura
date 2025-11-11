# backend/utils/limiter.py
from slowapi import Limiter
from slowapi.util import get_remote_address

# Define the global limiter instance here, where it has no reverse dependencies.
# It is accessed globally by the main application and any routers that use it.
limiter = Limiter(key_func=get_remote_address, default_limits=["1000/hour"])