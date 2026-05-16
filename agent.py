#!/usr/bin/env python3
"""NBA Data Q&A Agent — 2024-25 season."""

import json
import os
import pandas as pd
from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

# --------------------------------------------------------------------------- #
# Load data
# --------------------------------------------------------------------------- #

player_games = pd.read_csv(f"{DATA_DIR}/fact_player_games.csv")
team_games   = pd.read_csv(f"{DATA_DIR}/fact_team_games.csv")
schedule     = pd.read_csv(f"{DATA_DIR}/dim_schedule.csv")
players      = pd.read_csv(f"{DATA_DIR}/dim_players.csv")
teams        = pd.read_csv(f"{DATA_DIR}/dim_teams.csv")

# --------------------------------------------------------------------------- #
# Tool implementations
# --------------------------------------------------------------------------- #

def search_players(name_query: str) -> str:
    mask = players["full_name"].str.contains(name_query, case=False, na=False)
    results = players[mask][["full_name", "is_active"]].head(10)
    if results.empty:
        return f"No players found matching '{name_query}'"
    return results.to_string(index=False)


def get_player_season_stats(player_name: str, split: str = "overall") -> str:
    df = player_games[player_games["PLAYER_NAME"].str.contains(player_name, case=False, na=False)].copy()
    if df.empty:
        return f"No game data found for '{player_name}'"

    if split == "home":
        df = df[df["MATCHUP"].str.contains(r"vs\.", na=False)]
    elif split == "away":
        df = df[df["MATCHUP"].str.contains("@", na=False)]

    if df.empty:
        return f"No {split} game data found for '{player_name}'"

    stat_cols = ["MIN", "PTS", "REB", "AST", "STL", "BLK", "TOV",
                 "FGM", "FGA", "FG_PCT", "FG3M", "FG3A", "FG3_PCT",
                 "FTM", "FTA", "FT_PCT", "PLUS_MINUS"]
    available = [c for c in stat_cols if c in df.columns]
    avgs = df[available].mean().round(2)

    name  = df["PLAYER_NAME"].iloc[0]
    games = len(df)
    lines = [f"{name} — {split.title()} Averages ({games} games)"]
    lines += [f"  {col}: {val}" for col, val in avgs.items()]
    return "\n".join(lines)


def get_player_game_log(player_name: str, limit: int = 10) -> str:
    df = (
        player_games[player_games["PLAYER_NAME"].str.contains(player_name, case=False, na=False)]
        .sort_values("GAME_DATE", ascending=False)
        .head(limit)
    )
    if df.empty:
        return f"No game data found for '{player_name}'"

    cols = ["GAME_DATE", "MATCHUP", "WL", "MIN", "PTS", "REB", "AST",
            "STL", "BLK", "FG_PCT", "FG3_PCT", "PLUS_MINUS"]
    available = [c for c in cols if c in df.columns]
    return df[available].to_string(index=False)


def get_team_stats(team_name: str, split: str = "overall") -> str:
    mask = (
        team_games["TEAM_NAME"].str.contains(team_name, case=False, na=False) |
        team_games["TEAM_ABBREVIATION"].str.contains(team_name, case=False, na=False)
    )
    df = team_games[mask].copy()
    if df.empty:
        return f"No team data found for '{team_name}'"

    if split == "home":
        df = df[df["MATCHUP"].str.contains(r"vs\.", na=False)]
    elif split == "away":
        df = df[df["MATCHUP"].str.contains("@", na=False)]

    stat_cols = ["PTS", "FG_PCT", "FG3_PCT", "FT_PCT", "REB", "AST",
                 "STL", "BLK", "TOV", "PLUS_MINUS"]
    available = [c for c in stat_cols if c in df.columns]
    avgs = df[available].mean().round(2)

    name  = df["TEAM_NAME"].iloc[0]
    games = len(df)
    wins  = (df["WL"] == "W").sum()
    lines = [f"{name} — {split.title()} ({wins}W-{games - wins}L, {games} games)"]
    lines += [f"  {col}: {val}" for col, val in avgs.items()]
    return "\n".join(lines)


def get_rest_day_analysis(stat: str, player_name: str = None) -> str:
    df = player_games.merge(
        schedule[["GAME_ID", "TEAM_ID", "DAYS_REST"]],
        on=["GAME_ID", "TEAM_ID"],
        how="inner"
    )

    if player_name:
        df = df[df["PLAYER_NAME"].str.contains(player_name, case=False, na=False)]
        if df.empty:
            return f"No data found for '{player_name}'"

    if stat not in df.columns:
        num_cols = [c for c in df.select_dtypes("number").columns if c not in ("GAME_ID", "TEAM_ID", "PLAYER_ID")]
        return f"Stat '{stat}' not found. Available: {', '.join(num_cols)}"

    result = (
        df.groupby("DAYS_REST")[stat]
        .agg(avg="mean", games="count")
        .round(3)
    )
    prefix = f"{player_name} — " if player_name else "League-wide — "
    return f"{prefix}{stat} by Days of Rest:\n{result.to_string()}"


def get_top_performers(stat: str, n: int = 10, min_games: int = 10) -> str:
    if stat not in player_games.columns:
        num_cols = [c for c in player_games.select_dtypes("number").columns
                    if c not in ("GAME_ID", "TEAM_ID", "PLAYER_ID", "SEASON_ID")]
        return f"Stat '{stat}' not found. Available: {', '.join(num_cols)}"

    agg = (
        player_games.groupby("PLAYER_NAME")[stat]
        .agg(avg="mean", games="count")
        .query("games >= @min_games")
        .sort_values("avg", ascending=False)
        .head(n)
        .round(3)
    )
    if agg.empty:
        return f"No players with {min_games}+ games found"
    return f"Top {n} in {stat} (min {min_games} games):\n{agg.to_string()}"


TOOL_HANDLERS = {
    "search_players":        search_players,
    "get_player_season_stats": get_player_season_stats,
    "get_player_game_log":   get_player_game_log,
    "get_team_stats":        get_team_stats,
    "get_rest_day_analysis": get_rest_day_analysis,
    "get_top_performers":    get_top_performers,
}


def execute_tool(name: str, inputs: dict) -> str:
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return f"Unknown tool: {name}"
    try:
        return handler(**inputs)
    except Exception as e:
        return f"Error in {name}: {e}"


# --------------------------------------------------------------------------- #
# Tool definitions for Claude
# --------------------------------------------------------------------------- #

TOOLS = [
    {
        "name": "search_players",
        "description": "Search for NBA players by name. Use this to resolve a player's exact name before querying stats.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name_query": {
                    "type": "string",
                    "description": "Partial or full player name (e.g. 'Shai', 'Gilgeous', 'LeBron')"
                }
            },
            "required": ["name_query"]
        }
    },
    {
        "name": "get_player_season_stats",
        "description": "Get a player's season averages. Optionally split by home or away games.",
        "input_schema": {
            "type": "object",
            "properties": {
                "player_name": {"type": "string", "description": "Player name (partial match ok)"},
                "split": {
                    "type": "string",
                    "enum": ["overall", "home", "away"],
                    "description": "Filter to home games, away games, or all games"
                }
            },
            "required": ["player_name"]
        }
    },
    {
        "name": "get_player_game_log",
        "description": "Get game-by-game stats for a player, most recent first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "player_name": {"type": "string"},
                "limit": {"type": "integer", "description": "Number of games to return (default 10)"}
            },
            "required": ["player_name"]
        }
    },
    {
        "name": "get_team_stats",
        "description": "Get a team's season averages and win-loss record. Optionally split by home or away.",
        "input_schema": {
            "type": "object",
            "properties": {
                "team_name": {
                    "type": "string",
                    "description": "Team name, city, or abbreviation (e.g. 'OKC', 'Thunder', 'Oklahoma City')"
                },
                "split": {"type": "string", "enum": ["overall", "home", "away"]}
            },
            "required": ["team_name"]
        }
    },
    {
        "name": "get_rest_day_analysis",
        "description": "Show how a stat varies by days of rest (0 = back-to-back, 1 = 1 day, 2+ = more rest). Optionally filter to one player.",
        "input_schema": {
            "type": "object",
            "properties": {
                "stat": {
                    "type": "string",
                    "description": "Stat to analyze (e.g. PTS, FG_PCT, FG3_PCT, REB, AST)"
                },
                "player_name": {
                    "type": "string",
                    "description": "Optional: limit analysis to a single player"
                }
            },
            "required": ["stat"]
        }
    },
    {
        "name": "get_top_performers",
        "description": "Get the league leaders in any stat, filtered by a minimum games threshold.",
        "input_schema": {
            "type": "object",
            "properties": {
                "stat": {
                    "type": "string",
                    "description": "Stat column (e.g. PTS, REB, AST, STL, BLK, FG_PCT, FG3_PCT, PLUS_MINUS)"
                },
                "n": {"type": "integer", "description": "Number of top players (default 10)"},
                "min_games": {"type": "integer", "description": "Minimum games played to qualify (default 10)"}
            },
            "required": ["stat"]
        }
    }
]

SYSTEM_PROMPT = """You are an NBA data analyst with access to 2024-25 season data (including playoffs).

Available data:
- Player game logs: per-game stats for every player (~30,000 rows)
- Team game logs: per-game team stats (~2,800 rows)
- Schedule: game dates, home/away, and days of rest
- Player and team metadata

You can answer questions like:
- Player season averages, home/away splits, recent game logs
- Team records and performance stats
- League leaders in any statistical category
- How rest days affect shooting or scoring

Use your tools to look up data before answering. If a player name is ambiguous, search for it first. Be concise and specific — lead with the numbers."""

# --------------------------------------------------------------------------- #
# Agent loop
# --------------------------------------------------------------------------- #

def run_agent():
    client   = Anthropic()
    messages = []

    print("NBA Data Agent — 2024-25 Season")
    print("Ask me anything about NBA stats. Type 'quit' to exit.\n")

    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in ("quit", "exit", "q"):
            break
        if not user_input:
            continue

        messages.append({"role": "user", "content": user_input})

        # Inner loop: keep calling until Claude stops requesting tools
        while True:
            response = client.messages.create(
                model="claude-opus-4-7",
                max_tokens=4096,
                system=[{
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"}
                }],
                tools=TOOLS,
                messages=messages
            )

            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason != "tool_use":
                break

            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    print(f"  [{block.name}({json.dumps(block.input)})]")
                    result = execute_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result
                    })

            messages.append({"role": "user", "content": tool_results})

        text = next((b.text for b in response.content if b.type == "text"), "")
        print(f"\nAgent: {text}\n")


if __name__ == "__main__":
    run_agent()
