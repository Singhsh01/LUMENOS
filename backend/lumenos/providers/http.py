import httpx

from ..config import get_settings
from .base import ProviderError

MAX_IMAGE_BYTES = 64 * 1024 * 1024


def call(method: str, url: str, **kw) -> httpx.Response:
    """One HTTP call with failures sorted by whether a retry could double-charge."""
    timeout = httpx.Timeout(kw.pop("timeout", get_settings().provider_timeout_seconds), connect=15)
    try:
        response = httpx.request(method, url, timeout=timeout, follow_redirects=False, **kw)
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise ProviderError("unavailable", "Could not reach the provider.", retryable=True) from exc
    except httpx.TimeoutException as exc:
        raise ProviderError(
            "timeout", "The provider did not answer in time. The request may still have been processed and billed."
        ) from exc
    except httpx.HTTPError as exc:
        raise ProviderError("network", "The connection to the provider broke off during the request.") from exc
    if response.status_code < 300:
        return response
    detail = _detail(response)
    status = response.status_code
    if status in (401, 403):
        raise ProviderError("invalid_credentials", f"The provider refused this API key. {detail}")
    if status == 402:
        raise ProviderError("provider_balance", f"The provider account has no credit left. {detail}")
    if status == 429:
        raise ProviderError("rate_limited", f"The provider is rate limiting this key. {detail}", retryable=True)
    if status in (400, 404, 422):
        raise ProviderError("rejected", f"The provider rejected the request. {detail}")
    if status == 503:
        raise ProviderError("unavailable", f"The provider is unavailable. {detail}", retryable=True)
    raise ProviderError("provider_error", f"The provider failed with HTTP {status}. {detail}")


def _detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    error = body.get("error", body.get("detail", "")) if isinstance(body, dict) else ""
    message = error.get("message", "") if isinstance(error, dict) else error
    return str(message)[:300]


def json_body(response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError as exc:
        raise ProviderError("malformed_response", "The provider answered with something that is not JSON.") from exc
    if not isinstance(body, dict):
        raise ProviderError("malformed_response", "The provider answered in an unexpected shape.")
    return body
