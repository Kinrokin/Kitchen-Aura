# backend/services/exceptions.py
# Defining the specific kinds of mishaps that can occur in our kitchen services. 🤷‍♀️

class ServiceError(Exception):
    """Base exception for all kitchen service errors."""
    pass

# --- Pantry Service Errors ---

class ItemNotFoundError(ServiceError):
    """Raised when a specific ingredient can't be found in the pantry."""
    pass

class InvalidStateError(ServiceError):
    """Raised when trying to do something to an ingredient that isn't allowed in its current state
       (e.g., trying to use an already spoiled item)."""
    pass

# --- Chef Service Errors ---
# Note: Keep generic name UserAlreadyExistsError for broader potential use,
# even though the service/model is Chef.

class UserAlreadyExistsError(ServiceError):
    """Raised when trying to register a chef with an email that's already taken."""
    pass

class InvalidCredentialsError(ServiceError):
    """Raised during login if the email or password doesn't match."""
    pass

class RefreshTokenError(ServiceError):
    """Raised if the long-lived refresh key is invalid, expired, revoked, or not found."""
    pass

# Add other service-specific exceptions as needed...
# class IngredientDefinitionError(ServiceError): ...