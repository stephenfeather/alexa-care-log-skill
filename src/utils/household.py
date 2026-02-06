"""Household ID derivation from Alexa User ID."""

import hashlib


def derive_household_id(alexa_user_id: str) -> str:
    """
    Derive a stable household ID from the Alexa User ID.

    Args:
        alexa_user_id: The userId from context.System.user.userId

    Returns:
        A 16-character hex string derived from SHA-256 hash

    The household ID is:
    - Stable: Same user ID always produces same household ID
    - Isolated: Different Amazon accounts get different IDs
    - Opaque: Cannot reverse to get the original user ID
    """
    if not alexa_user_id:
        raise ValueError("Alexa user ID is required")

    # Create SHA-256 hash of the user ID
    hash_bytes = hashlib.sha256(alexa_user_id.encode("utf-8")).hexdigest()

    # Truncate to 16 characters for readability while maintaining uniqueness
    return hash_bytes[:16]
