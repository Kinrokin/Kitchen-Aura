# backend/services/user_service.py
# The Head Chef - Manages chef accounts and kitchen access. 👨‍🍳

import structlog
from uuid import UUID, uuid4
from datetime import datetime, timedelta, timezone
from typing import Tuple # For type hinting return values
from fastapi import BackgroundTasks

# Import pantry structures (models) and organizers (repositories)
from backend.models import Chef, RefreshToken # Renamed model
from backend.repositories import IChefRepository, IRefreshTokenRepository # Renamed repo

# Import security tools and known mishaps (exceptions)
from backend.services.security_service import SecurityService
from backend.services.exceptions import (
    UserAlreadyExistsError, # Keep generic name
    InvalidCredentialsError,
    RefreshTokenError
)
# Import settings and background task functions
from backend.config import settings
from backend.notifications import send_welcome_email

logger = structlog.get_logger(__name__) # Get configured logger

class ChefService: # Renamed class
    """Handles business logic related to chefs (users) and authentication."""
    def __init__(
        self,
        chef_repo: IChefRepository, # Renamed repo
        token_repo: IRefreshTokenRepository,
        security_service: SecurityService
    ):
        """Initializes the Head Chef with necessary helpers."""
        self.chef_repo = chef_repo
        self.token_repo = token_repo
        self.security_service = security_service

    async def create_chef( # Renamed method
        self,
        email: str,
        password: str,
        background_tasks: BackgroundTasks # For sending welcome email
    ) -> Chef:
        """Registers a new chef in the system."""
        logger.debug("service.chef.create.started", email=email)
        # Check if a chef with this email already exists
        existing_chef = await self.chef_repo.get_by_email(email)
        if existing_chef:
            logger.warning("service.chef.create.email_exists", email=email)
            raise UserAlreadyExistsError(f"A chef with email {email} already exists.")

        # Hash the password securely before storing
        hashed_password = self.security_service.hash_password(password)

        # Create the new Chef object
        new_chef = Chef(
            email=email,
            hashed_password=hashed_password
            # is_active defaults to True
        )
        # Ask the repository to add the chef to the session
        await self.chef_repo.add(new_chef)
        # Note: DB commit happens in the get_pantry_session dependency

        # Log success (chef_id might not be available until after commit/refresh in route)
        logger.info("service.chef.create.added_to_session", email=email)

        # Schedule the welcome email to be sent after the response is returned
        background_tasks.add_task(
            send_welcome_email,
            to_email=new_chef.email
        )
        logger.debug("service.chef.create.welcome_email_scheduled", email=email)

        return new_chef

    async def authenticate_and_create_tokens(
        self, email: str, password: str
    ) -> Tuple[str, str]:
        """Authenticates a chef and creates new access/refresh tokens."""
        logger.debug("service.chef.authenticate.started", email=email)
        # Find the chef by email
        chef = await self.chef_repo.get_by_email(email)

        # --- Security: Timing Attack Prevention ---
        # Check if chef exists *and* password matches using the security service.
        # This verify function is slow by design.
        is_valid_password = False
        if chef:
            is_valid_password = self.security_service.verify_password(
                password, chef.hashed_password
            )

        # If either chef doesn't exist OR password doesn't match...
        if not chef or not is_valid_password:
            # If the user didn't exist, run a dummy hash verification
            # to make the response time roughly the same as a valid user with a wrong password.
            if not chef:
                self.security_service.verify_password(password, "dummy-hash-to-equalize-timing")

            # Record the failed login attempt metric
            self.security_service.login_fail_counter.add(1, {"email": email})
            logger.warning("service.chef.authenticate.failed", email=email)
            raise InvalidCredentialsError("Incorrect email or password.")

        # --- Authentication Successful ---
        logger.info("service.chef.authenticate.success", chef_id=str(chef.chef_id))

        # Create a new short-lived kitchen pass (access token)
        access_token = self.security_service.create_kitchen_pass( # Renamed method
            email=chef.email, chef_id=chef.chef_id
        )
        # Create a new long-lived refresh key (opaque string)
        raw_refresh_token = self.security_service.create_refresh_key() # Renamed method
        # Hash the refresh key for secure storage
        token_hash = self.security_service.hash_refresh_key(raw_refresh_token) # Renamed method

        # Calculate expiry for the refresh key
        expires = datetime.now(timezone.utc) + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS
        )
        # Create the database record for the refresh key
        db_refresh_token = RefreshToken(
            chef_id=chef.chef_id, # Renamed field
            token_hash=token_hash,
            expires_at=expires,
            family_id=uuid4() # Start a new token family for this login session
        )
        # Add the token to the session
        await self.token_repo.add(db_refresh_token)

        logger.debug("service.chef.authenticate.tokens_created", chef_id=str(chef.chef_id))
        # Return the raw (unhashed) tokens
        return access_token, raw_refresh_token

    async def refresh_access_token(
        self, provided_refresh_token: str
    ) -> Tuple[str, str]:
        """Validates a refresh key and issues a new pass and key (token rotation)."""
        logger.debug("service.chef.refresh.started")
        # Hash the provided key to look it up in the database
        token_hash = self.security_service.hash_refresh_key(provided_refresh_token) # Renamed method
        # Find the token record, including the associated chef details
        db_token = await self.token_repo.get_by_token_hash_with_chef(token_hash) # Renamed method

        # --- Validation Checks ---
        if not db_token:
            # Token doesn't exist (or was already used and deleted/revoked immediately)
            logger.warning("service.chef.refresh.not_found")
            raise RefreshTokenError("Refresh key not found or already used.")

        if db_token.revoked:
            # *** Security: Refresh Key Reuse Detected! ***
            # This key was already used to get a new token. Revoke the whole family.
            logger.error(
                "service.chef.refresh.reuse_detected",
                family_id=str(db_token.family_id),
                chef_id=str(db_token.chef_id)
            )
            # Record the security event metric
            self.security_service.token_reuse_counter.add(
                1, {"chef_id": str(db_token.chef_id)} # Renamed attribute
            )
            # Nuke the entire token family
            await self.token_repo.revoke_family(db_token.family_id)
            raise RefreshTokenError("Refresh key reuse detected. All sessions revoked.")

        if db_token.expires_at < datetime.now(timezone.utc):
            # Token has expired naturally
            logger.info("service.chef.refresh.expired", token_id=str(db_token.token_id))
            raise RefreshTokenError("Refresh key has expired.")

        if not db_token.chef or not db_token.chef.is_active:
            # The chef associated with this token is inactive/deleted
            logger.warning("service.chef.refresh.chef_inactive", chef_id=str(db_token.chef_id))
            raise RefreshTokenError("Chef associated with this key is inactive.")

        # --- Token Rotation Logic ---
        logger.debug("service.chef.refresh.valid", token_id=str(db_token.token_id))
        # 1. Immediately revoke the token that was just used
        db_token.revoked = True

        # 2. Create a new kitchen pass (access token) for the same chef
        new_access_token = self.security_service.create_kitchen_pass( # Renamed method
            email=db_token.chef.email, chef_id=db_token.chef.chef_id
        )
        # 3. Create a new refresh key (opaque string)
        new_raw_refresh_token = self.security_service.create_refresh_key() # Renamed method
        # 4. Hash the new refresh key
        new_token_hash = self.security_service.hash_refresh_key(new_raw_refresh_token) # Renamed method
        # 5. Calculate the expiry for the new refresh key
        new_expires = datetime.now(timezone.utc) + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS
        )

        # 6. Create the new refresh token DB record, linking it to the old one
        new_db_token = RefreshToken(
            chef_id=db_token.chef_id, # Same chef
            token_hash=new_token_hash,
            expires_at=new_expires,
            family_id=db_token.family_id,      # Belongs to the same family
            previous_token_id=db_token.token_id # Links the rotation chain
        )
        # 7. Add the new token to the session
        await self.token_repo.add(new_db_token)

        # Record successful refresh metric
        self.security_service.token_refresh_success_counter.add(
            1, {"chef_id": str(db_token.chef_id)} # Renamed attribute
        )
        logger.info("service.chef.refresh.success", chef_id=str(db_token.chef_id))

        # Return the raw (unhashed) new tokens
        return new_access_token, new_raw_refresh_token

    async def logout_chef(self, provided_refresh_token: str) -> None: # Renamed method
        """Logs out a chef by revoking the entire token family."""
        logger.debug("service.chef.logout.started")
        # Hash the provided key to find its record
        token_hash = self.security_service.hash_refresh_key(provided_refresh_token) # Renamed method
        db_token = await self.token_repo.get_by_token_hash(token_hash)

        # Only revoke if the token exists and wasn't already revoked
        if db_token and not db_token.revoked:
            await self.token_repo.revoke_family(db_token.family_id)
            logger.info(
                "service.chef.logout.family_revoked",
                family_id=str(db_token.family_id),
                chef_id=str(db_token.chef_id)
            )
        else:
            logger.debug("service.chef.logout.token_not_found_or_revoked")