#!/usr/bin/env python3
"""Generate minimal monochrome contribution pulse SVGs for TianmoFu06."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

WIDTH = 840
HEIGHT = 110
BASELINE_Y = 84.0
MAX_BAR_HEIGHT = 54.0

FONT_SANS = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', "
    "Helvetica, Arial, sans-serif"
)

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "baseline": "#21262d",
        "tick_zero": "#262c36",
        "muted": "#6e7681",
        "bar_low": "#484f58",
        "bar_mid": "#8b949e",
        "bar_high": "#c9d1d9",
        "bar_peak": "#e6edf3",
    },
    "light": {
        "baseline": "#eaeef2",
        "tick_zero": "#d8dee4",
        "muted": "#8c959f",
        "bar_low": "#afb8c1",
        "bar_mid": "#6e7781",
        "bar_high": "#424a53",
        "bar_peak": "#1f2328",
    },
}

MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def resolve_token() -> str:
    for var in ("GITHUB_TOKEN", "GH_TOKEN"):
        val = os.environ.get(var, "").strip()
        if val:
            return val
    try:
        res = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except OSError:
        pass
    raise RuntimeError(
        "Missing GitHub token. Set GITHUB_TOKEN or authenticate with `gh auth login`."
    )


def fetch_contributions(username: str, token: str) -> dict:
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                contributionCount
                date
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "TianmoFu06-pulse/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GitHub GraphQL request failed: {exc}") from exc

    data = json.loads(raw)
    if data.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {json.dumps(data['errors'])}")

    user = (data.get("data") or {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user '{username}' not found.")

    calendar = (user.get("contributionsCollection") or {}).get("contributionCalendar")
    if not calendar or "totalContributions" not in calendar:
        raise RuntimeError("Missing contributionCalendar.totalContributions in response.")

    raw_weeks = calendar.get("weeks") or []
    weeks: list[dict] = []
    for week in raw_weeks[-52:]:
        days = week.get("contributionDays") or []
        if not days:
            continue
        weeks.append(
            {
                "start_date": str(days[0]["date"]),
                "count": sum(int(d["contributionCount"]) for d in days),
            }
        )

    if not weeks:
        raise RuntimeError("contributionCalendar returned zero weeks.")

    return {
        "username": username,
        "total_contributions": int(calendar["totalContributions"]),
        "weeks": weeks,
    }


def bar_color(ratio: float, c: dict[str, str]) -> str:
    if ratio >= 0.85:
        return c["bar_peak"]
    if ratio >= 0.55:
        return c["bar_high"]
    if ratio >= 0.28:
        return c["bar_mid"]
    return c["bar_low"]


def render_pulse(data: dict, c: dict[str, str]) -> str:
    weeks = data["weeks"]
    n_weeks = len(weeks)
    peak = max((w["count"] for w in weeks), default=0)
    scale = max(peak, 1)
    total_str = f"{data['total_contributions']:,}"

    bar_w = 4.5
    slot_w = (WIDTH - bar_w) / max(n_weeks - 1, 1)

    bars: list[str] = []
    labels: list[str] = []
    last_month = None
    last_label_x = -999.0

    for i, w in enumerate(weeks):
        count = w["count"]
        x = i * slot_w

        if count <= 0:
            bars.append(
                f'<rect x="{x:.1f}" y="{BASELINE_Y - 2.5:.1f}" '
                f'width="{bar_w:.1f}" height="2.5" rx="1.2" fill="{c["tick_zero"]}"/>'
            )
        else:
            ratio = count / scale
            h = max(5.0, ratio * MAX_BAR_HEIGHT)
            y = BASELINE_Y - 1.0 - h
            color = bar_color(ratio, c)
            bars.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" '
                f'width="{bar_w:.1f}" height="{h:.1f}" rx="1.5" fill="{color}"/>'
            )

        try:
            d = dt.date.fromisoformat(w["start_date"])
            if d.month != last_month:
                last_month = d.month
                if x - last_label_x >= 40.0 and x <= WIDTH - 26.0:
                    labels.append(
                        f'<text x="{x:.1f}" y="102" font-family="{FONT_SANS}" '
                        f'font-size="10" fill="{c["muted"]}">{MONTH_NAMES[d.month - 1]}</text>'
                    )
                    last_label_x = x
        except ValueError:
            pass

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{total_str} contributions in the last year">
  <text x="0" y="13" font-family="{FONT_SANS}" font-size="11" fill="{c['muted']}">{total_str} contributions in the last year</text>
  <line x1="0" y1="{BASELINE_Y:.0f}" x2="{WIDTH}" y2="{BASELINE_Y:.0f}" stroke="{c['baseline']}" stroke-width="1"/>
  <g>
    {"".join(bars)}
  </g>
  <g>
    {"".join(labels)}
  </g>
</svg>
"""


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", "TianmoFu06").strip() or "TianmoFu06"
    token = resolve_token()
    data = fetch_contributions(username, token)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme, palette in THEMES.items():
        (ASSETS_DIR / f"pulse-{theme}.svg").write_text(
            render_pulse(data, palette), encoding="utf-8"
        )

    peak = max((w["count"] for w in data["weeks"]), default=0)
    print(
        f"Generated pulse SVGs for {data['username']} — "
        f"total={data['total_contributions']}, weeks={len(data['weeks'])}, peak_week={peak}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
