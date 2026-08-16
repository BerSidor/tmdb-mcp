# tmdb-mcp

An MCP server that wraps the [TMDB](https://www.themoviedb.org/) movie API as three tools.
Built as the "wrap a real third-party API" exercise — the shape of a paid client
integration: env-var auth, rate-limit handling, and typed errors.

## Tools

| Tool | Inputs | Returns |
|---|---|---|
| `search_movie` | `query`, `limit` (1–20, default 5) | List of `{id, title, release_date, overview, vote_average}` |
| `get_movie` | `movie_id` | One movie: title, year, runtime, genres, rating, overview, homepage |
| `get_trending` | `time_window` (`day`/`week`), `limit` (1–20, default 10) | List of trimmed movie summaries |

## Design

- **`tmdb_client.py`** — the deep module that owns the TMDB connection: Bearer-token auth
  from `TMDB_API_TOKEN`, 429 retries (honours `Retry-After`, else exponential backoff),
  and HTTP-status → typed-error translation (`TmdbAuthError`, `TmdbNotFound`,
  `TmdbRateLimited`).
- **`server.py`** — thin tools that declare schemas, trim TMDB's fat JSON to the useful
  fields, and turn any `TmdbError` into a `ToolError` the model can act on.

## Setup

1. Get a token: https://www.themoviedb.org/settings/api → **API Read Access Token** (v4).
2. Install deps:
   ```
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   pip install -r requirements.txt
   ```
3. Set the token:
   ```
   set TMDB_API_TOKEN=your_token   # Windows cmd
   $env:TMDB_API_TOKEN="your_token" # PowerShell
   ```

## Run

Develop with the MCP Inspector:
```
mcp dev server.py
```

Register with Claude Code (`.mcp.json` or `claude mcp add`):
```json
{
  "mcpServers": {
    "tmdb": {
      "command": "python",
      "args": ["server.py"],
      "cwd": "C:/Users/berna/Claude_Code_Learning/tmdb-mcp",
      "env": { "TMDB_API_TOKEN": "your_token" }
    }
  }
}
```
