# Reading Grandma's Secret Recipe Book (Settings)

import os
from typing import Optional, TextIO
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
import logging

class KitchenSettings(BaseSettings):
    """
    Centralized, typed settings for our Kitchen Aura API.
    Loads from environment variables and/or a .env file.
    Key paths are specified via env vars, content loaded separately.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # CRITICAL FIX: Ignore environment variables not explicitly defined in this class
        extra='ignore' 
    )

    # --- Application Environment ---
    APP_ENV: str = "development" # 'development' or 'production'

    # --- LLM / Pillar 1 ---
    OPENAI_API_KEY: Optional[str] = None # For the future real client

    # --- Security & Secret Ingredients ---
    APP_PRIVATE_KEY_PATH: str = "/etc/secrets/private.pem" # Path inside container
    APP_PUBLIC_KEY_PATH: str = "/etc/secrets/public.pem" # Path inside container

    # Password Hashing Settings
    ARGON2_TIME_COST: int = 3
    ARGON2_MEMORY_COST: int = 65536
    ARGON2_PARALLELISM: int = 1

    # Token Settings
    JWT_ALGORITHM: str = "RS256"
    JWT_ISSUER: str = "kitchen-aura-auth"
    JWT_AUDIENCE: str = "kitchen-aura-client"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 60

    # --- Pantry (Database) Connection ---
    DATABASE_URL: str = "postgresql+psycopg2://user:pass@localhost/mydb"
    ASYNC_DATABASE_URL: str = "postgresql+asyncpg://user:pass@localhost/mydb"

    # --- Observability ---
    OTEL_EXPORTER_OTLP_ENDPOINT: Optional[str] = None

    # --- Seeder ---
    API_BASE_URL: str = "http://localhost:8000"

# --- Load settings ---
try:
    settings = KitchenSettings()
except Exception as e:
    logging.critical(f"FATAL: Error loading base settings: {e}", exc_info=True)
    raise RuntimeError(f"Error loading base settings: {e}") from e


# --- Helper Function for Loading Key Files ---
def load_key_file(path_str: str) -> str: # Takes string path from settings
    """Loads a key file from the given path with specific error handling."""
    path = Path(path_str) # Convert to Path object
    logging.info(f"Attempting to load key file from: {path}")
    try:
        # Use Path object's open method
        with path.open('r') as f:
            content = f.read()
            if not content:
                raise ValueError("Key file content is empty.")
            logging.info(f"Key file loaded successfully from {path}.")
            return content
    except IsADirectoryError as e:
        # Specific, helpful error for the previously detected issue
        logging.critical(f"FATAL: Key path '{path}' points to a directory, not a file.")
        logging.critical("Check docker-compose.yml volume mount configuration.")
        raise RuntimeError(
            f"Key path '{path}' is a directory, not a file. Check volume mounts."
        ) from e
    except FileNotFoundError as e:
        # Handle the common case where the file is simply missing
        logging.critical(f"FATAL: Key file not found at '{path}'.")
        logging.critical(f"Check configuration (env var or default), file existence, and volume mounts.")
        raise RuntimeError(
            f"Key file not found at '{path}'. Check configuration and file existence."
        ) from e
    except PermissionError as e:
        # Handle permissions issues
        logging.critical(f"FATAL: Permission denied trying to read key file at '{path}'.")
        logging.critical("Check container user permissions and volume mount permissions.")
        raise RuntimeError(
            f"Permission denied to read key file at '{path}'. Check permissions."
        ) from e
    except ValueError as e: # Catch empty file content
        logging.critical(f"FATAL: {e} at path '{path}'")
        raise RuntimeError(f"{e} at path '{path}'") from e
    except Exception as e:
        # Catch any other unforeseen issues during file reading
        logging.critical(f"FATAL: Unexpected error reading key file at '{path}': {e}", exc_info=True)
        raise RuntimeError(f"Unexpected error reading key file at '{path}': {e}") from e


# --- Load Key Content Manually using Helper ---
APP_PRIVATE_KEY: Optional[str] = None # Module-level variable
APP_PUBLIC_KEY: Optional[str] = None # Module-level variable

try:
    # Attempt to load keys using the file paths defined in settings
    APP_PRIVATE_KEY = load_key_file(settings.APP_PRIVATE_KEY_PATH)
    APP_PUBLIC_KEY = load_key_file(settings.APP_PUBLIC_KEY_PATH)

except RuntimeError:
    # This block ensures that if key loading fails (due to FileNotFoundError locally),
    # the program uses safe placeholder values instead of crashing.
    logging.warning(
        "WARNING: Failed to load private/public keys from disk. Using placeholders for local/migration operation."
    )
    APP_PRIVATE_KEY = "LOCAL_PLACEHOLDER_PRIVATE_KEY"
    APP_PUBLIC_KEY = "LOCAL_PLACEHOLDER_PUBLIC_KEY"