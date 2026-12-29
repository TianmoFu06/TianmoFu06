#!/usr/bin/env python3
"""Generate minimalist Swiss-editorial SVG plates for TianmoFu06's GitHub profile.

Uses only the Python 3 standard library and fetches live contribution data
from the GitHub GraphQL API. Outputs light and dark variants into assets/.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

WIDTH = 880

FONT_SANS = (
    "-apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Inter', "
    "'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', "
    "Helvetica, Arial, sans-serif"
)
FONT_MONO = (
    "'SF Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, "
    "Menlo, Monaco, Consolas, monospace"
)

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "card_bg_top": "#151922",
        "card_bg_bottom": "#101319",
        "border": "#242a36",
        "inner_highlight": "rgba(255,255,255,0.04)",
        "divider": "#1e2430",
        "grid_line": "#1d2330",
        "dot_grid": "#2a3346",
        "ink_primary": "#f3f5f8",
        "ink_secondary": "#949eb0",
        "ink_muted": "#5c6578",
        "accent": "#7aa2ff",
        "accent_soft": "#3b5bdb",
        "accent_fill_top": "#7aa2ff",
        "accent_fill_bottom": "#3b5bdb",
        "accent_tint": "rgba(122,162,255,0.14)",
        "accent_line": "rgba(122,162,255,0.38)",
        "accent_glow": "#7aa2ff",
        "bar_zero": "#252c3a",
        "badge_bg": "#191f2b",
        "badge_border": "#283142",
        "live": "#34d399",
        "node_bg": "#161b26",
        "node_stroke": "#2c3548",
    },
    "light": {
        "card_bg_top": "#ffffff",
        "card_bg_bottom": "#f8f9fb",
        "border": "#e3e7ef",
        "inner_highlight": "rgba(255,255,255,0.85)",
        "divider": "#eaedf3",
        "grid_line": "#e8ecf2",
        "dot_grid": "#cfd6e3",
        "ink_primary": "#111318",
        "ink_secondary": "#545d6e",
        "ink_muted": "#8a94a6",
        "accent": "#3b66f5",
        "accent_soft": "#6085ff",
        "accent_fill_top": "#3b66f5",
        "accent_fill_bottom": "#6b8eff",
        "accent_tint": "rgba(59,102,245,0.10)",
        "accent_line": "rgba(59,102,245,0.32)",
        "accent_glow": "#3b66f5",
        "bar_zero": "#dfe4ed",
        "badge_bg": "#f2f4f8",
        "badge_border": "#e2e7f0",
        "live": "#10b981",
        "node_bg": "#ffffff",
        "node_stroke": "#d3dae6",
    },
}

MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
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
        "Missing GitHub token. Set GITHUB_TOKEN env var or authenticate with `gh auth login`."
    )


def fetch_contributions(username: str, token: str) -> dict:
    query = """
    query($login: String!) {
      user(login: $login) {
        createdAt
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
            "User-Agent": "TianmoFu06-profile-generator/1.0",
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
        raise RuntimeError(f"GitHub user '{username}' not found in GraphQL response.")

    calendar = (user.get("contributionsCollection") or {}).get("contributionCalendar")
    if not calendar or "totalContributions" not in calendar:
        raise RuntimeError("Missing contributionCalendar.totalContributions in response.")

    raw_weeks = calendar.get("weeks") or []
    all_days: list[dict] = []
    for week in raw_weeks:
        for day in week.get("contributionDays") or []:
            all_days.append(
                {
                    "date": str(day["date"]),
                    "count": int(day["contributionCount"]),
                }
            )

    if not all_days:
        raise RuntimeError("contributionCalendar returned zero days.")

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

    active_days = sum(1 for d in all_days if d["count"] > 0)
    recent_30d = sum(d["count"] for d in all_days[-30:])

    peak_index = 0
    peak_count = 0
    peak_date = weeks[0]["start_date"] if weeks else ""
    for idx, w in enumerate(weeks):
        if w["count"] >= peak_count:
            peak_count = w["count"]
            peak_index = idx
            peak_date = w["start_date"]

    created_at = str(user.get("createdAt") or "2022-01-01")
    since_year = created_at[:4] if len(created_at) >= 4 else "2022"
    updated_date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    return {
        "username": username,
        "since_year": since_year,
        "total_contributions": int(calendar["totalContributions"]),
        "active_days": active_days,
        "recent_30d": recent_30d,
        "weeks": weeks,
        "peak_week": peak_count,
        "peak_index": peak_index,
        "peak_date": peak_date,
        "updated_date": updated_date,
    }


def format_short_date(iso_date: str) -> str:
    try:
        d = dt.date.fromisoformat(iso_date)
        return f"{MONTH_NAMES[d.month - 1]} {d.day:02d}"
    except ValueError:
        return iso_date


def card_frame_defs(prefix: str, height: int, c: dict[str, str]) -> str:
    return f"""
    <linearGradient id="{prefix}-bg" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{c['card_bg_top']}"/>
      <stop offset="100%" stop-color="{c['card_bg_bottom']}"/>
    </linearGradient>
    <clipPath id="{prefix}-clip">
      <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14"/>
    </clipPath>"""


def card_frame_shell(prefix: str, height: int, c: dict[str, str]) -> str:
    return f"""
  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14" fill="url(#{prefix}-bg)" stroke="{c['border']}" stroke-width="1"/>
  <rect x="1.5" y="1.5" width="{WIDTH - 3}" height="{height - 3}" rx="13" fill="none" stroke="{c['inner_highlight']}" stroke-width="1"/>"""


def render_hero(metrics: dict, theme: str, c: dict[str, str]) -> str:
    height = 268
    p = f"hero-{theme}"
    username = esc(metrics["username"])
    since_year = esc(metrics["since_year"])

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-label="Huang Yut1ng — Systems &amp; Full-Stack Builder">
  <defs>{card_frame_defs(p, height, c)}
    <pattern id="{p}-dots" x="0" y="0" width="18" height="18" patternUnits="userSpaceOnUse">
      <circle cx="1.5" cy="1.5" r="1.05" fill="{c['dot_grid']}"/>
    </pattern>
    <linearGradient id="{p}-dot-fade" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#000000" stop-opacity="0"/>
      <stop offset="45%" stop-color="#ffffff" stop-opacity="0.7"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="1"/>
    </linearGradient>
    <mask id="{p}-dot-mask">
      <rect x="500" y="42" width="380" height="170" fill="url(#{p}-dot-fade)"/>
    </mask>
    <radialGradient id="{p}-halo" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{c['accent_glow']}" stop-opacity="0.28"/>
      <stop offset="55%" stop-color="{c['accent_glow']}" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="{c['accent_glow']}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="{p}-body-clip">
      <rect x="0.5" y="42" width="{WIDTH - 1}" height="170"/>
    </clipPath>
  </defs>
  {card_frame_shell(p, height, c)}

  <g clip-path="url(#{p}-body-clip)">
    <rect x="500" y="42" width="380" height="170" fill="url(#{p}-dots)" mask="url(#{p}-dot-mask)" opacity="0.75"/>
    <circle cx="738" cy="118" r="88" fill="url(#{p}-halo)"/>
  </g>

  <!-- Top folio bar -->
  <line x1="0.5" y1="42" x2="{WIDTH - 0.5}" y2="42" stroke="{c['divider']}" stroke-width="1"/>
  <text x="36" y="25.5" font-family="{FONT_MONO}" font-size="10.5" font-weight="500" letter-spacing="1.2" fill="{c['ink_muted']}">00 / PROFILE</text>
  <line x1="138" y1="16" x2="138" y2="27" stroke="{c['divider']}" stroke-width="1"/>
  <circle cx="155" cy="21.5" r="5.5" fill="{c['live']}" opacity="0.18">
    <animate attributeName="opacity" values="0.10;0.28;0.10" dur="3.2s" repeatCount="indefinite"/>
  </circle>
  <circle cx="155" cy="21.5" r="2.8" fill="{c['live']}">
    <animate attributeName="opacity" values="0.78;1;0.78" dur="3.2s" repeatCount="indefinite"/>
  </circle>
  <text x="167" y="25.5" font-family="{FONT_MONO}" font-size="10" font-weight="500" letter-spacing="1.2" fill="{c['ink_secondary']}">BUILDING</text>
  <text x="844" y="25.5" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" font-weight="500" letter-spacing="0.9" fill="{c['ink_muted']}">@{username} · SINCE {since_year}</text>

  <!-- Main identity block -->
  <text x="36" y="102" font-family="{FONT_SANS}" font-size="40" font-weight="700" letter-spacing="-1.2" fill="{c['ink_primary']}">Huang Yut1ng</text>
  <text x="36" y="132" font-family="{FONT_SANS}" font-size="14.5" font-weight="500" letter-spacing="-0.1" fill="{c['accent']}">Systems &amp; Full-Stack Builder<tspan dx="8" font-size="13.5" font-weight="400" fill="{c['ink_muted']}">·</tspan><tspan dx="8" font-size="13.5" font-weight="400" fill="{c['ink_secondary']}">系统工程与交互质感</tspan></text>

  <text x="36" y="164" font-family="{FONT_SANS}" font-size="13.2" fill="{c['ink_secondary']}">Designing lightweight infrastructure, developer tools, and calm web interfaces.</text>
  <text x="36" y="186" font-family="{FONT_SANS}" font-size="12.5" fill="{c['ink_muted']}">在底层基础设施与精致交互之间，把复杂做简单。</text>

  <!-- Minimalist Swiss architectural emblem -->
  <g transform="translate(738, 120)">
    <circle cx="0" cy="-2" r="56" fill="none" stroke="{c['divider']}" stroke-width="1" stroke-dasharray="2,4"/>
    <circle cx="0" cy="-2" r="38" fill="none" stroke="{c['node_stroke']}" stroke-width="0.9" opacity="0.75"/>
    <line x1="-68" y1="-2" x2="68" y2="-2" stroke="{c['divider']}" stroke-width="0.8"/>
    <line x1="0" y1="-64" x2="0" y2="60" stroke="{c['divider']}" stroke-width="0.8"/>

    <!-- Orthogonal topology links -->
    <path d="M -26 -16 L -8 -16 L 0 -8 L 0 18 L 24 18" fill="none" stroke="{c['accent_line']}" stroke-width="1.2"/>
    <path d="M 24 -22 L 10 -22 L 0 -12" fill="none" stroke="{c['node_stroke']}" stroke-width="1.1"/>
    <path d="M -24 22 L -10 22 L 0 12" fill="none" stroke="{c['node_stroke']}" stroke-width="1.1"/>

    <!-- Top-left module node -->
    <rect x="-42" y="-30" width="26" height="26" rx="6" fill="{c['node_bg']}" stroke="{c['node_stroke']}" stroke-width="1"/>
    <line x1="-35" y1="-20" x2="-23" y2="-20" stroke="{c['ink_muted']}" stroke-width="1.2" stroke-linecap="round"/>
    <line x1="-35" y1="-14" x2="-27" y2="-14" stroke="{c['divider']}" stroke-width="1.2" stroke-linecap="round"/>

    <!-- Top-right module node -->
    <rect x="16" y="-34" width="24" height="24" rx="6" fill="{c['node_bg']}" stroke="{c['node_stroke']}" stroke-width="1"/>
    <rect x="23" y="-27" width="10" height="10" rx="2" fill="none" stroke="{c['ink_muted']}" stroke-width="1"/>

    <!-- Bottom-left module node -->
    <rect x="-38" y="10" width="24" height="24" rx="6" fill="{c['node_bg']}" stroke="{c['node_stroke']}" stroke-width="1"/>
    <circle cx="-26" cy="22" r="4" fill="none" stroke="{c['ink_muted']}" stroke-width="1"/>

    <!-- Bottom-right accent module node -->
    <rect x="16" y="6" width="26" height="26" rx="6" fill="{c['accent_tint']}" stroke="{c['accent']}" stroke-width="1.1"/>
    <circle cx="29" cy="19" r="3.8" fill="{c['accent']}"/>

    <!-- Central intersection hub -->
    <rect x="-6" y="-8" width="12" height="12" rx="3" fill="{c['node_bg']}" stroke="{c['accent']}" stroke-width="1.1"/>
    <circle cx="0" cy="-2" r="2" fill="{c['accent']}"/>

    <text x="0" y="72" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" font-weight="500" letter-spacing="1.6" fill="{c['ink_muted']}">SYS // CRAFT</text>
  </g>

  <!-- Bottom metadata strip -->
  <line x1="0.5" y1="212" x2="{WIDTH - 0.5}" y2="212" stroke="{c['divider']}" stroke-width="1"/>
  <line x1="322" y1="212" x2="322" y2="{height - 0.5}" stroke="{c['divider']}" stroke-width="1"/>
  <line x1="598" y1="212" x2="598" y2="{height - 0.5}" stroke="{c['divider']}" stroke-width="1"/>

  <text x="36" y="233" font-family="{FONT_MONO}" font-size="9.2" font-weight="500" letter-spacing="1.2" fill="{c['ink_muted']}">FOCUS</text>
  <text x="36" y="253" font-family="{FONT_SANS}" font-size="13" font-weight="500" fill="{c['ink_primary']}">Distributed Systems &amp; DevTools</text>

  <text x="348" y="233" font-family="{FONT_MONO}" font-size="9.2" font-weight="500" letter-spacing="1.2" fill="{c['ink_muted']}">CORE STACK</text>
  <text x="348" y="253" font-family="{FONT_SANS}" font-size="13" font-weight="500" fill="{c['ink_primary']}">Go · TypeScript · Docker</text>

  <text x="624" y="233" font-family="{FONT_MONO}" font-size="9.2" font-weight="500" letter-spacing="1.2" fill="{c['ink_muted']}">ETHOS</text>
  <text x="624" y="253" font-family="{FONT_SANS}" font-size="13" font-weight="500" fill="{c['ink_primary']}">Clarity, Speed &amp; Craft</text>
</svg>
"""


def render_tags(tags: list[str], start_x: float, y: float, c: dict[str, str]) -> str:
    parts: list[str] = []
    cursor_x = start_x
    for tag in tags:
        # Conservative monospace character width (~6.0px at 9.5px font + padding)
        w = max(36.0, round(len(tag) * 6.0 + 16.0, 1))
        parts.append(
            f'<rect x="{cursor_x:.1f}" y="{y:.1f}" width="{w:.1f}" height="19" rx="4" '
            f'fill="{c["badge_bg"]}" stroke="{c["badge_border"]}" stroke-width="0.9"/>'
            f'<text x="{cursor_x + w / 2:.1f}" y="{y + 12.8:.1f}" text-anchor="middle" '
            f'font-family="{FONT_MONO}" font-size="9.5" font-weight="500" '
            f'fill="{c["ink_secondary"]}">{esc(tag)}</text>'
        )
        cursor_x += w + 6.0
    return "\n    ".join(parts)


def render_focus(theme: str, c: dict[str, str]) -> str:
    height = 328
    p = f"focus-{theme}"

    tracks = [
        {
            "num": "01",
            "category": "INFRASTRUCTURE",
            "title_en": "Container Control Plane",
            "title_cn": "轻量容器编排",
            "title_cn_x": 184,
            "desc": "Multi-node Docker & OCI deploys via declarative Compose.",
            "tags": ["Go", "Docker", "OCI", "CLI"],
            "x": 36,
            "y": 42,
        },
        {
            "num": "02",
            "category": "INTERACTION",
            "title_en": "Realtime Interactive Web",
            "title_cn": "实时协作与动效交互",
            "title_cn_x": 192,
            "desc": "Low-latency web apps tuned for speed and keyboard flow.",
            "tags": ["TypeScript", "React", "WebSocket"],
            "x": 472,
            "y": 42,
        },
        {
            "num": "03",
            "category": "PRIVACY",
            "title_en": "Client-Side Web Utilities",
            "title_cn": "纯前端隐私工具",
            "title_cn_x": 190,
            "desc": "Zero-backend, browser-native crypto and daily micro-tools.",
            "tags": ["TypeScript", "Web Crypto", "UI Craft"],
            "x": 36,
            "y": 156,
        },
        {
            "num": "04",
            "category": "AUTOMATION",
            "title_en": "Workflow & Agent Tooling",
            "title_cn": "自动化与 Agent 工具链",
            "title_cn_x": 198,
            "desc": "Practical bots and MCP integrations that cut daily friction.",
            "tags": ["Go", "Kotlin", "MCP", "Agents"],
            "x": 472,
            "y": 156,
        },
    ]

    cells_svg: list[str] = []
    for t in tracks:
        x = t["x"]
        y = t["y"]
        tags_markup = render_tags(t["tags"], x, y + 79, c)
        cells_svg.append(f"""
  <!-- Track {t['num']} -->
  <g>
    <text x="{x}" y="{y + 24}" font-family="{FONT_MONO}" font-size="10" font-weight="600" letter-spacing="0.8" fill="{c['accent']}">{t['num']}</text>
    <text x="{x + 22}" y="{y + 24}" font-family="{FONT_MONO}" font-size="9.5" font-weight="500" letter-spacing="1.2" fill="{c['ink_muted']}">{esc(t['category'])}</text>
    <text x="{x}" y="{y + 49}" font-family="{FONT_SANS}" font-size="15.2" font-weight="600" letter-spacing="-0.25" fill="{c['ink_primary']}">{esc(t['title_en'])}<tspan dx="10" font-size="11.6" font-weight="400" letter-spacing="0" fill="{c['ink_muted']}">{esc(t['title_cn'])}</tspan></text>
    <text x="{x}" y="{y + 69}" font-family="{FONT_SANS}" font-size="11.8" fill="{c['ink_secondary']}">{esc(t['desc'])}</text>
    {tags_markup}
  </g>""")

    stack_items = [
        ("Go", "#00ADD8"),
        ("TypeScript", "#3178C6"),
        ("React", "#38BDF8"),
        ("Vue", "#41B883"),
        ("Kotlin", "#A97BFF"),
        ("Docker", "#2496ED"),
        ("Linux", "#F59E0B"),
        ("WebSocket", "#10B981"),
    ]
    stack_svg: list[str] = []
    # Distribute cleanly across x=116..844
    slot_x = 116.0
    widths = [len(name) * 7.2 + 24.0 for name, _ in stack_items]
    total_w = sum(widths)
    gap = (844.0 - slot_x - total_w) / (len(stack_items) - 1)
    for (name, color), w in zip(stack_items, widths):
        stack_svg.append(
            f'<circle cx="{slot_x + 4:.1f}" cy="298" r="3.4" fill="{color}"/>'
            f'<text x="{slot_x + 13:.1f}" y="302" font-family="{FONT_SANS}" font-size="12.2" '
            f'font-weight="500" fill="{c["ink_primary"]}">{esc(name)}</text>'
        )
        slot_x += w + gap

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-label="Currently Building &amp; Tech Stack">
  <defs>{card_frame_defs(p, height, c)}
  </defs>
  {card_frame_shell(p, height, c)}

  <!-- Top folio bar -->
  <line x1="0.5" y1="42" x2="{WIDTH - 0.5}" y2="42" stroke="{c['divider']}" stroke-width="1"/>
  <text x="36" y="25.5" font-family="{FONT_MONO}" font-size="10.5" font-weight="500" letter-spacing="1.2" fill="{c['ink_muted']}">01 / CURRENTLY BUILDING</text>
  <text x="844" y="25.5" text-anchor="end" font-family="{FONT_MONO}" font-size="10.2" font-weight="500" letter-spacing="0.9" fill="{c['ink_muted']}">SELECTED TRACKS · 正在构建</text>

  <!-- Bento grid hairlines -->
  <line x1="440" y1="42" x2="440" y2="270" stroke="{c['divider']}" stroke-width="1"/>
  <line x1="0.5" y1="156" x2="{WIDTH - 0.5}" y2="156" stroke="{c['divider']}" stroke-width="1"/>
  {"".join(cells_svg)}

  <!-- Stack footer -->
  <line x1="0.5" y1="270" x2="{WIDTH - 0.5}" y2="270" stroke="{c['divider']}" stroke-width="1"/>
  <text x="36" y="302" font-family="{FONT_MONO}" font-size="9.5" font-weight="500" letter-spacing="1.4" fill="{c['ink_muted']}">STACK</text>
  <line x1="94" y1="290" x2="94" y2="306" stroke="{c['divider']}" stroke-width="1"/>
  {"".join(stack_svg)}
</svg>
"""


def compute_chart_max(peak: int) -> int:
    if peak <= 10:
        return 10
    step = 10 if peak <= 60 else (20 if peak <= 120 else 50)
    return int(math.ceil(peak / step) * step)


def render_activity(metrics: dict, theme: str, c: dict[str, str]) -> str:
    height = 258
    p = f"activity-{theme}"

    weeks = metrics["weeks"]
    n_weeks = len(weeks)
    peak_week = metrics["peak_week"]
    peak_index = metrics["peak_index"]
    peak_date_label = format_short_date(metrics["peak_date"])
    total_str = f"{metrics['total_contributions']:,}"
    recent_30d = f"{metrics['recent_30d']:,}"
    active_days = f"{metrics['active_days']:,}"
    updated_date = esc(metrics["updated_date"])

    chart_max = compute_chart_max(peak_week)
    mid_val = chart_max // 2

    chart_x = 268.0
    chart_w = 540.0
    y_top = 82.0
    y_bottom = 200.0
    chart_h = y_bottom - y_top

    slot_w = chart_w / max(n_weeks, 1)
    bar_w = min(6.6, max(4.0, slot_w - 3.8))

    bars_svg: list[str] = []
    month_svg: list[str] = []
    last_month = None
    last_label_x = -999.0
    peak_bar_cx = chart_x
    peak_bar_top = y_bottom

    for i, w in enumerate(weeks):
        count = w["count"]
        bar_x = chart_x + i * slot_w + (slot_w - bar_w) / 2.0
        bar_cx = bar_x + bar_w / 2.0

        if count <= 0:
            bars_svg.append(
                f'<rect x="{bar_x:.1f}" y="{y_bottom - 3.2:.1f}" width="{bar_w:.1f}" '
                f'height="3.2" rx="1.6" fill="{c["bar_zero"]}"/>'
            )
        else:
            bh = max(6.0, (count / chart_max) * chart_h)
            by = y_bottom - bh
            is_peak = i == peak_index and count == peak_week
            fill = f"url(#{p}-bar-peak)" if is_peak else f"url(#{p}-bar)"
            opacity = "1" if is_peak else ("0.88" if count >= chart_max * 0.4 else "0.72")
            bars_svg.append(
                f'<rect x="{bar_x:.1f}" y="{by:.1f}" width="{bar_w:.1f}" '
                f'height="{bh:.1f}" rx="2.2" fill="{fill}" opacity="{opacity}"/>'
            )
            if is_peak:
                peak_bar_cx = bar_cx
                peak_bar_top = by

        # Dynamic month axis labels with collision guard
        try:
            d = dt.date.fromisoformat(w["start_date"])
            if d.month != last_month:
                last_month = d.month
                if bar_cx - last_label_x >= 34.0 and bar_cx <= chart_x + chart_w - 14.0:
                    month_svg.append(
                        f'<text x="{bar_x:.1f}" y="220" font-family="{FONT_MONO}" font-size="9.2" '
                        f'fill="{c["ink_muted"]}">{MONTH_NAMES[d.month - 1]}</text>'
                    )
                    last_label_x = bar_cx
        except ValueError:
            pass

    peak_marker = ""
    if peak_week > 0:
        label_y = max(y_top - 10.0, peak_bar_top - 14.0)
        peak_marker = (
            f'<circle cx="{peak_bar_cx:.1f}" cy="{peak_bar_top - 6.0:.1f}" r="2.6" fill="{c["accent"]}"/>'
            f'<text x="{peak_bar_cx:.1f}" y="{label_y:.1f}" text-anchor="middle" '
            f'font-family="{FONT_MONO}" font-size="9.2" font-weight="600" fill="{c["accent"]}">{peak_week}</text>'
        )

    y_mid = y_top + chart_h / 2.0

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-label="52-Week Engineering Cadence">
  <defs>{card_frame_defs(p, height, c)}
    <linearGradient id="{p}-bar" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{c['accent_fill_top']}"/>
      <stop offset="100%" stop-color="{c['accent_fill_bottom']}" stop-opacity="0.78"/>
    </linearGradient>
    <linearGradient id="{p}-bar-peak" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{c['accent']}"/>
      <stop offset="100%" stop-color="{c['accent_soft']}"/>
    </linearGradient>
  </defs>
  {card_frame_shell(p, height, c)}

  <!-- Top folio bar -->
  <line x1="0.5" y1="42" x2="{WIDTH - 0.5}" y2="42" stroke="{c['divider']}" stroke-width="1"/>
  <text x="36" y="25.5" font-family="{FONT_MONO}" font-size="10.5" font-weight="500" letter-spacing="1.2" fill="{c['ink_muted']}">02 / CADENCE · 52-WEEK PULSE</text>
  <text x="844" y="25.5" text-anchor="end" font-family="{FONT_MONO}" font-size="10" font-weight="500" letter-spacing="0.9" fill="{c['ink_muted']}">SYNCED {updated_date} UTC</text>

  <!-- Left KPI rail -->
  <line x1="236" y1="42" x2="236" y2="{height - 0.5}" stroke="{c['divider']}" stroke-width="1"/>

  <text x="36" y="70" font-family="{FONT_MONO}" font-size="9.5" font-weight="500" letter-spacing="1.2" fill="{c['ink_muted']}">TOTAL · 12M</text>
  <text x="36" y="106" font-family="{FONT_SANS}" font-size="34" font-weight="700" letter-spacing="-1.1" fill="{c['ink_primary']}">{total_str}</text>

  <line x1="36" y1="124" x2="206" y2="124" stroke="{c['divider']}" stroke-width="1"/>

  <text x="36" y="146" font-family="{FONT_MONO}" font-size="9.5" font-weight="500" letter-spacing="1.2" fill="{c['ink_muted']}">PEAK WEEK</text>
  <text x="36" y="177" font-family="{FONT_SANS}" font-size="25" font-weight="600" letter-spacing="-0.6" fill="{c['ink_primary']}">{peak_week}<tspan dx="6" font-family="{FONT_MONO}" font-size="10.5" font-weight="400" letter-spacing="0" fill="{c['ink_muted']}">/ wk</tspan></text>

  <line x1="36" y1="194" x2="206" y2="194" stroke="{c['divider']}" stroke-width="1"/>

  <text x="36" y="214" font-family="{FONT_MONO}" font-size="9" font-weight="500" letter-spacing="1.1" fill="{c['ink_muted']}">LAST 30D</text>
  <text x="36" y="236" font-family="{FONT_SANS}" font-size="17" font-weight="600" letter-spacing="-0.3" fill="{c['ink_primary']}">{recent_30d}</text>

  <text x="128" y="214" font-family="{FONT_MONO}" font-size="9" font-weight="500" letter-spacing="1.1" fill="{c['ink_muted']}">ACTIVE DAYS</text>
  <text x="128" y="236" font-family="{FONT_SANS}" font-size="17" font-weight="600" letter-spacing="-0.3" fill="{c['ink_primary']}">{active_days}d</text>

  <!-- Right 52-week bar chart -->
  <line x1="{chart_x:.0f}" y1="{y_top:.1f}" x2="816" y2="{y_top:.1f}" stroke="{c['grid_line']}" stroke-width="1" stroke-dasharray="2,3"/>
  <line x1="{chart_x:.0f}" y1="{y_mid:.1f}" x2="816" y2="{y_mid:.1f}" stroke="{c['grid_line']}" stroke-width="1" stroke-dasharray="2,3"/>
  <line x1="{chart_x:.0f}" y1="{y_bottom:.1f}" x2="816" y2="{y_bottom:.1f}" stroke="{c['divider']}" stroke-width="1"/>

  <text x="844" y="{y_top + 3.2:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.2" fill="{c['ink_muted']}">{chart_max}</text>
  <text x="844" y="{y_mid + 3.2:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.2" fill="{c['ink_muted']}">{mid_val}</text>
  <text x="844" y="{y_bottom + 3.2:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.2" fill="{c['ink_muted']}">0</text>

  <g>
    {"".join(bars_svg)}
    {peak_marker}
  </g>

  <g>
    {"".join(month_svg)}
  </g>

  <circle cx="272" cy="237.5" r="2.6" fill="{c['accent']}"/>
  <text x="281" y="240.5" font-family="{FONT_MONO}" font-size="9.2" fill="{c['ink_muted']}">Peak week: {esc(peak_date_label)} ({peak_week})</text>
  <text x="844" y="240.5" text-anchor="end" font-family="{FONT_MONO}" font-size="9.2" fill="{c['ink_muted']}">GitHub GraphQL · Daily Auto-Sync</text>
</svg>
"""


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", "TianmoFu06").strip() or "TianmoFu06"
    token = resolve_token()
    metrics = fetch_contributions(username, token)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme, palette in THEMES.items():
        (ASSETS_DIR / f"hero-{theme}.svg").write_text(
            render_hero(metrics, theme, palette), encoding="utf-8"
        )
        (ASSETS_DIR / f"focus-{theme}.svg").write_text(
            render_focus(theme, palette), encoding="utf-8"
        )
        (ASSETS_DIR / f"activity-{theme}.svg").write_text(
            render_activity(metrics, theme, palette), encoding="utf-8"
        )

    print(
        f"Generated 6 SVGs for {metrics['username']} — "
        f"total={metrics['total_contributions']}, "
        f"peak_week={metrics['peak_week']} ({metrics['peak_date']}), "
        f"recent_30d={metrics['recent_30d']}, "
        f"active_days={metrics['active_days']}, "
        f"updated={metrics['updated_date']}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
