"""Security utilities: mobile normalization, IP lookup, DB rate limiting."""
import hashlib
import hmac
import re
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .models import RateLimitEvent

_INDIAN_MOBILE_RE = re.compile(r"^[6-9]\d{9}$")


def normalize_indian_mobile(raw: str) -> str:
    """Normalize an Indian mobile number to 10 digits or raise ValidationError."""
    if not raw:
        raise ValidationError("Enter a valid 10-digit mobile number.")
    cleaned = re.sub(r"[\s\-()]+", "", raw.strip())
    if cleaned.startswith("+"):
        cleaned = cleaned[1:]
    if len(cleaned) == 12 and cleaned.startswith("91"):
        cleaned = cleaned[2:]
    elif len(cleaned) == 11 and cleaned.startswith("0"):
        cleaned = cleaned[1:]
    if not _INDIAN_MOBILE_RE.match(cleaned):
        raise ValidationError(
            "Enter a valid 10-digit Indian mobile number (for example, 99402 68923)."
        )
    return cleaned


def format_indian_mobile(digits: str) -> str:
    if len(digits) == 10 and digits.isdigit():
        return f"+91 {digits[:5]} {digits[5:]}"
    return digits


def get_client_ip(request) -> str:
    """Return client IP, trusting X-Forwarded-For only if TRUSTED_PROXY_COUNT > 0."""
    proxy_count = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
    if proxy_count > 0:
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        parts = [p.strip() for p in xff.split(",") if p.strip()]
        if len(parts) >= proxy_count:
            return parts[-proxy_count]
    return request.META.get("REMOTE_ADDR", "unknown")


def _hash_key(scope: str, identifier: str) -> str:
    secret = settings.SECRET_KEY.encode("utf-8")
    payload = f"{scope}:{identifier.strip().lower()}".encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def _prune_old_events() -> None:
    cutoff = timezone.now() - timedelta(hours=2)
    RateLimitEvent.objects.filter(created_at__lt=cutoff).delete()


def is_rate_limited(scope: str, identifier: str) -> bool:
    limit, window_seconds = settings.RATE_LIMITS[scope]
    window_start = timezone.now() - timedelta(seconds=window_seconds)
    key_hash = _hash_key(scope, identifier)
    count = RateLimitEvent.objects.filter(
        scope=scope,
        key_hash=key_hash,
        created_at__gte=window_start,
    ).count()
    return count >= limit


def record_rate_limit_hit(scope: str, identifier: str) -> None:
    if RateLimitEvent.objects.count() > 500:
        _prune_old_events()
    key_hash = _hash_key(scope, identifier)
    RateLimitEvent.objects.create(scope=scope, key_hash=key_hash)


def clear_rate_limit(scope: str, identifier: str) -> None:
    key_hash = _hash_key(scope, identifier)
    RateLimitEvent.objects.filter(scope=scope, key_hash=key_hash).delete()


def safe_next_url(request, candidate: str, fallback: str) -> str:
    """Allow only same-host non-admin redirects after customer login."""
    if not candidate:
        return fallback
    if candidate.startswith("/shop-admin"):
        return fallback
    if url_has_allowed_host_and_scheme(
        url=candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return fallback
