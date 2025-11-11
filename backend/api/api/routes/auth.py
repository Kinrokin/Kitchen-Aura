# backend/api/api/routes/auth.py
from fastapi import (
    APIRouter, Depends, Response, Request, 
    HTTPException, status
)
from sqlalchemy.ext.asyncio import AsyncSession
from backend.api.schemas import (
    AccessToken, TokenRequest, TokenResponse, RefreshResponse
)
from backend.database import get_pantry_session
from backend.api.dependencies import get_chef_service
from backend.services.user_service import ChefService
from backend.services.exceptions import InvalidCredentialsError, RefreshTokenError
from backend.config import settings

# --- FINAL FIX: Import limiter from isolated utility file ---
# This breaks the circular dependency loop by importing from a neutral module.
from backend.utils.limiter import limiter 

router = APIRouter()

# --- Helpers for Setting/Clearing the Refresh Key Cookie ---

def set_refresh_key_cookie(response: Response, token: str) -> None:
    """Sets the long-lived refresh key in a secure HttpOnly cookie."""
    response.set_cookie(
        key="refresh_token", 
        value=token,         
        httponly=True,       
        secure=True,         
        samesite="strict",   
        path="/api/v1/tokens", 
        expires=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    )

def clear_refresh_key_cookie(response: Response) -> None:
    """Removes the refresh key cookie upon logout or error."""
    response.delete_cookie(
        key="refresh_token",
        httponly=True,
        secure=True,
        samesite="strict",
        path="/api/v1/tokens"
    )

# --- Authentication Endpoints ---

@router.post(
    "/", # Corresponds to POST /api/v1/tokens/
    response_model=TokenResponse,
    summary="Chef Login"
)
@limiter.limit("10/minute") # Apply rate limiting
async def login_for_kitchen_pass(
    request: Request,
    response: Response,
    credentials: TokenRequest,
    session: AsyncSession = Depends(get_pantry_session),
    chef_service: ChefService = Depends(get_chef_service),
) -> TokenResponse:
    """
    Authenticates a chef.
    """
    try:
        access_token, raw_refresh_token = await chef_service.authenticate_and_create_tokens(
            email=credentials.email, password=credentials.password
        )
        set_refresh_key_cookie(response, raw_refresh_token)
        return TokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh_token
        )

    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

@router.post(
    "/refresh", # Corresponds to POST /api/v1/tokens/refresh
    response_model=RefreshResponse,
    summary="Get a New Kitchen Pass"
)
@limiter.limit("60/minute") # Apply rate limiting
async def refresh_kitchen_pass(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_pantry_session),
    chef_service: ChefService = Depends(get_chef_service),
) -> RefreshResponse:
    """
    Rotates authentication tokens.
    """
    raw_refresh_token = request.cookies.get("refresh_token")
    if not raw_refresh_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing refresh key cookie.")

    try:
        new_access_token, new_refresh_token = await chef_service.refresh_access_token(
            raw_refresh_token
        )
        set_refresh_key_cookie(response, new_refresh_token)
        return RefreshResponse(
            access_token=new_access_token,
            refresh_token=new_refresh_token
        )
    except RefreshTokenError as e:
        clear_refresh_key_cookie(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(e))

@router.post(
    "/logout", # Corresponds to POST /api/v1/tokens/logout
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Chef Logout"
)
async def logout_chef(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_pantry_session),
    chef_service: ChefService = Depends(get_chef_service),
) -> Response:
    """
    Securely logs the user out.
    """
    raw_refresh_token = request.cookies.get("refresh_token")
    if raw_refresh_token:
        await chef_service.logout_chef(raw_refresh_token)
    clear_refresh_key_cookie(response)
    return Response(status_code=status.HTTP_204_NO_CONTENT)