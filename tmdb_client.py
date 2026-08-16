"""HTTP access to the TMDB API — the one place that talks to themoviedb.org.

Everything a tool can ask of TMDB goes through this small client: search movies,
fetch one movie, list what's trending. Three concerns live here so the tools upstream
can stay thin:

1. **Auth.** The TMDB v4 Read Access Token is read from the ``TMDB_API_TOKEN`` env var
   and sent as a Bearer header. It is never a tool argument (a tool argument would pass
   through the model's context); it never appears in source.
2. **Rate limits.** On a 429 the client backs off and retries: it honours the server's
   ``Retry-After`` header when present, and falls back to exponential backoff otherwise.
   When retries are exhausted it raises a typed error rather than looping forever.
3. **Error translation.** Every non-200 becomes a specific ``TmdbError`` subclass carrying
   a message that tells the caller *what* went wrong and *what to do* — so an LLM on the
   other end can recover instead of seeing a raw stack trace.
"""

import os
import time

import httpx


class TmdbError(Exception):
    """Base for every recoverable TMDB failure (maps to a tool error upstream)."""


class TmdbAuthError(TmdbError):
    """The token is missing or TMDB rejected it (401/403)."""


class TmdbNotFound(TmdbError):
    """TMDB has no resource at the requested path (404)."""


class TmdbRateLimited(TmdbError):
    """A 429 persisted after all retries were exhausted."""


class TmdbClient:
    """Talk to the TMDB v3 REST API with a v4 Bearer token, with retry + typed errors."""

    BASE_URL = "https://api.themoviedb.org/3"

    def __init__(self, token=None, *, max_retries=3, timeout=10.0):
        token = token or os.environ.get("TMDB_API_TOKEN")
        if not token:
            raise TmdbAuthError(
                "TMDB_API_TOKEN is not set. Put your TMDB v4 Read Access Token in the "
                "environment before starting the server."
            )
        self.max_retries = max_retries
        self._client = httpx.Client(
            base_url=self.BASE_URL,
            timeout=timeout,
            headers={"Authorization": f"Bearer {token}", "accept": "application/json"},
        )

    # ── transport ────────────────────────────────────────────────────────────────
    def _get(self, path: str, params: "dict | None" = None) -> dict:
        """GET a path, retrying on 429, and translate the final response or raise."""
        attempt = 0
        while True:
            resp = self._client.get(path, params=params)
            if resp.status_code == 429 and attempt < self.max_retries:
                time.sleep(self._retry_wait(resp, attempt))
                attempt += 1
                continue
            return self._handle(resp)

    @staticmethod
    def _retry_wait(resp: httpx.Response, attempt: int) -> float:
        """Seconds to wait before retrying: honour Retry-After, else exponential backoff."""
        header = resp.headers.get("Retry-After")
        if header:
            try:
                return float(header)
            except ValueError:
                pass
        return float(2 ** attempt)  # 1s, 2s, 4s, ...

    @staticmethod
    def _handle(resp: httpx.Response) -> dict:
        """Return parsed JSON on success; otherwise raise a typed, actionable error."""
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (401, 403):
            raise TmdbAuthError(
                "TMDB rejected the token (HTTP {}). Check that TMDB_API_TOKEN is a valid "
                "v4 Read Access Token.".format(resp.status_code)
            )
        if resp.status_code == 404:
            raise TmdbNotFound("TMDB has no resource at that path (404). Check the id.")
        if resp.status_code == 429:
            raise TmdbRateLimited(
                "TMDB rate limit hit (429) and retries were exhausted. Wait a few seconds "
                "and try again."
            )
        raise TmdbError(
            "TMDB request failed with HTTP {}: {}".format(resp.status_code, resp.text[:200])
        )

    # ── endpoints ────────────────────────────────────────────────────────────────
    def search_movie(self, query: str, page: int = 1) -> dict:
        """Search movies by title."""
        return self._get("/search/movie", {"query": query, "page": page})

    def get_movie(self, movie_id: int) -> dict:
        """Fetch full details for one movie by its TMDB id."""
        return self._get(f"/movie/{movie_id}")

    def get_trending(self, time_window: str = "day") -> dict:
        """List trending movies for 'day' or 'week'."""
        if time_window not in ("day", "week"):
            raise TmdbError("time_window must be 'day' or 'week'.")
        return self._get(f"/trending/movie/{time_window}")
