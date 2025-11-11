import pytest
import pytest_asyncio
# --- ADD AsyncMock for asynchronous testing ---
from unittest.mock import MagicMock, AsyncMock 
from google.api_core.exceptions import DeadlineExceeded, InternalServerError, ResourceExhausted 
from tenacity import RetryError

# Use absolute path (the reliable path established by conftest.py)
from backend.services.google_vision_client import GoogleVisionClient 

# A sample image byte stream for testing
SAMPLE_IMAGE_BYTES = b"fake_image_data_for_test" 

# --- Fixture for Mocked Client Instance ---

@pytest_asyncio.fixture
def mock_vision_client_instance(mocker):
    """
    Provides a clean, mocked GoogleVisionClient instance for each test.
    Mocks the internal ImageAnnotatorAsyncClient.
    """
    # 1. Ensure mock exceptions match the actual exceptions used by tenacity
    mocker.patch(
        "backend.services.google_vision_client.DeadlineExceeded", 
        new=DeadlineExceeded
    )
    mocker.patch(
        "backend.services.google_vision_client.InternalServerError", 
        new=InternalServerError
    )
    
    # 2. Mock the actual Google API client instance's method
    mock_client = MagicMock()
    
    # Replace the actual client class with our mock during instantiation
    # FIX: Correct mock path to 'vision' (not 'vision_v1')
    mocker.patch(
        "backend.services.google_vision_client.vision.ImageAnnotatorAsyncClient", 
        return_value=mock_client
    )
    
    # 3. Instantiate the service under test
    client_instance = GoogleVisionClient(client_instance=mock_client)
    
    # --- CRITICAL FIX: Replace the synchronous mock method with AsyncMock ---
    # The client instance must use AsyncMock for the awaitable method.
    client_instance._client.annotate_image = AsyncMock() 
    
    # Expose the client mock on the instance for easier assertion access in tests
    client_instance.client = client_instance._client 
    return client_instance

# --- Test Case 1: Successful Recovery (Zero-Entropy Resilience) ---

@pytest.mark.asyncio
async def test_analyze_image_recovers_after_transient_failure(mock_vision_client_instance):
    """
    Confirms the client retries after transient errors and succeeds on the third attempt.
    """
    # Arrange
    mock_call = mock_vision_client_instance.client.annotate_image
    
    # Mock the full AnnotateImageResponse structure expected by the client's internal logic
    mock_response = MagicMock()
    mock_response.label_annotations = [MagicMock(description="SUCCESSFUL OCR TEXT")]
    mock_response.error.message = None 

    # Set up the side effect: Failures followed by success
    # NOTE: Since mock_call is now an AsyncMock, side_effect will be awaited correctly.
    mock_call.side_effect = [
        InternalServerError("Simulated 500: Transient service error 1"),
        DeadlineExceeded("Simulated Network Timeout: Transient failure 2"),
        mock_response  # Success on the 3rd attempt
    ]

    # Act
    # Correct method name: analyze_image_from_bytes
    result_response = await mock_vision_client_instance.analyze_image_from_bytes(SAMPLE_IMAGE_BYTES)

    # Assert
    # Assert against the final expected output (parsed labels)
    parsed_labels = mock_vision_client_instance.extract_labels_from_response(result_response)
    
    assert "SUCCESSFUL OCR TEXT" in parsed_labels
    assert mock_call.call_count == 3

# --- Test Case 2: Fatal Failure (Clean System Crash) ---

@pytest.mark.asyncio
async def test_analyze_image_fails_cleanly_after_all_retries_exhausted(mock_vision_client_instance):
    """
    Confirms that when the maximum number of retries (5) is reached, 
    a single, persistent exception is raised cleanly.
    """
    # Arrange
    mock_call = mock_vision_client_instance.client.annotate_image
    
    # Define a single error to be raised repeatedly for all attempts
    mock_call.side_effect = InternalServerError("Simulated 500: Persistent Failure")

    # Act & Assert
    # The client code uses stop_after_attempt(5). The first attempt is 1, followed by 4 retries.
    # The test needs to catch the original error type after the retries are exhausted.
    with pytest.raises(InternalServerError): 
        await mock_vision_client_instance.analyze_image_from_bytes(SAMPLE_IMAGE_BYTES)

    # Assert
    # Check that the call count reached the limit (5 total attempts)
    assert mock_call.call_count == 5