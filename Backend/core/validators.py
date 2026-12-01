"""
EduSphere LMS

Validation Utilities

Commit 5.6
"""

from core.exceptions import ValidationError
from decimal import Decimal
import math
import re



def validate_required(
    value,
    field_name
):

    if value is None or value == "":
        raise ValidationError(
            f"{field_name} is required."
        )

    return True



def validate_positive_integer(
    value,
    field_name
):

    # Reject lossy coercion (True, 1.9, NaN), while retaining integral
    # Oracle NUMBER values and ordinary numeric strings from legacy clients.
    if isinstance(value, str):
        raw = value.strip()
        if not re.fullmatch(r"[0-9]{1,38}", raw):
            raise ValidationError(f"{field_name} must be an integer.")
        value = int(raw)
    elif isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValidationError(f"{field_name} must be an integer.")
    elif (isinstance(value, float) and not math.isfinite(value)) or (
            isinstance(value, Decimal) and not value.is_finite()):
        raise ValidationError(f"{field_name} must be an integer.")
    if not 0 < value < 10**38 or int(value) != value:
        raise ValidationError(f"{field_name} must be a positive integer within the supported range.")
    return True



def validate_role(
    role,
    allowed_roles
):

    if role not in allowed_roles:

        raise ValidationError(
            "Invalid role."
        )

    return True


def validate_hosted_url(value, field_name='file_url', required=True):
    """Only store safe hosted HTTP(S) resources, never executable URI schemes."""
    from urllib.parse import urlsplit
    if value in ('', None) and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > 500:
        raise ValidationError(f'{field_name} must be a hosted URL of at most 500 characters.')
    value = value.strip()
    try:
        parsed = urlsplit(value)
        valid = (parsed.scheme.lower() in ('http', 'https')
                 and bool(parsed.hostname) and not parsed.username and not parsed.password
                 and not any(ord(char) < 32 or char == chr(92) for char in value))
        # malformed port, IPv6, etc. should be rejected before it reaches the DB
        _ = parsed.port
    except ValueError:
        valid = False
    if not valid:
        raise ValidationError(f'{field_name} must be a valid HTTP(S) URL without credentials.')
    return value
