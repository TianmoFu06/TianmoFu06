#!/usr/bin/env python3
"""Generate a borderless editorial print-grid SVG profile for TianmoFu06."""

from __future__ import annotations

import datetime as dt
import html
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
HEIGHT = 536
COL_X = 168

FONT_SANS = (
    "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Inter', 'Segoe UI', "
    "'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', Helvetica, Arial, sans-serif"
)
FONT_MONO = (
    "'SF Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
)

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "ink_primary": "#e6edf3",
        "ink_secondary": "#9198a1",
        "ink_muted": "#656d76",
        "rule": "#21262d",
        "rule_subtle": "#1b2028",
        "tick_zero": "#262c36",
        "bar_low": "#484f58",
        "bar_mid": "#7d8590",
        "bar_high": "#c9d1d9",
        "accent": "#d96548",
    },
    "light": {
        "ink_primary": "#1f2328",
        "ink_secondary": "#59636e",
        "ink_muted": "#818b98",
        "rule": "#e5e8ec",
        "rule_subtle": "#eff2f5",
        "tick_zero": "#d8dee4",
        "bar_low": "#afb8c1",
        "bar_mid": "#6e7781",
        "bar_high": "#32383f",
        "accent": "#c94a30",
    },
}

MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

BUILDING_ITEMS = [
    (
        "Container tooling",
        "Go · Docker · OCI",
        "多节点 Docker / Compose 轻量部署与编排",
    ),
    (
        "Interactive web",
        "TypeScript · React · WebSocket",
        "偏重响应速度和交互手感的实时网页应用",
    ),
    (
        "Browser utilities",
        "TypeScript · Web Crypto",
        "不依赖后端、打开即用的纯前端小工具",
    ),
    (
        "Workflow & bots",
        "Go · Kotlin · MCP",
        "日常自动化脚本、机器人与 Agent 工具",
    ),
]

STACK_ITEMS = [
    "Go",
    "TypeScript",
    "React",
    "Vue",
    "Kotlin",
    "Docker",
    "Linux",
    "WebSocket",
]


def esc(text: str) -> str:
    return html.escape(text, quote=True)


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
            "User-Agent": "TianmoFu06-profile/1.0",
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
    all_days: list[int] = []
    for week in raw_weeks:
        for day in week.get("contributionDays") or []:
            all_days.append(int(day["contributionCount"]))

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

    peak_index = 0
    peak_week = 0
    for idx, w in enumerate(weeks):
        if w["count"] >= peak_week:
            peak_week = w["count"]
            peak_index = idx

    return {
        "username": username,
        "total_contributions": int(calendar["totalContributions"]),
        "recent_30d": sum(all_days[-30:]),
        "peak_week": peak_week,
        "peak_index": peak_index,
        "weeks": weeks,
    }


def bar_fill(count: int, ratio: float, is_peak: bool, c: dict[str, str]) -> str:
    if is_peak and count > 0:
        return c["accent"]
    if ratio >= 0.55:
        return c["bar_high"]
    if ratio >= 0.28:
        return c["bar_mid"]
    return c["bar_low"]


def render_profile(data: dict, c: dict[str, str]) -> str:
    username = esc(data["username"])
    total_str = f"{data['total_contributions']:,}"
    peak_week = data["peak_week"]
    peak_index = data["peak_index"]
    recent_30d = data["recent_30d"]
    weeks = data["weeks"]
    n_weeks = len(weeks)
    scale = max(peak_week, 1)

    # Building rows
    building_parts: list[str] = []
    row_y = 128
    for i, (title, tech, desc) in enumerate(BUILDING_ITEMS):
        if i > 0:
            rule_y = row_y - 22
            building_parts.append(
                f'  <line x1="{COL_X}" y1="{rule_y}" x2="{WIDTH}" y2="{rule_y}" '
                f'stroke="{c["rule_subtle"]}" stroke-width="1"/>'
            )
        building_parts.append(
            f'  <text x="{COL_X}" y="{row_y}" font-family="{FONT_SANS}" font-size="14" '
            f'font-weight="600" fill="{c["ink_primary"]}">{esc(title)}</text>\n'
            f'  <text x="{WIDTH}" y="{row_y}" text-anchor="end" font-family="{FONT_MONO}" '
            f'font-size="11" fill="{c["ink_muted"]}">{esc(tech)}</text>\n'
            f'  <text x="{COL_X}" y="{row_y + 20}" font-family="{FONT_SANS}" font-size="12.5" '
            f'fill="{c["ink_secondary"]}">{esc(desc)}</text>'
        )
        row_y += 54

    # Stack typographic line
    stack_spans: list[str] = []
    for i, item in enumerate(STACK_ITEMS):
        if i > 0:
            stack_spans.append(f'<tspan dx="7" fill="{c["ink_muted"]}">/</tspan><tspan dx="7">{esc(item)}</tspan>')
        else:
            stack_spans.append(esc(item))
    stack_markup = "".join(stack_spans)

    # 52-week editorial activity bar chart in right column (x=168..840)
    chart_x = float(COL_X)
    chart_w = float(WIDTH - COL_X)
    baseline_y = 496.0
    max_h = 68.0
    bar_w = 4.5
    slot_w = (chart_w - bar_w) / max(n_weeks - 1, 1)

    bars: list[str] = []
    months: list[str] = []
    last_month = None
    last_label_x = -999.0

    for i, w in enumerate(weeks):
        count = w["count"]
        x = chart_x + i * slot_w
        if count <= 0:
            bars.append(
                f'<rect x="{x:.1f}" y="{baseline_y - 2.5:.1f}" '
                f'width="{bar_w:.1f}" height="2.5" rx="1.2" fill="{c["tick_zero"]}"/>'
            )
        else:
            ratio = count / scale
            h = max(5.0, ratio * max_h)
            y = baseline_y - 1.0 - h
            fill = bar_fill(count, ratio, i == peak_index, c)
            bars.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" '
                f'width="{bar_w:.1f}" height="{h:.1f}" rx="1.5" fill="{fill}"/>'
            )

        try:
            d = dt.date.fromisoformat(w["start_date"])
            if d.month != last_month:
                last_month = d.month
                if x - last_label_x >= 38.0 and x <= WIDTH - 24.0:
                    months.append(
                        f'<text x="{x:.1f}" y="516" font-family="{FONT_SANS}" '
                        f'font-size="10" fill="{c["ink_muted"]}">{MONTH_NAMES[d.month - 1]}</text>'
                    )
                    last_label_x = x
        except ValueError:
            pass

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="Huang Yut1ng — GitHub Profile">
  <!-- Header -->
  <text x="0" y="26" font-family="{FONT_SANS}" font-size="25" font-weight="600" letter-spacing="-0.5" fill="{c['ink_primary']}">Huang Yut1ng</text>
  <text x="{WIDTH}" y="24" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" fill="{c['ink_muted']}">@{username}</text>
  <text x="0" y="54" font-family="{FONT_SANS}" font-size="13.5" fill="{c['ink_secondary']}">Writing Go and TypeScript — container tooling, web apps, and small everyday utilities.</text>
  <text x="0" y="75" font-family="{FONT_SANS}" font-size="12.8" fill="{c['ink_muted']}">写 Go 和 TypeScript，平时折腾轻量容器工具，也做些顺手的网页小东西。</text>
  <line x1="0" y1="98" x2="{WIDTH}" y2="98" stroke="{c['rule']}" stroke-width="1"/>

  <!-- Building -->
  <text x="0" y="128" font-family="{FONT_SANS}" font-size="12" font-weight="500" fill="{c['ink_muted']}">Building</text>
{chr(10).join(building_parts)}
  <line x1="0" y1="344" x2="{WIDTH}" y2="344" stroke="{c['rule']}" stroke-width="1"/>

  <!-- Stack -->
  <text x="0" y="375" font-family="{FONT_SANS}" font-size="12" font-weight="500" fill="{c['ink_muted']}">Stack</text>
  <text x="{COL_X}" y="375" font-family="{FONT_SANS}" font-size="13" font-weight="500" fill="{c['ink_primary']}">{stack_markup}</text>
  <line x1="0" y1="398" x2="{WIDTH}" y2="398" stroke="{c['rule']}" stroke-width="1"/>

  <!-- Activity -->
  <text x="0" y="428" font-family="{FONT_SANS}" font-size="12" font-weight="500" fill="{c['ink_muted']}">Activity</text>
  <text x="0" y="456" font-family="{FONT_SANS}" font-size="20" font-weight="600" letter-spacing="-0.4" fill="{c['ink_primary']}">{total_str}<tspan dx="4" font-family="{FONT_MONO}" font-size="11" font-weight="400" letter-spacing="0" fill="{c['ink_muted']}">/ yr</tspan></text>
  <text x="0" y="477" font-family="{FONT_MONO}" font-size="11" fill="{c['ink_muted']}">Peak {peak_week} / wk</text>
  <text x="0" y="495" font-family="{FONT_MONO}" font-size="11" fill="{c['ink_muted']}">Last 30d · {recent_30d}</text>

  <line x1="{COL_X}" y1="{baseline_y:.0f}" x2="{WIDTH}" y2="{baseline_y:.0f}" stroke="{c['rule']}" stroke-width="1"/>
  <g>
    {"".join(bars)}
  </g>
  <g>
    {"".join(months)}
  </g>
</svg>
"""


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", "TianmoFu06").strip() or "TianmoFu06"
    token = resolve_token()
    data = fetch_contributions(username, token)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme, palette in THEMES.items():
        (ASSETS_DIR / f"profile-{theme}.svg").write_text(
            render_profile(data, palette), encoding="utf-8"
        )

    print(
        f"Generated profile SVGs for {data['username']} — "
        f"total={data['total_contributions']}, peak_week={data['peak_week']}, "
        f"recent_30d={data['recent_30d']}, weeks={len(data['weeks'])}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
