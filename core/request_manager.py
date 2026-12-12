"""
Core Request Manager: Centralized HTTP client with rate limiting and retry logic.

All providers and plugins MUST use this HTTP client for external requests.
This ensures:
- Consistent rate limiting across all providers
- Unified retry and backoff behavior
- Centralized configuration management
- Prevention of thundering herd problems
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import requests
from requests import Response

from core.rate_limiter import GlobalRateLimiter
from core.settings import config_manager


@dataclass
class RetryConfig:
    """Configuration for retry behavior."""

    max_retries: int = 3
    base_backoff: float = 0.5  # seconds
    max_backoff: float = 8.0  # seconds
    jitter: float = 0.25  # +/- 25%


@dataclass
class RateLimitConfig:
    """Configuration for rate limiting."""

    # Requests per second allowed; defaults to 1 RPS to prevent API abuse
    requests_per_second: float = 1.0
    # Token bucket capacity (burst size) - Not currently used but good for future
    burst: int = 1


class HttpError(Exception):
    """Exception raised for HTTP errors."""

    def __init__(
        self, message: str, status: int | None = None, response: Response | None = None
    ):
        super().__init__(message)
        self.status = status
        self.response = response


class RequestManager:
    """
    Central HTTP client with provider-configurable rate-limiting and retries.

    Rate limits and retry settings are looked up per provider via StorageService
    service config (e.g. service_config keys under `<provider>.rate_limit.*`).

    Usage by providers:
        In PluginBase subclass:
        response = self.http.get(url)
        response = self.http.post(url, json=data)
    """

    def __init__(
        self,
        provider: str,
        session_factory: Callable[[], requests.Session] | None = None,
        retry: RetryConfig | None = None,
        rate: RateLimitConfig | None = None,
    ):
        """
        Initialize RequestManager for a specific provider.

        Args:
            provider: Provider name (used for config lookup)
            session_factory: Optional factory to create custom requests.Session
            retry: Optional RetryConfig; if None, loaded from storage config
            rate: Optional RateLimitConfig; if None, loaded from storage config
        """
        self.provider = provider
        self._session = session_factory() if session_factory else requests.Session()
        self.retry = retry or RetryConfig()
        self.rate = rate or self._load_rate_limit_from_config()

    def _load_rate_limit_from_config(self) -> RateLimitConfig:
        """Load rate limit configuration from config_manager."""
        # Try provider-specific rate config; fall back to default 1 RPS
        creds = config_manager.get_service_credentials(self.provider)
        rps = creds.get("rate_limit.requests_per_second") if creds else None
        try:
            return (
                RateLimitConfig(requests_per_second=float(rps))
                if rps is not None
                else RateLimitConfig(requests_per_second=1.0)
            )
        except (TypeError, ValueError):
            return RateLimitConfig(requests_per_second=1.0)

    def _apply_rate_limit(self, url: str):
        """Apply rate limiting before making a request using global rate limiter."""
        if not self.rate.requests_per_second or self.rate.requests_per_second <= 0:
            return
        GlobalRateLimiter.get_instance().wait_for_url(
            url, self.rate.requests_per_second
        )

    def _should_retry(
        self, resp: Response | None, exc: Exception | None, attempt: int
    ) -> bool:
        """Determine if a request should be retried."""
        if attempt >= self.retry.max_retries:
            return False
        if exc is not None:
            return True  # network/timeout/etc.
        if resp is None:
            return False
        # Retry on 429 (Too Many Requests) and 5xx (Server Errors)
        if resp.status_code == 429 or 500 <= resp.status_code < 600:
            return True
        return False

    def _backoff_sleep(self, attempt: int, resp: Response | None = None):
        """Apply exponential backoff with jitter, respecting Retry-After header if present."""
        if resp is not None:
            retry_after = resp.headers.get("Retry-After")
            if retry_after:
                try:
                    delay = float(retry_after)
                    time.sleep(max(0.0, delay))
                    return
                except (ValueError, TypeError):
                    try:
                        from email.utils import parsedate_to_datetime

                        dt = parsedate_to_datetime(retry_after)
                        delay = (dt - datetime.now(UTC)).total_seconds()
                        if delay > 0:
                            time.sleep(min(delay, self.retry.max_backoff))
                            return
                    except Exception:
                        pass
        back = min(
            self.retry.base_backoff * (2 ** (attempt - 1)), self.retry.max_backoff
        )
        jitter_factor = 1 + random.uniform(-self.retry.jitter, self.retry.jitter)
        time.sleep(back * jitter_factor)

    def request(self, method: str, url: str, **kwargs) -> Response:
        """
        Make an HTTP request with automatic retries and rate limiting.

        Args:
            method: HTTP method (GET, POST, PUT, DELETE, etc.)
            url: URL to request
            **kwargs: Additional arguments to pass to requests.Session.request()

        Returns:
            Response object

        Raises:
            HttpError: If the request fails after all retries
        """
        attempt = 0
        last_resp: Response | None = None
        timeout = kwargs.get("timeout", 15)
        max_retries = kwargs.pop("max_retries", None)
        req_kwargs = {k: v for k, v in kwargs.items() if k != "timeout"}

        while True:
            attempt += 1
            try:
                self._apply_rate_limit(url)
                resp = self._session.request(method, url, timeout=timeout, **req_kwargs)
                should_retry = not (max_retries is not None and attempt >= max_retries) and self._should_retry(
                    resp, None, attempt
                )
                if not should_retry:
                    if resp.status_code >= 400:
                        raise HttpError(
                            f"HTTP {resp.status_code} for {url}",
                            status=resp.status_code,
                            response=resp,
                        )
                    return resp
                last_resp = resp
            except Exception as e:
                should_retry = not (max_retries is not None and attempt >= max_retries) and self._should_retry(
                    None, e, attempt
                )
                if not should_retry:
                    if isinstance(e, HttpError):
                        raise e
                    raise HttpError(f"HTTP error for {url}: {e}")

            self._backoff_sleep(attempt, resp=last_resp)

    def get(self, url: str, **kwargs) -> Response:
        """Make a GET request."""
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> Response:
        """Make a POST request."""
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs) -> Response:
        """Make a PUT request."""
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs) -> Response:
        """Make a DELETE request."""
        return self.request("DELETE", url, **kwargs)

    def patch(self, url: str, **kwargs) -> Response:
        """Make a PATCH request."""
        return self.request("PATCH", url, **kwargs)
