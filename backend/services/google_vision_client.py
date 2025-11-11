import logging
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    RetryError,
    retry_if_exception_type
)
# --- FIX 1: Import exceptions directly to satisfy the test's patch target ---
from google.api_core.exceptions import (
    ServiceUnavailable,
    GatewayTimeout,
    DeadlineExceeded,
    InternalServerError,
    ResourceExhausted
)
from google.cloud import vision

# Set up a logger for this module
log = logging.getLogger(__name__)

# --- Resilience Specification ---
# We can now refer to the exceptions directly
RETRYABLE_EXCEPTIONS = (
    ServiceUnavailable,  # 503
    GatewayTimeout,      # 504
    DeadlineExceeded,    # 504
    InternalServerError, # 500
    ResourceExhausted,   # 429 Too Many Requests
)


class GoogleVisionClient:
    """
    Resilient ASYNCHRONOUS client for the Google Vision API.
    
    This class wraps the Google Vision async client and applies an
    exponential backoff retry strategy for transient API failures.
    """
    
    def __init__(self, client_instance=None):
        """
        Initializes the client.
        
        Args:
            client_instance: (Optional) A mocked client instance,
                             injected for testing purposes.
        """
        # --- FIX 2: Use the AsyncClient to match the async test ---
        self._client = client_instance or vision.ImageAnnotatorAsyncClient()

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=60),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
        reraise=True
    )
    # --- FIX 2: Make the method asynchronous ---
    async def analyze_image_from_bytes(self, image_content: bytes) -> vision.AnnotateImageResponse:
        """
        Performs label detection on an image, wrapped in resilience logic.
        
        Args:
            image_content: The raw bytes of the image.
            
        Returns:
            The full AnnotateImageResponse from Google Vision.
        """
        log.debug("Requesting Google Vision API label detection...")
        
        image = vision.Image(content=image_content)
        features = [vision.Feature(type_=vision.Feature.Type.LABEL_DETECTION)]
        request = vision.AnnotateImageRequest(image=image, features=features)

        # --- FIX 2: Use 'await' for the async network call ---
        response = await self._client.annotate_image(request=request)
        
        if response.error.message:
            log.error(f"Google Vision API returned an error: {response.error.message}")
            
        return response

    def extract_labels_from_response(self, response: vision.AnnotateImageResponse) -> list[str]:
        """Helper method to parse the API response."""
        labels = [label.description for label in response.label_annotations]
        return labels