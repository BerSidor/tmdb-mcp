"""tmdb-mcp — wrap the TMDB movie API as MCP tools.

Three thin tools over the TMDB REST API: search for a movie, fetch one movie's details,
and list what's trending. The tools here do two things only — declare an input schema,
and translate a ``TmdbError`` from the client into a ``ToolError`` — while every concern
that makes this a real integration (auth, rate-limit retries, HTTP errors) lives in the
deep module ``tmdb_client``.

Each tool also *trims* TMDB's response: the raw payloads carry dozens of fields the model
doesn't need, so we hand back a small, named shape instead of forwarding everything.

Run with the Inspector:  mcp dev server.py
Requires:                TMDB_API_TOKEN (your TMDB v4 Read Access Token) in the environment
"""

from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from pydantic import Field

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from tmdb_client import TmdbClient, TmdbError

# Load TMDB_API_TOKEN from the .env beside this file, before the client reads it.
load_dotenv(Path(__file__).with_name(".env"))

client = TmdbClient()

mcp = FastMCP(
    "tmdb-mcp",
    instructions=(
        "Search movies, fetch movie details, and list trending movies via the TMDB API. "
        "Movie ids come from search_movie or get_trending; pass them to get_movie."
    ),
)


# ── response trimming ────────────────────────────────────────────────────────────
def _trim_movie_summary(m: dict) -> dict:
    """The handful of fields worth showing for a movie in a list."""
    return {
        "id": m.get("id"),
        "title": m.get("title"),
        "release_date": m.get("release_date"),
        "overview": m.get("overview"),
        "vote_average": m.get("vote_average"),
    }


# ── tools ────────────────────────────────────────────────────────────────────────
@mcp.tool()
def search_movie(
    query: Annotated[
        str, Field(description="Movie title or keywords to search for.", min_length=1)
    ],
    limit: Annotated[
        int, Field(description="Maximum number of results to return.", ge=1, le=20)
    ] = 5,
) -> "list[dict]":
    """Search TMDB for movies by title; returns id, title, release date, overview, rating."""
    try:
        data = client.search_movie(query)
    except TmdbError as e:
        raise ToolError(str(e)) from e
    return [_trim_movie_summary(m) for m in data.get("results", [])[:limit]]


@mcp.tool()
def get_movie(
    movie_id: Annotated[
        int, Field(description="TMDB movie id, as returned by search_movie or get_trending.", ge=1)
    ],
) -> dict:
    """Fetch one movie's details: title, year, runtime, genres, rating, and overview."""
    try:
        m = client.get_movie(movie_id)
    except TmdbError as e:
        raise ToolError(str(e)) from e
    return {
        "id": m.get("id"),
        "title": m.get("title"),
        "release_date": m.get("release_date"),
        "runtime": m.get("runtime"),
        "genres": [g.get("name") for g in m.get("genres", [])],
        "vote_average": m.get("vote_average"),
        "overview": m.get("overview"),
        "homepage": m.get("homepage"),
    }


@mcp.tool()
def get_trending(
    time_window: Annotated[
        str, Field(description="Trending window: 'day' or 'week'.", pattern="^(day|week)$")
    ] = "day",
    limit: Annotated[
        int, Field(description="Maximum number of results to return.", ge=1, le=20)
    ] = 10,
) -> "list[dict]":
    """List trending movies for 'day' or 'week'; returns trimmed movie summaries."""
    try:
        data = client.get_trending(time_window)
    except TmdbError as e:
        raise ToolError(str(e)) from e
    return [_trim_movie_summary(m) for m in data.get("results", [])[:limit]]


if __name__ == "__main__":
    mcp.run()
