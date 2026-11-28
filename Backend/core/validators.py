"""
EduSphere LMS

Validation Utilities

Commit 5.6
"""

from core.exceptions import ValidationError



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

    try:
        value = int(value)

    except (TypeError, ValueError):

        raise ValidationError(
            f"{field_name} must be an integer."
        )


    if value <= 0:

        raise ValidationError(
            f"{field_name} must be positive."
        )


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
