# backend/notifications.py
# Sending little notes and updates from the kitchen 💌

import asyncio
import structlog

logger = structlog.get_logger(__name__) # Use our configured logger

async def send_welcome_email(to_email: str) -> None:
    """
    Sends a friendly welcome message to a new chef.
    Runs in the background so it doesn't delay the registration response.
    (This is currently a placeholder simulation).
    """
    logger.info("task.send_welcome_email.preparing", recipient=to_email)
    try:
        # Simulate sending the email (e.g., calling an email service API)
        await asyncio.sleep(1.5) # Pretend it takes 1.5 seconds
        # In a real app:
        # email_client = get_email_client()
        # await email_client.send(
        #     to=to_email,
        #     subject="Welcome to the Kitchen Aura!",
        #     body="Glad to have you cook with us!"
        # )
        logger.info("task.send_welcome_email.sent", recipient=to_email)
    except Exception as e:
        # Log failures, but don't crash the main app
        logger.error(
            "task.send_welcome_email.failed",
            recipient=to_email,
            error=str(e),
            exc_info=True # Include traceback if available
        )