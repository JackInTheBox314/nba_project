# NBA Data Agent — Documentation

## Overview

This is an interactive CLI chatbot for querying 2024-25 NBA season statistics (regular season and playoffs) using natural language. The agent is powered by Claude Opus 4.7 via the Anthropic API and uses Claude's tool-use capability to translate natural language questions into structured data queries against local CSV files.

Run the agent:
```bash
python3 agent.py
```

---

## Setup

**Dependencies** (`Pipfile`):
- `anthropic` — Anthropic Python SDK
- `pandas` — data loading and aggregation
- `python-dotenv` — loads environment variables from `.env`

**Environment variable** — create a `.env` file in the project root:
```
ANTHROPIC_API_KEY=your_key_here
```

---

## Data Sources

All data is loaded at startup from the `data/` directory. The dataset covers the **2024-25 NBA season including playoffs**.

| File | Description | Approx. Rows |
|---|---|---|
| `fact_player_games.csv` | Per-game stats for every player (PTS, REB, AST, FG_PCT, etc.) | ~30,000 |
| `fact_team_games.csv` | Per-game team stats and win/loss results | ~2,800 |
| `dim_schedule.csv` | Game dates, home/away flag, days of rest, back-to-back flag | — |
| `dim_players.csv` | Player metadata including active status | — |
| `dim_teams.csv` | Team metadata | — |

---

## Agent Architecture

The agent uses a **multi-turn conversation loop** with an inner **tool-use loop**:

1. The user types a question.
2. The question is appended to the message history and sent to Claude.
3. If Claude responds with a tool call, the agent executes the tool, appends the result, and calls Claude again.
4. Steps 2–3 repeat until Claude stops requesting tools and produces a final text response.
5. The full conversation history is maintained across turns so Claude can reference earlier context.

**Prompt caching** is applied to the system prompt via `cache_control: ephemeral`, reducing latency and cost on repeated calls within a session.

```
User input
    │
    ▼
Claude (claude-opus-4-7)
    │
    ├── stop_reason: tool_use  →  execute tool(s)  →  append results  →  Claude (repeat)
    │
    └── stop_reason: end_turn  →  print response to user
```

---

## Tools

All tools support **case-insensitive partial name matching** for players and teams. The agent will call `search_players` first when a name is ambiguous.

### `search_players`
Fuzzy-search the player roster by name. Use this to resolve an exact name before querying stats.

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `name_query` | string | yes | Partial or full name (e.g. `"Shai"`, `"LeBron"`) |

---

### `get_player_season_stats`
Returns a player's season averages across all available stat columns, with an optional home/away split.

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `player_name` | string | yes | Partial match ok |
| `split` | string | no | `"overall"` (default), `"home"`, or `"away"` |

---

### `get_player_game_log`
Returns a player's most recent games in reverse chronological order.

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `player_name` | string | yes | — |
| `limit` | integer | no | Number of games to return (default: 10) |

---

### `get_team_stats`
Returns a team's season averages, win-loss record, and game count. Supports home/away splits.

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `team_name` | string | yes | Name, city, or abbreviation (e.g. `"OKC"`, `"Thunder"`) |
| `split` | string | no | `"overall"` (default), `"home"`, or `"away"` |

---

### `get_rest_day_analysis`
Aggregates any stat by days of rest (0 = back-to-back, 1 = one day off, 2+ = more rest). Can be scoped to a single player or run league-wide.

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `stat` | string | yes | Column name (e.g. `PTS`, `FG_PCT`, `REB`, `AST`) |
| `player_name` | string | no | If omitted, returns league-wide averages |

---

### `get_top_performers`
Returns the league leaders in any stat, filtered by a minimum games threshold to exclude small samples.

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `stat` | string | yes | Column name (e.g. `PTS`, `REB`, `AST`, `STL`, `BLK`, `PLUS_MINUS`) |
| `n` | integer | no | Number of players to return (default: 10) |
| `min_games` | integer | no | Minimum games played to qualify (default: 10) |

---

## Example Questions

```
Who are the top 5 scorers this season?
What are LeBron's home vs away splits?
Show me Jayson Tatum's last 10 games.
How does Steph Curry's 3-point percentage change on back-to-backs?
What is the OKC Thunder's record and scoring average?
Who leads the league in assists with at least 20 games played?
```

---

## Limitations

- **Static data** — all CSVs are loaded once at startup. There is no live or real-time data feed.
- **2024-25 season only** — no historical seasons are available.
- **Name matching is substring-based** — very common names or misspellings may return unexpected results; use `search_players` to verify.
- **No session persistence** — conversation history is in-memory only and lost when the process exits.
- **No injury or lineup context** — the agent cannot explain *why* a player's stats changed without external context.

---

## Future Considerations

### New Tools Worth Adding

**Head-to-head player comparison** — comparing two players currently requires two separate tool calls and the user has to synthesize the numbers mentally. A dedicated `compare_players` tool that returns both players' stats side-by-side would make this a natural single-step query.

**Streak and form analysis** — a `get_player_streak` tool that computes rolling averages over the last N games (e.g., last 5, last 10) would let users ask "is he in good form right now?" without relying on the raw game log.

**Playoff vs. regular season splits** — the data already includes both. Surfacing this as a first-class split (alongside home/away) in `get_player_season_stats` and `get_team_stats` would unlock a common and meaningful comparison with no new data required.

**Team head-to-head matchup stats** — filtering both teams' records to games they played *against each other* is not currently possible. A `get_matchup_stats` tool would support questions like "how do the Celtics perform against the Heat?"

### Infrastructure Improvements

**Live data integration** — replacing the static CSVs with an API-backed source (e.g., the `nba_api` Python package) would keep the agent current through the season without manual data refreshes.

**Session persistence** — saving conversation history to disk would allow users to resume a session and let the agent reference earlier queries across runs.

**Streaming responses** — the Anthropic API supports streaming; adding it would make long analytical responses feel more responsive in the CLI.

**Structured output for downstream use** — right now all tool outputs are human-readable strings. Returning structured data (dicts/JSON) internally and only formatting at the final response step would make the agent easier to extend into a web API or notebook interface.
