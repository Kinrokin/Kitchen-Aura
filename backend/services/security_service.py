# backend/services/security_service.py
# The Kitchen Security Guard - Handles passwords, tokens, and secret keys. 💂

import secrets
import uuid
import structlog
from datetime import datetime, timedelta, timezone
from typing import Any, Dict # Type hinting
from passlib.context import CryptContext
from jose import JWTError, jwt
from opentelemetry import metrics

# Import settings directly
from backend.config import settings, load_key_file # Also import loaded keys

# --- Setup Kitchen Monitoring (Metrics) ---
meter = metrics.get_meter("kitchen.security.service") # Themed meter name

# --- Define Security Mishaps (Exceptions) ---
class SecurityError(Exception): pass
class InvalidTokenError(SecurityError): pass # Specific error for bad tokens/passes

logger = structlog.get_logger(__name__)

class SecurityService:
	"""
	Handles all security operations like password hashing, token creation,
	and token validation. Keeps these concerns separate from other services.
	Designed to be stateless and easily injectable.
	"""
	def __init__(self) -> None:
		# --- Password Hashing Setup (using Argon2id) ---
		# Create the hashing context once - it's expensive to set up repeatedly.
		self.pwd_context = CryptContext(
			# DEFINITIVE FIX: Use the generic scheme 'argon2' (resolves KeyError).
			schemes=["argon2"], 
			deprecated="auto",  # Automatically handle older hash formats if needed
			# Tune these parameters based on your server hardware & security needs
			argon2__memory_cost=settings.ARGON2_MEMORY_COST,
			argon2__time_cost=settings.ARGON2_TIME_COST,
			argon2__parallelism=settings.ARGON2_PARALLELISM
		)
		logger.info("Password hasher configured.", algorithm="argon2id")

		# --- Store Keys & Settings from Config ---
		self.private_key = load_key_file(settings.APP_PRIVATE_KEY_PATH) # Use the key content loaded in config.py
		self.public_key = load_key_file(settings.APP_PUBLIC_KEY_PATH)
		self.algorithm = settings.JWT_ALGORITHM
		self.issuer = settings.JWT_ISSUER
		self.audience = settings.JWT_AUDIENCE
		self.access_token_expiry_minutes = settings.ACCESS_TOKEN_EXPIRE_MINUTES

		# --- Initialize Security Metrics Counters ---
		self.token_reuse_counter = meter.create_counter(
			"kitchen.security.token.reuse.detected", # Themed metric name
			description="Counts occurrences of refresh key reuse detection."
		)
		self.token_refresh_success_counter = meter.create_counter(
			"kitchen.security.token.refresh.success", # Themed metric name
			description="Counts successful refresh key rotations."
		)
		self.login_fail_counter = meter.create_counter(
			"kitchen.security.login.fail", # Themed metric name
			description="Counts failed login attempts."
		)
		logger.info("SecurityService initialized with metrics.")

	# --- Password Handling ---

	def hash_password(self, password: str) -> str:
		"""Generates a secure hash of a plain-text password."""
		logger.debug("Hashing password...") # Avoid logging the password itself
		hashed = self.pwd_context.hash(password)
		logger.debug("Password hashing complete.")
		return hashed

	def verify_password(self, plain_password: str, hashed_password: str) -> bool:
		"""Checks if a plain-text password matches a stored hash. (Slow comparison)."""
		logger.debug("Verifying password...")
		is_valid = self.pwd_context.verify(plain_password, hashed_password)
		logger.debug("Password verification complete.", is_valid=is_valid)
		return is_valid

	# --- Kitchen Pass (JWT Access Token) Handling ---

	def create_kitchen_pass(self, email: str, chef_id: uuid.UUID) -> str: # Renamed method/params
		"""Creates a new, short-lived kitchen pass (JWT access token)."""
		logger.debug("Creating new kitchen pass.", chef_id=str(chef_id))
		expire = datetime.now(timezone.utc) + timedelta(
			minutes=self.access_token_expiry_minutes
		)
		# Claims (information embedded in the pass)
		payload = {
			"sub": str(chef_id), # Subject: Who the pass is for (use immutable ID)
			"email": email,      # Chef's email (optional, for convenience)
			"exp": expire,       # Expiry time
			"iat": datetime.now(timezone.utc), # Issued At time
			"iss": self.issuer,  # Issuer: Who created the pass
			"aud": self.audience,# Audience: Who the pass is intended for
			"jti": str(uuid.uuid4()), # JWT ID: Unique ID for this specific pass (for logging/revocation)
			"type": "access"      # Type claim (distinguishes from refresh tokens if they were JWTs)
		}
		# Sign the payload with the private key
		encoded_jwt = jwt.encode(payload, self.private_key, algorithm=self.algorithm)
		logger.info("New kitchen pass created.", chef_id=str(chef_id), jti=payload["jti"])
		return encoded_jwt

	def decode_kitchen_pass(self, token: str) -> Dict[str, Any]: # Renamed method
		"""Decodes and validates a kitchen pass (JWT access token)."""
		logger.debug("Decoding kitchen pass...")
		try:
			# Verify signature, expiry, audience, issuer automatically
			payload: Dict[str, Any] = jwt.decode(
				token,
				self.public_key, # Use public key for verification
				algorithms=[self.algorithm],
				audience=self.audience,
				issuer=self.issuer
			)
			# Check for essential claims
			chef_id: str | None = payload.get("sub")
			if chef_id is None:
				logger.warning("Invalid pass: missing 'sub' claim.")
				raise InvalidTokenError("Invalid pass: missing subject.")

			logger.debug("Kitchen pass decoded successfully.", chef_id=chef_id, jti=payload.get("jti"))
			return payload

		except jwt.ExpiredSignatureError:
			logger.info("Kitchen pass has expired.") # Info level, expected occurrence
			raise InvalidTokenError("Kitchen pass has expired.")
		except jwt.JWTClaimsError as e:
			logger.warning("Invalid pass claims.", error=str(e))
			raise InvalidTokenError(f"Invalid pass claims: {str(e)}")
		except JWTError as e: # Catch-all for other JWT errors (e.g., bad signature)
			logger.warning("Invalid pass format or signature.", error=str(e))
			raise InvalidTokenError(f"Invalid pass: {str(e)}")

	# --- Refresh Key (Opaque Token) Handling ---

	def create_refresh_key(self) -> str: # Renamed method
		"""Creates a cryptographically secure, random string for a refresh key."""
		# Generate 32 random bytes, encode as 64 hexadecimal characters (256 bits)
		key = secrets.token_hex(32)
		logger.debug("New refresh key generated.")
		return key

	def hash_refresh_key(self, token: str) -> str: # Renamed method
		"""Creates a secure hash of the refresh key for database storage."""
		# Note: Reusing the password hasher here for simplicity.
		# For high-traffic systems, using a faster, non-keyed hash like SHA256
		# might be preferable for high-entropy opaque tokens.
		logger.debug("Hashing refresh key...")
		hashed_key = self.hash_password(token) # Reuse Argon2id for now
		logger.debug("Refresh key hashing complete.")
		return hashed_key
