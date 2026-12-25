"""Authentication helpers for the research messaging API.

Device tokens are opaque bearer credentials bound to one participant and device.
The helpers in this module never log token material.
"""

from fastapi import Request
from sqlalchemy.orm import Session

from .errors import Unauthenticated
from .models import DeviceToken
from .services import DeviceTokenService


def bearer_credential(request: Request) -> str:
    authorization = request.headers.get("Authorization", "")
    scheme, separator, credential = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not credential.strip():
        raise Unauthenticated("A bearer device token is required")
    return credential.strip()


def optional_bearer_credential(request: Request) -> str | None:
    if not request.headers.get("Authorization"):
        return None
    return bearer_credential(request)


def authenticate_device(
    request: Request,
    session: Session,
    *,
    user_id: str | None = None,
    device_id: int | None = None,
) -> DeviceToken:
    token = DeviceTokenService(session).verify_token(bearer_credential(request))
    if user_id is not None and token.user_id != user_id:
        raise Unauthenticated("Device token does not belong to this participant")
    if device_id is not None and token.device_id != device_id:
        raise Unauthenticated("Device token does not belong to this device")
    return token
