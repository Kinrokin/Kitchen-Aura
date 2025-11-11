# kitchen_client/client.py
# Your Trusty Kitchen Helper Bot 🤖 - A Client for the Kitchen Aura API

import httpx
import asyncio
from typing import Optional, Any, cast, List, Callable, Dict
from types import TracebackType

# --- Use the Shared Recipe Cards (Schemas) ---
from kitchen_schemas.schemas import TokenResponse, RefreshResponse

# --- Custom Errors for the Client ---

class KitchenAuthError(Exception):
    """Raised when login or token refreshing fails."""
    pass

class KitchenApiError(Exception):
    """Raised for general API request failures (like 404, 409, 500)."""
    def __init__(self, message: str, status_code: int, detail: Any):
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail # Often contains validation errors or specific reasons

# --- The Client Class ---

class KitchenClient:
    """
    A helpful, secure-by-default client for the Kitchen Aura API.
    Handles authentication tokens and automatic refreshing so you don't have to.
    """
    def __init__(self, base_url: str):
        self._access_token: Optional[str] = None    # The current short-lived kitchen pass
        self._refresh_token: Optional[str] = None   # The long-lived key to get new passes
        
        # The underlying messenger bot
        self._client = httpx.AsyncClient(base_url=base_url)
        # Register a function to automatically handle expired passes (401 errors)
        self._client.event_hooks["response"] = [self._handle_expired_pass]
        # A lock to prevent multiple simultaneous attempts to get a new pass
        self._refresh_in_progress = asyncio.Lock()
        
    async def __aenter__(self) -> "KitchenClient":
        """Allows using the client with 'async with'."""
        return self
        
    async def __aexit__(
        self,
        exc_type: Optional[type[BaseException]] = None,
        exc_value: Optional[BaseException] = None,
        traceback: Optional[TracebackType] = None,
    ) -> None:
        """Cleans up the messenger bot when done."""
        await self._client.aclose()
        
    async def login(self, email: str, password: str) -> None:
        """Logs into the kitchen and gets the initial passes."""
        try:
            response = await self._client.post(
                "/api/v1/tokens/", # The login endpoint
                json={"email": email, "password": password}
            )
            response.raise_for_status() # Check for login errors (401, etc.)
            
            # If successful, parse the tokens from the response
            data = TokenResponse.model_validate(response.json())
            self._access_token = data.access_token
            self._refresh_token = data.refresh_token
            
            self._update_auth_header() # Add the new pass to future messages
        except httpx.HTTPStatusError as e:
            # Provide a helpful error if login fails
            error_details = "Unknown error"
            try:
                error_details = e.response.json()
            except Exception: pass # Ignore if response isn't JSON
            raise KitchenAuthError(f"Login failed: {error_details}") from e
            
    def _update_auth_header(self) -> None:
        """Updates the messenger's authorization header with the current pass."""
        if self._access_token:
            self._client.headers["Authorization"] = f"Bearer {self._access_token}"
        else:
            # If no pass, remove the header
            self._client.headers.pop("Authorization", None)
            
    async def _get_new_pass(self) -> bool:
        """Uses the long-lived key (refresh token) to get a new short-lived pass (access token)."""
        if not self._refresh_token:
            # Can't refresh if we don't have the key
            return False
            
        # --- Prevent Stampedes: Only one refresh attempt at a time ---
        async with self._refresh_in_progress:
            # Check if someone else got the new pass while we were waiting for the lock
            current_header = self._client.headers.get("Authorization")
            if current_header and current_header == f"Bearer {self._access_token}":
                return True # Looks like it's already refreshed!

            # --- Make the Refresh Request ---
            # Use a *temporary* messenger bot for this to avoid triggering the _handle_expired_pass hook recursively
            async with httpx.AsyncClient(base_url=self._client.base_url) as refresh_client:
                try:
                    # The refresh endpoint expects the key in a cookie
                    cookies = {"refresh_token": self._refresh_token}
                    response = await refresh_client.post("/api/v1/tokens/refresh", cookies=cookies)
                    
                    if response.status_code == 401:
                        # If the refresh key itself is invalid/expired, clear everything and fail
                        self._access_token = None
                        self._refresh_token = None
                        self._update_auth_header()
                        raise KitchenAuthError("Refresh token is invalid or expired. Please log in again.")
                        
                    response.raise_for_status() # Check for other errors
                    
                    # Success! Store the new pass and key
                    data = RefreshResponse.model_validate(response.json())
                    self._access_token = data.access_token
                    self._refresh_token = data.refresh_token
                    self._update_auth_header() # Update the main messenger's header
                    return True
                    
                except httpx.HTTPError as e:
                    # Handle network errors during refresh
                    raise KitchenAuthError(f"Token refresh request failed: {e}") from e

    async def _handle_expired_pass(self, response: httpx.Response) -> None:
        """
        This function is automatically called after every API response.
        It checks if the pass expired (401 error) and tries to get a new one.
        """
        is_pass_expired_error = response.status_code == 401
        # Make sure this wasn't the refresh attempt itself failing
        is_refresh_url = response.request.url.path.endswith("/refresh")
        
        if is_pass_expired_error and not is_refresh_url:
            print("Current kitchen pass expired, attempting to get a new one...") # User feedback
            try:
                if await self._get_new_pass():
                    print("✅ New kitchen pass obtained. Retrying original request...")
                    # Update the authorization header on the *original* failed request
                    response.request.headers["Authorization"] = self._client.headers["Authorization"]
                    
                    # Resend the original request with the new pass
                    # httpx handles this automatically if you allow it to raise the exception,
                    # but doing it manually gives more control and feedback.
                    new_response = await self._client.send(response.request)
                    
                    # Modify the original response object to contain the new result
                    # This makes the retry transparent to the calling code.
                    response.status_code = new_response.status_code
                    response.headers = new_response.headers
                    response._content = new_response.content
                    response.stream = new_response.stream # Needed for async content reading
                    response._request = new_response.request # Update request info
                    print("Original request retried successfully.")
                else:
                    # Should not happen if _get_new_pass raises ApiAuthError on failure
                    print("Could not get a new pass, original 401 error will proceed.")
            except KitchenAuthError as auth_err:
                # If refreshing failed permanently, let the original 401 error propagate
                print(f"❌ Failed to get a new kitchen pass: {auth_err}")
                # The original 401 response will be returned to the caller.
                pass
                
    # --- Helper for Making Authenticated Requests ---
    
    async def _request(
        self, method: str, url: str, **kwargs: Any
    ) -> Dict[str, Any]:
        """Internal helper to make requests and handle common API errors."""
        try:
            response = await self._client.request(method, url, **kwargs)
            response.raise_for_status() # Raises HTTPStatusError for 4xx/5xx
            # If successful, parse and return the JSON body
            return cast(Dict[str, Any], response.json())
        except httpx.HTTPStatusError as e:
            # If it's a 401, the hook should have handled it or raised KitchenAuthError
            if e.response.status_code == 401:
                raise KitchenAuthError("Authentication failed or token expired after retry.") from e
            # For other errors, raise a more specific ApiError
            error_details = "No details provided."
            try:
                error_details = e.response.json()
            except Exception: pass
            raise KitchenApiError(
                message=f"API request failed: {e.response.status_code}",
                status_code=e.response.status_code,
                detail=error_details
            ) from e
        except httpx.RequestError as e:
            # Handle network-level errors
            raise KitchenApiError(message=f"Network request failed: {e}", status_code=0, detail=str(e)) from e

    # --- Public Methods - Your Kitchen Commands! ---
    
    async def get_my_profile(self) -> Dict[str, Any]:
        """Gets the profile of the currently logged-in chef."""
        return await self._request("GET", "/api/v1/users/me")
        
    async def mark_item_spoiled(self, item_id: str) -> Dict[str, Any]:
        """Marks a specific pantry item as spoiled (wasted)."""
        return await self._request("POST", f"/api/v1/inventory/{item_id}/waste")

    async def mark_item_used(self, item_id: str) -> Dict[str, Any]:
        """Marks a specific pantry item as used (consumed)."""
        return await self._request("POST", f"/api/v1/inventory/{item_id}/consume")

    # Add more methods here corresponding to other API endpoints...
    # async def add_pantry_item(...) -> ...
    # async def list_pantry_items(...) -> ...