#!/usr/bin/env python3
"""
Zero-dependency SVG generator for Kunal Badgujar's GitHub profile README.

Produces dual-theme (Obsidian Studio dark + Drafting Paper light) bespoke
animated SVGs with zero external fonts, scripts, or third-party widgets.

Usage:
    python scripts/generate_profile.py           # Build from cached data/*.json
    python scripts/generate_profile.py --fetch   # Refresh live GitHub data first
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ASSETS_DIR = ROOT / "assets"
PROFILE_PATH = DATA_DIR / "profile_data.json"
CONTRIB_PATH = DATA_DIR / "contributions_cache.json"

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Inter', 'Helvetica Neue', Arial, sans-serif"
FONT_MONO = "'Cascadia Code', 'JetBrains Mono', 'SFMono-Regular', ui-monospace, Consolas, Menlo, monospace"

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0C1113",
        "surface": "#11181B",
        "surface_2": "#162024",
        "surface_3": "#1B282D",
        "border": "#223036",
        "border_hi": "#344A52",
        "ink": "#EEF3F2",
        "ink_soft": "#BAC8C9",
        "ink_muted": "#8AA0A3",
        "ink_dim": "#586D71",
        "grid": "#172226",
        "mint": "#5EEAD4",
        "mint_soft": "#173736",
        "rust": "#EE8A62",
        "rust_soft": "#341F17",
        "indigo": "#A5B4FC",
        "indigo_soft": "#1E223A",
        "amber": "#F5C469",
        "amber_soft": "#332814",
        "shadow": "#050809",
        # Skyline level colors (0..4) — top / left / right shading
        "sky_0_top": "#182327", "sky_0_left": "#11191C", "sky_0_right": "#141D21",
        "sky_1_top": "#1F5D5A", "sky_1_left": "#123837", "sky_1_right": "#174846",
        "sky_2_top": "#359E92", "sky_2_left": "#1D5E58", "sky_2_right": "#267A72",
        "sky_3_top": "#5EEAD4", "sky_3_left": "#298579", "sky_3_right": "#3BB5A5",
        "sky_4_top": "#F4A27E", "sky_4_left": "#9D4D32", "sky_4_right": "#C96A48",
    },
    "light": {
        "bg": "#F8F5EF",
        "surface": "#FFFFFF",
        "surface_2": "#F2EDE4",
        "surface_3": "#E9E2D6",
        "border": "#DDD4C6",
        "border_hi": "#C5B9A6",
        "ink": "#161B1D",
        "ink_soft": "#364143",
        "ink_muted": "#596567",
        "ink_dim": "#818B8C",
        "grid": "#EAE3D7",
        "mint": "#0F766E",
        "mint_soft": "#E2F2F0",
        "rust": "#C2410C",
        "rust_soft": "#FBEAE2",
        "indigo": "#4338CA",
        "indigo_soft": "#E7E8FB",
        "amber": "#B45309",
        "amber_soft": "#F9EFD9",
        "shadow": "#D8CFC0",
        # Skyline level colors (0..4)
        "sky_0_top": "#E9E2D6", "sky_0_left": "#D6CEC1", "sky_0_right": "#DFD7CA",
        "sky_1_top": "#82C2BA", "sky_1_left": "#5B9E96", "sky_1_right": "#6EB0A8",
        "sky_2_top": "#34948B", "sky_2_left": "#206D66", "sky_2_right": "#2A8078",
        "sky_3_top": "#0F766E", "sky_3_left": "#094E49", "sky_3_right": "#0C625B",
        "sky_4_top": "#DC6130", "sky_4_left": "#9A340C", "sky_4_right": "#BD491B",
    },
}

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def http_json(url: str, token: str | None = None) -> object:
    headers = {
        "User-Agent": "kunal-profile-svg-generator/1.0",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_contributions_html(username: str) -> dict | None:
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    html_text = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", errors="replace")

    cells: list[tuple[str, int]] = []
    for m in re.finditer(r'<td[^>]*data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="([0-4])"[^>]*>', html_text):
        cells.append((m.group(1), int(m.group(2))))
    if not cells:
        for m in re.finditer(r'<td[^>]*data-level="([0-4])"[^>]*data-date="(\d{4}-\d{2}-\d{2})"[^>]*>', html_text):
            cells.append((m.group(2), int(m.group(1))))
    if not cells:
        return None

    id_to_date: dict[str, str] = {}
    for m in re.finditer(r'<td[^>]*id="(contribution-day-component-[^"]+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"', html_text):
        id_to_date[m.group(1)] = m.group(2)
    for m in re.finditer(r'<td[^>]*data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[^"]+)"', html_text):
        id_to_date[m.group(2)] = m.group(1)

    date_to_count: dict[str, int] = {}
    for m in re.finditer(r'<tool-tip[^>]*for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)</tool-tip>', html_text):
        dt_str = id_to_date.get(m.group(1))
        if not dt_str:
            continue
        label = m.group(2).strip()
        if label.lower().startswith("no contribution"):
            date_to_count[dt_str] = 0
        else:
            cm = re.search(r"(\d+)\s+contribution", label)
            date_to_count[dt_str] = int(cm.group(1)) if cm else 0

    days = [
        {"date": d, "level": lvl, "count": date_to_count.get(d, lvl * 2)}
        for d, lvl in sorted(set(cells))
    ]
    total = sum(d["count"] for d in days)
    active_days = sum(1 for d in days if d["count"] > 0)
    peak = max(days, key=lambda d: d["count"])

    longest = cur = 0
    for d in days:
        if d["count"] > 0:
            cur += 1
            longest = max(longest, cur)
        else:
            cur = 0
    curr_streak = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx]["count"] == 0:
        idx -= 1
    while idx >= 0 and days[idx]["count"] > 0:
        curr_streak += 1
        idx -= 1

    return {
        "total_contributions": total,
        "active_days": active_days,
        "total_days": len(days),
        "longest_streak": longest,
        "current_streak": curr_streak,
        "peak_day": peak,
        "range_start": days[0]["date"],
        "range_end": days[-1]["date"],
        "days": days,
    }


def fetch_live_data(profile: dict, contrib: dict) -> tuple[dict, dict]:
    username = profile["username"]
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

    try:
        user = http_json(f"https://api.github.com/users/{username}", token)
        if isinstance(user, dict):
            profile["stats"]["public_repos"] = user.get("public_repos", profile["stats"]["public_repos"])
            profile["stats"]["followers"] = user.get("followers", profile["stats"]["followers"])
    except Exception as exc:
        print(f"[warn] user fetch skipped: {exc}", file=sys.stderr)

    try:
        repos = http_json(
            f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated",
            token,
        )
        if isinstance(repos, list):
            own = [r for r in repos if not r.get("fork")]
            profile["stats"]["own_repos"] = len(own)
            profile["stats"]["forks_owned"] = len(repos) - len(own)
            profile["stats"]["total_stars"] = sum(r.get("stargazers_count", 0) for r in own)
            profile["stats"]["total_forks"] = sum(r.get("forks_count", 0) for r in own)

            repo_map = {r["name"]: r for r in own}
            for key, card in profile["flagships"].items():
                if key in repo_map:
                    card["stars"] = repo_map[key].get("stargazers_count", card["stars"])
                    card["forks"] = repo_map[key].get("forks_count", card["forks"])

            # Only aggregate language bytes when authenticated (avoids unauth 60/hr limit)
            if token:
                lang_bytes: dict[str, int] = defaultdict(int)
                for r in own:
                    if r.get("name") == username:
                        continue
                    try:
                        lb = http_json(r["languages_url"], token)
                        if isinstance(lb, dict):
                            for k, v in lb.items():
                                lang_bytes[k] += int(v)
                    except Exception:
                        continue
                total_bytes = sum(lang_bytes.values())
                if total_bytes > 0:
                    ranked = sorted(lang_bytes.items(), key=lambda kv: -kv[1])
                    top4 = ranked[:4]
                    other = sum(v for _, v in ranked[4:])
                    langs = [
                        {"name": k, "bytes": v, "pct": round(v / total_bytes * 100, 1)}
                        for k, v in top4
                    ]
                    if other > 0:
                        langs.append({
                            "name": "CSS / Other",
                            "bytes": other,
                            "pct": round(other / total_bytes * 100, 1),
                        })
                    profile["languages"] = langs
    except Exception as exc:
        print(f"[warn] repos fetch skipped: {exc}", file=sys.stderr)

    try:
        fresh_contrib = fetch_contributions_html(username)
        if fresh_contrib:
            contrib = fresh_contrib
            profile["stats"]["contributions_year"] = fresh_contrib["total_contributions"]
            profile["stats"]["active_days"] = fresh_contrib["active_days"]
            profile["stats"]["longest_streak"] = fresh_contrib["longest_streak"]
            profile["stats"]["current_streak"] = fresh_contrib["current_streak"]
            profile["stats"]["peak_count"] = fresh_contrib["peak_day"]["count"]
            profile["stats"]["peak_date"] = fresh_contrib["peak_day"]["date"]
    except Exception as exc:
        print(f"[warn] contributions fetch skipped: {exc}", file=sys.stderr)

    profile["updated_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    return profile, contrib


def noise_filter(fid: str, opacity: float = 0.038) -> str:
    return (
        f'<filter id="{fid}" x="0" y="0" width="100%" height="100%">'
        f'<feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" stitchTiles="stitch" result="n"/>'
        f'<feColorMatrix type="saturate" values="0" in="n" result="g"/>'
        f'<feComponentTransfer in="g"><feFuncA type="linear" slope="{opacity:.3f}"/></feComponentTransfer>'
        f'</filter>'
    )


def format_month_span(start_iso: str, end_iso: str) -> str:
    try:
        s = dt.date.fromisoformat(start_iso)
        e = dt.date.fromisoformat(end_iso)
        return f"{MONTH_NAMES[s.month - 1]} {s.year} – {MONTH_NAMES[e.month - 1]} {e.year}"
    except Exception:
        return f"{start_iso} – {end_iso}"


# ---------------------------------------------------------------------------
# 1. HERO POSTER (1120 x 390)
# ---------------------------------------------------------------------------
def build_hero_svg(profile: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    stats = profile["stats"]
    grain_op = 0.042 if theme_name == "dark" else 0.025
    glow_op = 0.22 if theme_name == "dark" else 0.12
    glow2_op = 0.14 if theme_name == "dark" else 0.08

    roles = [
        ("01", "Native Desktop Tools in Rust", t["rust"]),
        ("02", "Active-Learning & Grounded AI", t["mint"]),
        ("03", "Interactive 3D & Simulation", t["indigo"]),
        ("04", "Full-Stack Product Engineering", t["amber"]),
    ]
    role_markup = []
    for i, (num, label, col) in enumerate(roles):
        role_markup.append(
            f'<g class="role-item r{i}">'
            f'<text x="74" y="256" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" fill="{col}">{num}</text>'
            f'<text x="100" y="256" font-family="{FONT_SANS}" font-size="13.5" font-weight="550" fill="{t["ink_soft"]}">{esc(label)}</text>'
            f'</g>'
        )

    # Architectural background grid lines (clipped cleanly inside panel)
    grid_lines = []
    for gx in range(56, 1120, 56):
        grid_lines.append(f'<line x1="{gx}" y1="44" x2="{gx}" y2="390" stroke="{t["grid"]}" stroke-width="1"/>')
    for gy in range(88, 390, 44):
        grid_lines.append(f'<line x1="0" y1="{gy}" x2="1120" y2="{gy}" stroke="{t["grid"]}" stroke-width="1"/>')

    # Right-side isometric stacked architecture sculpture (3 floating planes)
    def iso_plane(cx: float, cy: float, rx: float, ry: float, thick: float, top: str, left: str, right: str, edge: str) -> str:
        p_t = (cx, cy - ry)
        p_r = (cx + rx, cy)
        p_b = (cx, cy + ry)
        p_l = (cx - rx, cy)
        top_poly = f"{p_t[0]:.1f},{p_t[1]:.1f} {p_r[0]:.1f},{p_r[1]:.1f} {p_b[0]:.1f},{p_b[1]:.1f} {p_l[0]:.1f},{p_l[1]:.1f}"
        left_poly = f"{p_l[0]:.1f},{p_l[1]:.1f} {p_b[0]:.1f},{p_b[1]:.1f} {p_b[0]:.1f},{p_b[1]+thick:.1f} {p_l[0]:.1f},{p_l[1]+thick:.1f}"
        right_poly = f"{p_b[0]:.1f},{p_b[1]:.1f} {p_r[0]:.1f},{p_r[1]:.1f} {p_r[0]:.1f},{p_r[1]+thick:.1f} {p_b[0]:.1f},{p_b[1]+thick:.1f}"
        return (
            f'<polygon points="{left_poly}" fill="{left}" stroke="{edge}" stroke-width="0.9" stroke-linejoin="round"/>'
            f'<polygon points="{right_poly}" fill="{right}" stroke="{edge}" stroke-width="0.9" stroke-linejoin="round"/>'
            f'<polygon points="{top_poly}" fill="{top}" stroke="{edge}" stroke-width="1.2" stroke-linejoin="round"/>'
        )

    c_x = 876.0
    plane_rust_top = "#241916" if theme_name == "dark" else "#FBECE5"
    plane_rust_l = "#1A120F" if theme_name == "dark" else "#E9CFC2"
    plane_rust_r = "#140D0B" if theme_name == "dark" else "#F3DFD5"

    plane_mint_top = "#132929" if theme_name == "dark" else "#E4F4F2"
    plane_mint_l = "#0D1E1E" if theme_name == "dark" else "#C2E3DE"
    plane_mint_r = "#0A1718" if theme_name == "dark" else "#D5ECE9"

    plane_ind_top = "#1B1E30" if theme_name == "dark" else "#E9EAFB"
    plane_ind_l = "#131524" if theme_name == "dark" else "#CBCFF0"
    plane_ind_r = "#0F111E" if theme_name == "dark" else "#DBDFF6"

    metric_items = [
        (f"{stats['total_stars']}", "STARS EARNED", t["rust"]),
        (f"{stats['own_repos']}", "ORIGINAL REPOS", t["mint"]),
        (f"{stats['contributions_year']:,}", "CONTRIBUTIONS / YR", t["indigo"]),
        (f"{stats['total_forks']}", "FORKS RECEIVED", t["ink_muted"]),
    ]
    metrics_svg = []
    mx = 52
    for val, lbl, dot in metric_items:
        metrics_svg.append(
            f'<g transform="translate({mx}, 322)">'
            f'<text x="0" y="20" font-family="{FONT_SANS}" font-size="24" font-weight="700" letter-spacing="-0.6" fill="{t["ink"]}">{esc(val)}</text>'
            f'<circle cx="3" cy="36" r="2.6" fill="{dot}"/>'
            f'<text x="11" y="39.5" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="0.9" fill="{t["ink_muted"]}">{esc(lbl)}</text>'
            f'</g>'
        )
        mx += 146

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="390" viewBox="0 0 1120 390" role="img" aria-labelledby="hero-title hero-desc">
<title id="hero-title">Kunal Badgujar — Systems and Applied AI Builder</title>
<desc id="hero-desc">Architectural hero banner for Kunal Badgujar, B.Tech CSE AI and ML student at MIT AOE Pune and Open-Source and AI Development Intern at Vicharanashala, IIT Ropar.</desc>
<defs>
  <clipPath id="hero-clip"><rect x="1" y="1" width="1118" height="388" rx="18"/></clipPath>
  <radialGradient id="glow-mint" cx="78%" cy="46%" r="36%">
    <stop offset="0%" stop-color="{t['mint']}" stop-opacity="{glow_op}"/>
    <stop offset="100%" stop-color="{t['mint']}" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="glow-rust" cx="84%" cy="76%" r="28%">
    <stop offset="0%" stop-color="{t['rust']}" stop-opacity="{glow2_op}"/>
    <stop offset="100%" stop-color="{t['rust']}" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="accent-line" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{t['rust']}"/>
    <stop offset="50%" stop-color="{t['mint']}"/>
    <stop offset="100%" stop-color="{t['indigo']}" stop-opacity="0.25"/>
  </linearGradient>
  {noise_filter("hero-grain", grain_op)}
  <style>
    .pulse {{ animation: pulse 2.6s ease-in-out infinite; }}
    .float-a {{ animation: floatA 6.4s ease-in-out infinite; }}
    .float-b {{ animation: floatB 6.4s ease-in-out infinite; }}
    .float-c {{ animation: floatC 6.4s ease-in-out infinite; }}
    .trace {{ stroke-dasharray: 7 11; animation: dash 3.2s linear infinite; }}
    .trace-slow {{ stroke-dasharray: 4 10; animation: dash 5s linear infinite; }}
    .orbit {{ animation: spinPulse 14s ease-in-out infinite; transform-origin: 876px 214px; }}
    .role-item {{ opacity: 0; animation: roleCycle 12s ease-in-out infinite; }}
    .r0 {{ animation-delay: 0s; opacity: 1; }}
    .r1 {{ animation-delay: 3s; }}
    .r2 {{ animation-delay: 6s; }}
    .r3 {{ animation-delay: 9s; }}
    @keyframes pulse {{ 0%,100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    @keyframes floatA {{ 0%,100% {{ transform: translateY(0px); }} 50% {{ transform: translateY(-4px); }} }}
    @keyframes floatB {{ 0%,100% {{ transform: translateY(0px); }} 50% {{ transform: translateY(-8px); }} }}
    @keyframes floatC {{ 0%,100% {{ transform: translateY(0px); }} 50% {{ transform: translateY(-12px); }} }}
    @keyframes dash {{ to {{ stroke-dashoffset: -36; }} }}
    @keyframes spinPulse {{ 0%,100% {{ opacity: 0.45; }} 50% {{ opacity: 0.85; }} }}
    @keyframes roleCycle {{
      0%, 20% {{ opacity: 1; transform: translateY(0px); }}
      24%, 95% {{ opacity: 0; transform: translateY(-5px); }}
      100% {{ opacity: 1; transform: translateY(0px); }}
    }}
  </style>
</defs>

<g clip-path="url(#hero-clip)">
  <!-- Base canvas & atmospheric lighting -->
  <rect x="0" y="0" width="1120" height="390" fill="{t['bg']}"/>
  <g opacity="0.55">{''.join(grid_lines)}</g>
  <rect x="0" y="0" width="1120" height="390" fill="url(#glow-mint)"/>
  <rect x="0" y="0" width="1120" height="390" fill="url(#glow-rust)"/>

  <!-- Subtle top spectrum bar -->
  <rect x="0" y="0" width="1120" height="2.5" fill="url(#accent-line)"/>

  <!-- Header telemetry bar -->
  <rect x="0" y="2.5" width="1120" height="41.5" fill="{t['surface']}" fill-opacity="0.72"/>
  <line x1="0" y1="44" x2="1120" y2="44" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="52" cy="24" r="4" fill="{t['mint']}" class="pulse"/>
  <circle cx="52" cy="24" r="8" fill="{t['mint']}" opacity="0.16" class="pulse"/>
  <text x="68" y="28" font-family="{FONT_MONO}" font-size="11" font-weight="600" letter-spacing="1.1" fill="{t['ink_muted']}">PUNE, IN  ·  {esc(profile['coords'])}</text>
  <text x="1068" y="28" text-anchor="end" font-family="{FONT_MONO}" font-size="11" font-weight="500" letter-spacing="0.8" fill="{t['ink_muted']}">MIT AOE '29  ·  <tspan fill="{t['mint']}">IIT ROPAR INTERN</tspan></text>

  <!-- Vertical subtle split line -->
  <line x1="658" y1="44" x2="658" y2="390" stroke="{t['border']}" stroke-width="1" stroke-dasharray="3 5" opacity="0.8"/>

  <!-- Left column identity -->
  <rect x="52" y="88" width="16" height="2" rx="1" fill="{t['rust']}"/>
  <text x="76" y="93" font-family="{FONT_MONO}" font-size="11" font-weight="600" letter-spacing="1.8" fill="{t['rust']}">SYSTEMS &amp; APPLIED AI BUILDER</text>

  <text x="50" y="160" font-family="{FONT_SANS}" font-size="60" font-weight="750" letter-spacing="-2.1" fill="{t['ink']}">{esc(profile['name'])}</text>

  <text x="52" y="198" font-family="{FONT_SANS}" font-size="20" font-weight="400" letter-spacing="-0.2" fill="{t['ink_soft']}">{esc(profile['tagline'])}</text>

  <!-- Role cycling capsule -->
  <rect x="52" y="232" width="328" height="38" rx="19" fill="{t['surface_2']}" stroke="{t['border_hi']}" stroke-width="1"/>
  {''.join(role_markup)}

  <!-- Subtle divider above telemetry -->
  <line x1="52" y1="304" x2="616" y2="304" stroke="{t['border']}" stroke-width="1"/>
  {''.join(metrics_svg)}

  <!-- Right architectural isometric stack -->
  <!-- Subtle drafting crosshair & elliptical orbit -->
  <g class="orbit">
    <ellipse cx="876" cy="222" rx="184" ry="118" fill="none" stroke="{t['border_hi']}" stroke-width="1" stroke-dasharray="4 7"/>
    <ellipse cx="876" cy="222" rx="142" ry="86" fill="none" stroke="{t['border']}" stroke-width="1"/>
  </g>
  <!-- Corner registration ticks -->
  <path d="M686 74 h14 M686 74 v14 M1066 74 h-14 M1066 74 v14 M686 364 h14 M686 364 v-14 M1066 364 h-14 M1066 364 v-14" fill="none" stroke="{t['ink_dim']}" stroke-width="1.2" opacity="0.6"/>
  <text x="700" y="88" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1" fill="{t['ink_dim']}">ARCH_MAP // 2026</text>
  <text x="1052" y="360" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1" fill="{t['ink_dim']}">LOCAL_FIRST : TRUE</text>

  <!-- Floor shadow -->
  <polygon points="876,246 986,296 876,340 766,296" fill="{t['shadow']}" opacity="{0.36 if theme_name == 'dark' else 0.28}"/>

  <!-- Vertical data bus lines behind planes -->
  <line x1="876" y1="100" x2="876" y2="306" stroke="{t['mint']}" stroke-width="1.2" opacity="0.28"/>
  <line x1="816" y1="134" x2="816" y2="286" stroke="{t['indigo']}" stroke-width="1.1" class="trace-slow" opacity="0.5"/>
  <line x1="936" y1="134" x2="936" y2="286" stroke="{t['rust']}" stroke-width="1.1" class="trace" opacity="0.65"/>

  <!-- Bottom plane: 01 Systems / Rust -->
  <g class="float-a">
    {iso_plane(c_x, 266, 116, 50, 15, plane_rust_top, plane_rust_l, plane_rust_r, t['rust'])}
    <!-- Miniature horizontal bars etched on plane -->
    <path d="M826 258 L868 239 M846 269 L892 248 M868 279 L916 257" stroke="{t['rust']}" stroke-width="2" stroke-linecap="round" opacity="0.5"/>
    <circle cx="802" cy="266" r="3" fill="{t['rust']}"/>
    <!-- Callout right -->
    <line x1="992" y1="266" x2="1018" y2="266" stroke="{t['rust']}" stroke-width="1"/>
    <text x="1024" y="263" font-family="{FONT_MONO}" font-size="9" font-weight="700" letter-spacing="0.8" fill="{t['rust']}">01</text>
    <text x="1024" y="275" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{t['ink_soft']}">Rust</text>
  </g>

  <!-- Middle plane: 02 Applied AI -->
  <g class="float-b">
    {iso_plane(c_x, 202, 116, 50, 15, plane_mint_top, plane_mint_l, plane_mint_r, t['mint'])}
    <!-- Etched node graph on middle plane -->
    <path d="M830 202 L876 180 L924 200 L876 222 Z" fill="none" stroke="{t['mint']}" stroke-width="1.1" opacity="0.45"/>
    <path d="M830 202 L924 200 M876 180 L876 222" stroke="{t['mint']}" stroke-width="1" opacity="0.35"/>
    <circle cx="830" cy="202" r="3.5" fill="{t['mint']}"/>
    <circle cx="876" cy="180" r="3.5" fill="{t['mint']}"/>
    <circle cx="924" cy="200" r="3.5" fill="{t['mint']}"/>
    <circle cx="876" cy="222" r="3.5" fill="{t['mint']}"/>
    <circle cx="876" cy="201" r="5" fill="{t['mint']}" class="pulse"/>
    <!-- Callout left -->
    <line x1="760" y1="202" x2="736" y2="202" stroke="{t['mint']}" stroke-width="1"/>
    <text x="730" y="199" text-anchor="end" font-family="{FONT_MONO}" font-size="9" font-weight="700" letter-spacing="0.8" fill="{t['mint']}">02</text>
    <text x="730" y="211" text-anchor="end" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{t['ink_soft']}">AI</text>
  </g>

  <!-- Top plane: 03 3D & Sim -->
  <g class="float-c">
    {iso_plane(c_x, 138, 116, 50, 15, plane_ind_top, plane_ind_l, plane_ind_r, t['indigo'])}
    <!-- Isometric mini wireframe cube floating above top plane -->
    <polygon points="876,97 902,109 876,121 850,109" fill="{t['indigo']}" fill-opacity="0.22" stroke="{t['indigo']}" stroke-width="1.3"/>
    <polygon points="850,109 876,121 876,146 850,134" fill="{t['indigo']}" fill-opacity="0.14" stroke="{t['indigo']}" stroke-width="1.2"/>
    <polygon points="876,121 902,109 902,134 876,146" fill="{t['indigo']}" fill-opacity="0.32" stroke="{t['indigo']}" stroke-width="1.2"/>
    <circle cx="876" cy="121" r="2.6" fill="{t['ink']}"/>
    <!-- Callout right -->
    <line x1="992" y1="138" x2="1018" y2="138" stroke="{t['indigo']}" stroke-width="1"/>
    <text x="1024" y="135" font-family="{FONT_MONO}" font-size="9" font-weight="700" letter-spacing="0.8" fill="{t['indigo']}">03</text>
    <text x="1024" y="147" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{t['ink_soft']}">3D</text>
  </g>

  <!-- Subtle film grain texture -->
  <rect x="0" y="0" width="1120" height="390" filter="url(#hero-grain)" opacity="0.8"/>
</g>

<!-- Outer precision border -->
<rect x="1" y="1" width="1118" height="388" rx="18" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>'''


# ---------------------------------------------------------------------------
# 2. TERMINAL NEOFETCH + ENGINEERING TRACKS (1120 x 288)
# ---------------------------------------------------------------------------
def build_terminal_svg(profile: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    rows = [
        ("edu", "B.Tech CSE (AI & ML), MIT AOE Pune"),
        ("intern", "Vicharanashala Lab, IIT Ropar"),
        ("base", "Pune, Maharashtra, India"),
        ("stack", "Rust · TypeScript · Python · Godot 4"),
        ("ships", "RustPDF v0.2 · DropDock v0.5 · Saras"),
        ("ethos", "Local-first, fast, explainable"),
    ]
    kv_svg = []
    ry = 96
    for k, v in rows:
        kv_svg.append(
            f'<text x="196" y="{ry}" font-family="{FONT_MONO}" font-size="12">'
            f'<tspan fill="{t["mint"]}" font-weight="600">{esc(f"{k:<8}")}</tspan>'
            f'<tspan fill="{t["ink_dim"]}">: </tspan>'
            f'<tspan fill="{t["ink_soft"]}">{esc(v)}</tspan>'
            f'</text>'
        )
        ry += 23

    swatches = [t["rust"], t["amber"], t["mint"], t["indigo"], t["ink_soft"]]
    sw_svg = [
        f'<circle cx="{52 + i * 20}" cy="236" r="5.5" fill="{c}"/>'
        for i, c in enumerate(swatches)
    ]

    tracks = [
        ("01", "Native Desktop & Systems", "Rust · egui · Slint · Win32 · SQLite", t["rust"], t["rust_soft"],
         '<rect x="676" y="81" width="18" height="14" rx="2.5" fill="none" stroke="{c}" stroke-width="1.5"/>'
         '<path d="M681 99 h8 M685 95 v4" stroke="{c}" stroke-width="1.5" stroke-linecap="round"/>'),
        ("02", "Grounded AI & Full-Stack", "Next.js · TS · Python · FastAPI · Prisma", t["mint"], t["mint_soft"],
         '<circle cx="685" cy="153" r="3" fill="{c}"/>'
         '<circle cx="677" cy="164" r="2.2" fill="{c}" opacity="0.7"/>'
         '<circle cx="693" cy="164" r="2.2" fill="{c}" opacity="0.7"/>'
         '<path d="M685 156 L677 162 M685 156 L693 162 M679 164 H691" stroke="{c}" stroke-width="1.2"/>'),
        ("03", "3D, Simulation & Games", "Three.js · WebGL · Godot 4 · NumPy", t["indigo"], t["indigo_soft"],
         '<polygon points="685,221 694,226 685,231 676,226" fill="none" stroke="{c}" stroke-width="1.35"/>'
         '<polygon points="676,226 685,231 685,241 676,236" fill="none" stroke="{c}" stroke-width="1.35"/>'
         '<polygon points="685,231 694,226 694,236 685,241" fill="{c}" fill-opacity="0.22" stroke="{c}" stroke-width="1.35"/>'),
    ]
    tracks_svg = []
    ty = 58
    for num, title, stack, col, soft, icon in tracks:
        tracks_svg.append(
            f'<g>'
            f'<rect x="656" y="{ty}" width="444" height="64" rx="11" fill="{t["surface_2"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<rect x="656" y="{ty+14}" width="3" height="36" rx="1.5" fill="{col}"/>'
            f'<rect x="669" y="{ty+16}" width="32" height="32" rx="8" fill="{soft}"/>'
            f'{icon.format(c=col)}'
            f'<text x="714" y="{ty+28}" font-family="{FONT_SANS}" font-size="14" font-weight="650" fill="{t["ink"]}">{esc(title)}</text>'
            f'<text x="714" y="{ty+47}" font-family="{FONT_MONO}" font-size="10.8" fill="{t["ink_muted"]}">{esc(stack)}</text>'
            f'<text x="1084" y="{ty+29}" text-anchor="end" font-family="{FONT_MONO}" font-size="11" font-weight="600" fill="{col}" opacity="0.88">{num}</text>'
            f'</g>'
        )
        ty += 72

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="288" viewBox="0 0 1120 288" role="img" aria-labelledby="term-title">
<title id="term-title">Developer profile terminal and engineering focus tracks</title>
<defs>
  <style>
    .blink {{ animation: blink 1.15s steps(1) infinite; }}
    @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
  </style>
</defs>

<!-- LEFT CARD: Neofetch Terminal -->
<rect x="1" y="1" width="616" height="286" rx="16" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1.2"/>
<path d="M1 17 a16 16 0 0 1 16 -16 h584 a16 16 0 0 1 16 16 v22 h-616 z" fill="{t['surface_2']}"/>
<line x1="1" y1="39" x2="617" y2="39" stroke="{t['border']}" stroke-width="1"/>
<!-- Window controls -->
<circle cx="23" cy="20" r="5" fill="{t['rust']}" opacity="0.88"/>
<circle cx="40" cy="20" r="5" fill="{t['amber']}" opacity="0.88"/>
<circle cx="57" cy="20" r="5" fill="{t['mint']}" opacity="0.88"/>
<text x="309" y="24" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" fill="{t['ink_muted']}">kunal@pune — zsh · neofetch</text>
<text x="594" y="24" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="{t['ink_dim']}">UTF-8</text>

<!-- Custom geometric KB monogram box -->
<rect x="28" y="60" width="136" height="154" rx="12" fill="{t['surface_2']}" stroke="{t['border']}" stroke-width="1"/>
<path d="M40 72 h10 M40 72 v10 M152 72 h-10 M152 72 v10 M40 202 h10 M40 202 v-10 M152 202 h-10 M152 202 v-10" fill="none" stroke="{t['ink_dim']}" stroke-width="1.2"/>
<!-- Wireframe isometric diamond behind monogram -->
<polygon points="96,86 132,106 132,146 96,166 60,146 60,106" fill="{t['mint']}" fill-opacity="0.06" stroke="{t['mint']}" stroke-width="1.2" opacity="0.7"/>
<polygon points="96,95 124,111 124,141 96,157 68,141 68,111" fill="none" stroke="{t['rust']}" stroke-width="1" stroke-dasharray="3 3" opacity="0.75"/>
<text x="96" y="137" text-anchor="middle" font-family="{FONT_SANS}" font-size="30" font-weight="800" letter-spacing="-1.5" fill="{t['ink']}">KB</text>
<text x="96" y="191" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1.4" fill="{t['ink_dim']}">DEV · 2026</text>
{''.join(sw_svg)}

<!-- Key-value neofetch output -->
<text x="196" y="70" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{t['rust']}">kunal<tspan fill="{t['ink_dim']}">@</tspan><tspan fill="{t['mint']}">badgujar</tspan></text>
<line x1="196" y1="78" x2="578" y2="78" stroke="{t['border_hi']}" stroke-width="1"/>
{''.join(kv_svg)}

<!-- Bottom prompt -->
<line x1="196" y1="234" x2="578" y2="234" stroke="{t['border']}" stroke-width="1"/>
<text x="196" y="257" font-family="{FONT_MONO}" font-size="11.5" fill="{t['ink_muted']}"><tspan fill="{t['mint']}">➜</tspan> ~ <tspan fill="{t['ink']}">./status</tspan>  <tspan fill="{t['ink_dim']}">—</tspan>  <tspan fill="{t['ink_soft']}">open to collaborate</tspan></text>
<rect x="456" y="246" width="7" height="13" rx="1" fill="{t['mint']}" class="blink"/>

<!-- RIGHT CARD: Engineering Tracks -->
<rect x="637" y="1" width="482" height="286" rx="16" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1.2"/>
<text x="656" y="34" font-family="{FONT_MONO}" font-size="11" font-weight="600" letter-spacing="1.4" fill="{t['ink_muted']}">ENGINEERING TRACKS</text>
<text x="1100" y="34" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" fill="{t['ink_dim']}">03 / CORE</text>
<line x1="656" y1="45" x2="1100" y2="45" stroke="{t['border']}" stroke-width="1"/>
{''.join(tracks_svg)}
</svg>'''


# ---------------------------------------------------------------------------
# 3. ISOMETRIC CONTRIBUTION SKYLINE + LANGUAGE DNA (1120 x 392)
# ---------------------------------------------------------------------------
def build_telemetry_svg(profile: dict, contrib: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    stats = profile["stats"]
    days = contrib.get("days", [])
    max_count = max((d.get("count", 0) for d in days), default=1) or 1

    # Organize days into calendar columns (Sun=0..Sat=6)
    weeks: list[list[dict | None]] = []
    current_week: list[dict | None] = [None] * 7
    started = False
    for d in days:
        parsed = dt.date.fromisoformat(d["date"])
        # Python weekday(): Mon=0..Sun=6 -> convert to Sun=0..Sat=6
        row = (parsed.weekday() + 1) % 7
        if started and row == 0:
            weeks.append(current_week)
            current_week = [None] * 7
        started = True
        current_week[row] = d
    if any(x is not None for x in current_week):
        weeks.append(current_week)

    n_cols = len(weeks)
    # Axonometric sweeping projection vectors (guaranteed positive determinant & painter's order!)
    # Increasing col moves right & slightly down; increasing row moves left-down toward camera.
    c_dx, c_dy = 15.8, 2.2
    r_dx, r_dy = -16.5, 9.0
    gap = 0.78  # footprint inside cell

    def proj(col: float, row: float) -> tuple[float, float]:
        return col * c_dx + row * r_dx, col * c_dy + row * r_dy

    # Compute bounding box of base corners + max tower height to center cleanly
    corners = [proj(0, 0), proj(n_cols, 0), proj(n_cols, 7), proj(0, 7)]
    min_x = min(p[0] for p in corners)
    max_x = max(p[0] for p in corners)
    min_y = min(p[1] for p in corners)
    max_y = max(p[1] for p in corners)

    # Shift to center inside x=[38..1082], leaving generous headroom AND clear margin above Language DNA (y=368)
    ox = (1120 - (max_x - min_x)) / 2 - min_x
    oy = 148 - min_y

    # Pedestal base plate under the entire city
    pad = 0.45
    bp = [
        proj(-pad, -pad),
        proj(n_cols + pad - 0.15, -pad),
        proj(n_cols + pad - 0.15, 7 + pad - 0.15),
        proj(-pad, 7 + pad - 0.15),
    ]
    bp_pts = " ".join(f"{ox + x:.1f},{oy + y:.1f}" for x, y in bp)
    bp_drop_l = f"{ox+bp[3][0]:.1f},{oy+bp[3][1]:.1f} {ox+bp[2][0]:.1f},{oy+bp[2][1]:.1f} {ox+bp[2][0]:.1f},{oy+bp[2][1]+9:.1f} {ox+bp[3][0]:.1f},{oy+bp[3][1]+9:.1f}"
    bp_drop_r = f"{ox+bp[2][0]:.1f},{oy+bp[2][1]:.1f} {ox+bp[1][0]:.1f},{oy+bp[1][1]:.1f} {ox+bp[1][0]:.1f},{oy+bp[1][1]+9:.1f} {ox+bp[2][0]:.1f},{oy+bp[2][1]+9:.1f}"

    # Month labels placed right beneath the front edge (row=7.0 -> 7.85 with subtle tick)
    # Using exact col + 0.5 at row=7.9 so projection offset stays visually locked to each month's columns
    month_labels = []
    seen_months: set[tuple[int, int]] = set()
    for ci, wk in enumerate(weeks):
        first = next((x for x in wk if x is not None), None)
        if not first:
            continue
        pdate = dt.date.fromisoformat(first["date"])
        key = (pdate.year, pdate.month)
        if key not in seen_months and 0 <= ci <= n_cols - 2:
            seen_months.add(key)
            # Align label horizontally with middle-row (row=3.5) of that month's column via subtle vertical shift below pedestal front edge
            tx, ty = proj(ci + 0.5, 7.0)
            if not month_labels or abs(ci - month_labels[-1][0]) >= 3:
                month_labels.append((ci, ox + tx, oy + ty + 20, MONTH_NAMES[pdate.month - 1]))
    month_svg = [
        f'<line x1="{mx:.1f}" y1="{my - 11:.1f}" x2="{mx:.1f}" y2="{my - 16:.1f}" stroke="{t["border_hi"]}" stroke-width="0.9"/>'
        f'<text x="{mx:.1f}" y="{my:.1f}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" fill="{t["ink_dim"]}">{lbl}</text>'
        for _, mx, my, lbl in month_labels
    ]

    # Build towers back-to-front: col 0..n_cols-1, row 0..6
    towers = []
    peak_coords: tuple[float, float, int, str] | None = None
    margin = (1.0 - gap) / 2.0

    for ci, wk in enumerate(weeks):
        for ri in range(7):
            cell = wk[ri]
            if cell is None:
                continue
            lvl = int(cell.get("level", 0))
            cnt = int(cell.get("count", 0))

            if cnt == 0:
                h = 2.6
            else:
                h = 7.0 + (cnt / max_count) ** 0.68 * 70.0

            c0, c1 = ci + margin, ci + 1 - margin
            r0, r1 = ri + margin, ri + 1 - margin
            # 4 base corners in screen space: back(0,0), right(1,0), front(1,1), left(0,1)
            bx0, by0 = proj(c0, r0)
            bx1, by1 = proj(c1, r0)
            bx2, by2 = proj(c1, r1)
            bx3, by3 = proj(c0, r1)
            b = [(ox + bx0, oy + by0), (ox + bx1, oy + by1), (ox + bx2, oy + by2), (ox + bx3, oy + by3)]
            u = [(x, y - h) for x, y in b]

            top_c = t[f"sky_{lvl}_top"]
            left_c = t[f"sky_{lvl}_left"]
            right_c = t[f"sky_{lvl}_right"]

            top_poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in u)
            # Front-left face connects u[3]->u[2]->b[2]->b[3]; front-right connects u[2]->u[1]->b[1]->b[2]
            left_poly = f"{u[3][0]:.1f},{u[3][1]:.1f} {u[2][0]:.1f},{u[2][1]:.1f} {b[2][0]:.1f},{b[2][1]:.1f} {b[3][0]:.1f},{b[3][1]:.1f}"
            right_poly = f"{u[2][0]:.1f},{u[2][1]:.1f} {u[1][0]:.1f},{u[1][1]:.1f} {b[1][0]:.1f},{b[1][1]:.1f} {b[2][0]:.1f},{b[2][1]:.1f}"

            stroke_c = t["border"] if lvl == 0 else t["bg"]
            sw = "0.35" if lvl == 0 else "0.45"

            towers.append(
                f'<polygon points="{left_poly}" fill="{left_c}" stroke="{stroke_c}" stroke-width="{sw}" stroke-linejoin="round"/>'
                f'<polygon points="{right_poly}" fill="{right_c}" stroke="{stroke_c}" stroke-width="{sw}" stroke-linejoin="round"/>'
                f'<polygon points="{top_poly}" fill="{top_c}" stroke="{stroke_c}" stroke-width="{sw}" stroke-linejoin="round"/>'
            )

            # Subtle peak rooftop beacon on level-4 days
            if lvl == 4:
                tcx = (u[0][0] + u[2][0]) / 2
                tcy = (u[0][1] + u[2][1]) / 2
                towers.append(
                    f'<circle cx="{tcx:.1f}" cy="{tcy:.1f}" r="2.2" fill="#FFF3EB" class="beacon"/>'
                )
                if peak_coords is None or cnt > peak_coords[2]:
                    peak_coords = (tcx, tcy, cnt, cell["date"])

    # Peak day callout pin
    callout_svg = ""
    if peak_coords:
        px, py, pcnt, pdate = peak_coords
        try:
            pd = dt.date.fromisoformat(pdate)
            plabel = f"PEAK {pcnt} · {MONTH_NAMES[pd.month - 1].upper()} {pd.day}"
        except Exception:
            plabel = f"PEAK {pcnt}"
        lx = px - 12 if px > 900 else px + 14
        anchor = "end" if px > 900 else "start"
        callout_svg = (
            f'<line x1="{px:.1f}" y1="{py-2:.1f}" x2="{px:.1f}" y2="{py-24:.1f}" stroke="{t["rust"]}" stroke-width="1.1"/>'
            f'<line x1="{px:.1f}" y1="{py-24:.1f}" x2="{lx:.1f}" y2="{py-24:.1f}" stroke="{t["rust"]}" stroke-width="1.1"/>'
            f'<circle cx="{px:.1f}" cy="{py-24:.1f}" r="2.4" fill="{t["rust"]}"/>'
            f'<text x="{lx + (-5 if anchor == "end" else 5):.1f}" y="{py-20.5:.1f}" text-anchor="{anchor}" '
            f'font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="0.6" fill="{t["rust"]}">{esc(plabel)}</text>'
        )

    # Language DNA stacked bar
    lang_colors = [t["indigo"], t["rust"], t["amber"], t["mint"], t["ink_dim"]]
    langs = profile.get("languages", [])
    bar_x, bar_w, bar_y, bar_h = 38.0, 1044.0, 404.0, 10.0
    seg_svg = []
    leg_svg = []
    cur_x = bar_x
    leg_x = bar_x
    for i, item in enumerate(langs):
        pct = float(item["pct"])
        col = lang_colors[i % len(lang_colors)]
        w = max(4.0, bar_w * (pct / 100.0))
        if i == len(langs) - 1:
            w = max(4.0, bar_x + bar_w - cur_x)
        seg_svg.append(
            f'<rect x="{cur_x:.1f}" y="{bar_y:.1f}" width="{max(1.0, w - 2):.1f}" height="{bar_h:.1f}" fill="{col}"/>'
        )
        cur_x += w
        leg_svg.append(
            f'<circle cx="{leg_x + 4:.1f}" cy="435" r="4" fill="{col}"/>'
            f'<text x="{leg_x + 13:.1f}" y="438.5" font-family="{FONT_MONO}" font-size="10.8" fill="{t["ink_soft"]}">'
            f'{esc(item["name"])} <tspan fill="{t["ink_dim"]}">{pct:.1f}%</tspan></text>'
        )
        leg_x += len(item["name"]) * 6.9 + 72

    span_label = format_month_span(contrib.get("range_start", ""), contrib.get("range_end", ""))

    # Compact legend swatches (Less -> More)
    heat_legend = []
    lx0 = 968
    heat_legend.append(f'<text x="{lx0 - 10}" y="82" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="{t["ink_dim"]}">LESS</text>')
    for i in range(5):
        heat_legend.append(f'<rect x="{lx0 + i*14}" y="73" width="10" height="10" rx="2" fill="{t[f"sky_{i}_top"]}"/>')
    heat_legend.append(f'<text x="{lx0 + 76}" y="82" font-family="{FONT_MONO}" font-size="9.5" fill="{t["ink_dim"]}">MORE</text>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="462" viewBox="0 0 1120 462" role="img" aria-labelledby="tel-title tel-desc">
<title id="tel-title">Contribution skyline and language distribution</title>
<desc id="tel-desc">{stats['contributions_year']} GitHub contributions across {stats['active_days']} active days plotted as an isometric skyline, plus repository language breakdown.</desc>
<defs>
  <clipPath id="bar-clip"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/></clipPath>
  <style>
    .beacon {{ animation: beacon 2.4s ease-in-out infinite; }}
    @keyframes beacon {{ 0%,100% {{ opacity: 0.95; }} 50% {{ opacity: 0.28; }} }}
  </style>
</defs>

<rect x="1" y="1" width="1118" height="460" rx="18" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1.2"/>

<!-- Header band -->
<text x="38" y="34" font-family="{FONT_MONO}" font-size="10.5" font-weight="600" letter-spacing="1.5" fill="{t['mint']}">ACTIVITY SKYLINE  ·  {esc(span_label.upper())}</text>
<text x="38" y="64" font-family="{FONT_SANS}" font-size="25" font-weight="720" letter-spacing="-0.6" fill="{t['ink']}">{stats['contributions_year']:,} <tspan font-weight="400" font-size="20" fill="{t['ink_muted']}">contributions in the last year</tspan></text>

<!-- Compact top-right stat pills -->
<g transform="translate(768, 22)">
  <rect x="0" y="0" width="96" height="36" rx="8" fill="{t['surface_2']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="48" y="16" text-anchor="middle" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['ink']}">{stats['active_days']}</text>
  <text x="48" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.2" letter-spacing="0.7" fill="{t['ink_dim']}">ACTIVE DAYS</text>

  <rect x="106" y="0" width="96" height="36" rx="8" fill="{t['surface_2']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="154" y="16" text-anchor="middle" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['rust']}">{stats['peak_count']}</text>
  <text x="154" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.2" letter-spacing="0.7" fill="{t['ink_dim']}">PEAK DAY</text>

  <rect x="212" y="0" width="102" height="36" rx="8" fill="{t['surface_2']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="263" y="16" text-anchor="middle" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['mint']}">{stats['longest_streak']}d</text>
  <text x="263" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.2" letter-spacing="0.7" fill="{t['ink_dim']}">BEST STREAK</text>
</g>
{''.join(heat_legend)}

<!-- Isometric Pedestal -->
<polygon points="{bp_drop_l}" fill="{t['shadow']}" opacity="0.55"/>
<polygon points="{bp_drop_r}" fill="{t['shadow']}" opacity="0.35"/>
<polygon points="{bp_pts}" fill="{t['surface_2']}" stroke="{t['border_hi']}" stroke-width="1"/>

<!-- Real 3D Contribution Towers -->
{''.join(towers)}
{callout_svg}
{''.join(month_svg)}

<!-- Language DNA Footer -->
<line x1="38" y1="378" x2="1082" y2="378" stroke="{t['border']}" stroke-width="1"/>
<text x="38" y="395" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1.2" fill="{t['ink_dim']}">LANGUAGE DNA</text>
<text x="1082" y="395" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="{t['ink_dim']}">AUTO-REFRESHED VIA GITHUB ACTIONS</text>
<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t['surface_2']}"/>
<g clip-path="url(#bar-clip)">{''.join(seg_svg)}</g>
{''.join(leg_svg)}
</svg>'''


# ---------------------------------------------------------------------------
# 4. FLAGSHIP BENTO CARDS (548 x 248 each — clickable in README)
# ---------------------------------------------------------------------------
def card_shell(t: dict, eyebrow: str, badge: str, title: str, sub: str, detail: str, chips: list[str], accent: str, accent_soft: str, metric: str, art_svg: str, cid: str, css: str = "") -> str:
    chip_svg = []
    cx = 28
    for ch in chips:
        cw = max(46, len(ch) * 7.1 + 18)
        chip_svg.append(
            f'<rect x="{cx:.1f}" y="198" width="{cw:.1f}" height="24" rx="6" fill="{t["surface_2"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<text x="{cx + cw/2:.1f}" y="213.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.2" fill="{t["ink_soft"]}">{esc(ch)}</text>'
        )
        cx += cw + 8

    bw = max(46, len(badge) * 6.8 + 16)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="548" height="248" viewBox="0 0 548 248" role="img" aria-labelledby="{cid}-t">
<title id="{cid}-t">{esc(title)} — {esc(sub)}</title>
<defs>
  <clipPath id="{cid}-clip"><rect x="1" y="1" width="546" height="246" rx="16"/></clipPath>
  <radialGradient id="{cid}-glow" cx="85%" cy="48%" r="45%">
    <stop offset="0%" stop-color="{accent}" stop-opacity="0.18"/>
    <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
  </radialGradient>
  <style>
    {css}
  </style>
</defs>
<g clip-path="url(#{cid}-clip)">
  <rect x="0" y="0" width="548" height="248" fill="{t['surface']}"/>
  <rect x="0" y="0" width="548" height="248" fill="url(#{cid}-glow)"/>
  <rect x="0" y="0" width="548" height="3" fill="{accent}" opacity="0.9"/>

  <!-- Top row: eyebrow + metric + pill -->
  <text x="28" y="34" font-family="{FONT_MONO}" font-size="10" font-weight="600" letter-spacing="1.2" fill="{accent}">{esc(eyebrow)}</text>
  <text x="{520 - bw - 10:.1f}" y="34" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" font-weight="600" fill="{t['ink_muted']}">{esc(metric)}</text>
  <rect x="{520 - bw:.1f}" y="19" width="{bw:.1f}" height="21" rx="10.5" fill="{accent_soft}" stroke="{accent}" stroke-opacity="0.45" stroke-width="1"/>
  <text x="{520 - bw/2:.1f}" y="33" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.8" font-weight="700" fill="{accent}">{esc(badge)}</text>

  <!-- Right bespoke product illustration -->
  {art_svg}

  <!-- Left typography -->
  <text x="28" y="92" font-family="{FONT_SANS}" font-size="29" font-weight="760" letter-spacing="-0.8" fill="{t['ink']}">{esc(title)}</text>
  <text x="28" y="122" font-family="{FONT_SANS}" font-size="14.2" font-weight="550" fill="{t['ink_soft']}">{esc(sub)}</text>
  <text x="28" y="146" font-family="{FONT_SANS}" font-size="12.2" fill="{t['ink_muted']}">{esc(detail.split('|')[0].strip())}</text>
  <text x="28" y="164" font-family="{FONT_SANS}" font-size="12.2" fill="{t['ink_muted']}">{esc(detail.split('|')[1].strip() if '|' in detail else '')}</text>

  <!-- Subtle arrow indicator bottom-right -->
  <text x="520" y="214" text-anchor="end" font-family="{FONT_MONO}" font-size="11" font-weight="600" fill="{accent}">VIEW REPO →</text>

  {''.join(chip_svg)}
</g>
<rect x="1" y="1" width="546" height="246" rx="16" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>'''


def build_flagship_cards(profile: dict, theme_name: str) -> dict[str, str]:
    t = THEMES[theme_name]
    fl = profile["flagships"]
    out: dict[str, str] = {}

    # 1. RustPDF — stacked PDF pages with animated local scan bar
    rp = fl["rustpdf"]
    rp_art = f'''
    <g transform="translate(358, 66)">
      <rect x="26" y="18" width="96" height="106" rx="8" fill="{t['surface_3']}" stroke="{t['border_hi']}" stroke-width="1" transform="rotate(-7 74 71)"/>
      <rect x="44" y="14" width="96" height="106" rx="8" fill="{t['surface_2']}" stroke="{t['rust']}" stroke-opacity="0.45" stroke-width="1" transform="rotate(5 92 67)"/>
      <rect x="34" y="10" width="98" height="110" rx="9" fill="{t['bg']}" stroke="{t['rust']}" stroke-width="1.5"/>
      <polygon points="108,10 132,34 108,34" fill="{t['rust']}" fill-opacity="0.28"/>
      <text x="48" y="34" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" fill="{t['rust']}">PDF</text>
      <rect x="48" y="46" width="68" height="5" rx="2.5" fill="{t['ink_dim']}" opacity="0.5"/>
      <rect x="48" y="58" width="52" height="5" rx="2.5" fill="{t['ink_dim']}" opacity="0.35"/>
      <rect x="48" y="70" width="62" height="5" rx="2.5" fill="{t['ink_dim']}" opacity="0.35"/>
      <rect x="48" y="86" width="70" height="20" rx="5" fill="{t['rust_soft']}" stroke="{t['rust']}" stroke-opacity="0.5" stroke-width="0.9"/>
      <text x="83" y="99.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.6" font-weight="700" fill="{t['rust']}">30 TOOLS</text>
      <rect x="36" y="16" width="94" height="3" rx="1.5" fill="{t['rust']}" class="scan"/>
    </g>'''
    out["card-rustpdf"] = card_shell(
        t, "01 · DESKTOP SUITE", rp["version"], "RustPDF",
        "30 offline PDF tools for Win & Linux.",
        "Reorder, merge, compress & convert|locally — zero cloud, MIT licensed.",
        ["Rust", "egui", "lopdf"], t["rust"], t["rust_soft"],
        f"★ {rp['stars']} · ⑂ {rp['forks']}", rp_art, "c-rp",
        ".scan { animation: scan 3.6s ease-in-out infinite; } @keyframes scan { 0%,100% { transform: translateY(0px); opacity: 0.2; } 50% { transform: translateY(96px); opacity: 0.9; } }",
    )

    # 2. DropDock — floating Windows dock with lifted screenshot card
    dd = fl["DeskDrop"]
    dd_art = f'''
    <g transform="translate(342, 74)">
      <rect x="6" y="42" width="174" height="62" rx="14" fill="{t['surface_2']}" stroke="{t['border_hi']}" stroke-width="1.2"/>
      <!-- Mini cards inside dock -->
      <rect x="18" y="54" width="32" height="38" rx="6" fill="{t['rust_soft']}" stroke="{t['rust']}" stroke-opacity="0.5" stroke-width="1"/>
      <circle cx="34" cy="68" r="5" fill="{t['rust']}" opacity="0.7"/>
      <rect x="24" y="79" width="20" height="3" rx="1.5" fill="{t['rust']}" opacity="0.6"/>

      <g class="lift">
        <rect x="58" y="34" width="36" height="44" rx="7" fill="{t['mint_soft']}" stroke="{t['mint']}" stroke-width="1.4"/>
        <path d="M64 62 L72 51 L78 58 L83 52 L88 62 Z" fill="{t['mint']}" opacity="0.65"/>
        <circle cx="84" cy="44" r="3" fill="{t['amber']}"/>
      </g>

      <rect x="102" y="54" width="32" height="38" rx="6" fill="{t['indigo_soft']}" stroke="{t['indigo']}" stroke-opacity="0.5" stroke-width="1"/>
      <rect x="108" y="63" width="20" height="3" rx="1.5" fill="{t['indigo']}" opacity="0.7"/>
      <rect x="108" y="70" width="14" height="3" rx="1.5" fill="{t['indigo']}" opacity="0.5"/>
      <rect x="108" y="77" width="18" height="3" rx="1.5" fill="{t['indigo']}" opacity="0.4"/>

      <rect x="142" y="54" width="26" height="38" rx="6" fill="{t['surface_3']}" stroke="{t['border_hi']}" stroke-width="1"/>
      <rect x="148" y="63" width="14" height="20" rx="2.5" fill="none" stroke="{t['ink_dim']}" stroke-width="1.1"/>
      <rect x="74" y="96" width="38" height="3" rx="1.5" fill="{t['mint']}" opacity="0.65"/>
    </g>'''
    out["card-dropdock"] = card_shell(
        t, "02 · WINDOWS UTILITY", dd["version"], "DropDock",
        "Floating dock for recent desktop files.",
        "Ctrl+Shift+Space to grab screenshots,|PDFs & Excel sheets into any app.",
        ["Rust", "Slint", "Win32"], t["mint"], t["mint_soft"],
        "Win 10 / 11", dd_art, "c-dd",
        ".lift { animation: lift 3.4s ease-in-out infinite; } @keyframes lift { 0%,100% { transform: translateY(0px); } 50% { transform: translateY(-9px); } }",
    )

    # 3. Saras AI — lecture timeline + checkpoint nodes + revision loop
    sa = fl["sarasai"]
    sa_art = f'''
    <g transform="translate(348, 72)">
      <rect x="8" y="8" width="160" height="106" rx="11" fill="{t['bg']}" stroke="{t['border_hi']}" stroke-width="1.2"/>
      <!-- Lecture frame -->
      <rect x="18" y="18" width="140" height="58" rx="7" fill="{t['indigo_soft']}" stroke="{t['indigo']}" stroke-opacity="0.4" stroke-width="1"/>
      <polygon points="82,37 82,57 100,47" fill="{t['indigo']}"/>
      <!-- Scrub track + checkpoint dots -->
      <line x1="22" y1="90" x2="154" y2="90" stroke="{t['border_hi']}" stroke-width="3" stroke-linecap="round"/>
      <line x1="22" y1="90" x2="108" y2="90" stroke="{t['indigo']}" stroke-width="3" stroke-linecap="round"/>
      <circle cx="52" cy="90" r="4.5" fill="{t['mint']}"/>
      <circle cx="88" cy="90" r="4.5" fill="{t['rust']}" class="dotpulse"/>
      <circle cx="128" cy="90" r="4" fill="{t['surface_3']}" stroke="{t['border_hi']}" stroke-width="1.2"/>
      <text x="22" y="106" font-family="{FONT_MONO}" font-size="8.4" fill="{t['ink_dim']}">34 CH · 68 QUIZZES</text>
    </g>'''
    out["card-saras"] = card_shell(
        t, "03 · ACTIVE LEARNING", "LIVE", "Saras AI",
        "Video lectures → active revision.",
        "Turns missed quiz checkpoints into|cited, scheduled study tasks.",
        ["Next.js", "TypeScript", "Prisma"], t["indigo"], t["indigo_soft"],
        "10 Lectures", sa_art, "c-sa",
        ".dotpulse { animation: dp 2.2s ease-in-out infinite; } @keyframes dp { 0%,100% { r: 4.5; opacity: 1; } 50% { r: 6.2; opacity: 0.55; } }",
    )

    # 4. Optima AI — code diff + benchmark acceleration bar
    op = fl["SML-Code-Optimiser"]
    op_art = f'''
    <g transform="translate(348, 72)">
      <rect x="8" y="8" width="160" height="106" rx="11" fill="{t['bg']}" stroke="{t['border_hi']}" stroke-width="1.2"/>
      <!-- Before lines -->
      <rect x="20" y="22" width="110" height="5" rx="2.5" fill="{t['rust']}" opacity="0.55"/>
      <rect x="20" y="33" width="132" height="5" rx="2.5" fill="{t['rust']}" opacity="0.4"/>
      <rect x="20" y="44" width="88" height="5" rx="2.5" fill="{t['rust']}" opacity="0.32"/>
      <!-- Divider -->
      <line x1="20" y1="59" x2="156" y2="59" stroke="{t['border']}" stroke-width="1" stroke-dasharray="3 3"/>
      <!-- After optimized lines -->
      <rect x="20" y="69" width="76" height="5" rx="2.5" fill="{t['mint']}" opacity="0.9"/>
      <rect x="20" y="80" width="52" height="5" rx="2.5" fill="{t['mint']}" opacity="0.72"/>
      <!-- Animated progress benchmark bar -->
      <rect x="20" y="96" width="136" height="7" rx="3.5" fill="{t['surface_2']}"/>
      <rect x="20" y="96" width="96" height="7" rx="3.5" fill="{t['amber']}" class="bench"/>
    </g>'''
    out["card-optima"] = card_shell(
        t, "04 · CODE OPTIMIZER", "LIVE", "Optima AI",
        "Autonomous code refactoring engine.",
        "Sandboxed checks, benchmarking &|micropayment flow via Algorand.",
        ["Next.js", "Python", "Piston"], t["amber"], t["amber_soft"],
        f"⑂ {op['forks']} forks", op_art, "c-op",
        ".bench { animation: bench 3.2s ease-in-out infinite; } @keyframes bench { 0%,100% { width: 58px; } 50% { width: 122px; } }",
    )
    return out


# ---------------------------------------------------------------------------
# 5. TOOLKIT BLUEPRINT (1120 x 176)
# ---------------------------------------------------------------------------
def build_stack_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    cols = [
        ("LANGUAGES", t["rust"], ["TypeScript", "Rust", "Python", "JavaScript", "C++", "GDScript", "SQL"]),
        ("INTERFACE & 3D", t["mint"], ["React 19", "Next.js", "Tailwind CSS", "egui", "Slint", "Three.js", "Godot 4"]),
        ("SYSTEMS & AI", t["indigo"], ["Win32 API", "FastAPI", "Node.js", "Prisma", "LLM / RAG", "NumPy / SciPy"]),
        ("DATA & SHIP", t["amber"], ["PostgreSQL", "SQLite", "Supabase", "Firebase", "Docker", "GitHub Actions"]),
    ]
    col_svg = []
    for idx, (heading, col, items) in enumerate(cols):
        x0 = idx * 280
        if idx > 0:
            col_svg.append(f'<line x1="{x0}" y1="22" x2="{x0}" y2="154" stroke="{t["border"]}" stroke-width="1"/>')
        col_svg.append(
            f'<circle cx="{x0 + 30}" cy="34" r="3" fill="{col}"/>'
            f'<text x="{x0 + 40}" y="38" font-family="{FONT_MONO}" font-size="10.2" font-weight="700" letter-spacing="1.4" fill="{col}">{esc(heading)}</text>'
        )
        # Flow tags in two crisp rows inside 240px width
        tx = x0 + 26
        ty = 58
        for item in items:
            tw = max(48, len(item) * 6.8 + 16)
            if tx + tw > x0 + 262:
                tx = x0 + 26
                ty += 31
            col_svg.append(
                f'<rect x="{tx:.1f}" y="{ty}" width="{tw:.1f}" height="24" rx="6" fill="{t["surface_2"]}" stroke="{t["border"]}" stroke-width="0.9"/>'
                f'<text x="{tx + tw/2:.1f}" y="{ty + 15.5}" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.2" fill="{t["ink_soft"]}">{esc(item)}</text>'
            )
            tx += tw + 7

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="176" viewBox="0 0 1120 176" role="img" aria-labelledby="stk-t">
<title id="stk-t">Technical toolkit blueprint</title>
<rect x="1" y="1" width="1118" height="174" rx="16" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1.2"/>
{''.join(col_svg)}
</svg>'''


# ---------------------------------------------------------------------------
# 6. SELF-HOSTED ACTION PILL BUTTONS (172 x 42)
# ---------------------------------------------------------------------------
def build_buttons(theme_name: str) -> dict[str, str]:
    t = THEMES[theme_name]
    specs = {
        "btn-github": ("GITHUB", t["ink"],
                       '<path d="M12 2.5C6.7 2.5 2.5 6.8 2.5 12c0 4.2 2.7 7.7 6.5 9 .5.1.6-.2.6-.5v-1.7c-2.6.6-3.2-1.1-3.2-1.1-.4-1.1-1-1.4-1-1.4-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .8 1.5 2.2 1 2.8.8.1-.6.3-1 .6-1.3-2.1-.2-4.3-1.1-4.3-4.7 0-1 .4-1.9 1-2.5-.1-.3-.4-1.2.1-2.5 0 0 .8-.3 2.6 1 .8-.2 1.6-.3 2.4-.3s1.6.1 2.4.3c1.8-1.2 2.6-1 2.6-1 .5 1.3.2 2.2.1 2.5.6.6 1 1.5 1 2.5 0 3.6-2.2 4.5-4.3 4.7.3.3.6.9.6 1.8v2.6c0 .3.2.6.7.5 3.7-1.3 6.4-4.8 6.4-9 0-5.2-4.2-9.5-9.5-9.5z" fill="{c}"/>'),
        "btn-linkedin": ("LINKEDIN", t["indigo"],
                         '<rect x="3" y="3" width="18" height="18" rx="3.5" fill="none" stroke="{c}" stroke-width="1.8"/>'
                         '<circle cx="8" cy="8.3" r="1.2" fill="{c}"/>'
                         '<line x1="8" y1="11.2" x2="8" y2="16.8" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>'
                         '<path d="M12 16.8v-5.6m0 2c0-1.6 1.3-2.4 2.5-2.4 1.3 0 2.3.8 2.3 2.6v3.4" fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>'),
        "btn-email": ("EMAIL", t["rust"],
                      '<rect x="2.8" y="5.2" width="18.4" height="13.6" rx="2.5" fill="none" stroke="{c}" stroke-width="1.8"/>'
                      '<path d="M3.5 6.8l8.5 6.4 8.5-6.4" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>'),
        "btn-repos": ("ALL REPOS", t["mint"],
                      '<path d="M4.5 5.5A2.5 2.5 0 0 1 7 3h11.5v15H7a2.5 2.5 0 0 0-2.5 2.5z" fill="none" stroke="{c}" stroke-width="1.7" stroke-linejoin="round"/>'
                      '<path d="M4.5 20.5V5.5M7 18h11.5v3H7a2.5 2.5 0 0 1-2.5-2.5z" fill="none" stroke="{c}" stroke-width="1.7" stroke-linejoin="round"/>'),
    }
    res: dict[str, str] = {}
    for key, (label, accent, icon) in specs.items():
        res[key] = f'''<svg xmlns="http://www.w3.org/2000/svg" width="168" height="42" viewBox="0 0 168 42" role="img" aria-label="{label}">
<rect x="1" y="1" width="166" height="40" rx="10" fill="{t['surface']}" stroke="{t['border_hi']}" stroke-width="1.2"/>
<g transform="translate(26, 9)">{icon.format(c=accent)}</g>
<text x="58" y="25.5" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" letter-spacing="1.1" fill="{t['ink']}">{label}</text>
</svg>'''
    return res


# ---------------------------------------------------------------------------
# 7. FOOTER HORIZON (1120 x 114)
# ---------------------------------------------------------------------------
def build_footer_svg(profile: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    waves = []
    specs = [
        (78, 8, t["mint"], 0.30, 1.3, "w1"),
        (86, 10, t["rust"], 0.25, 1.1, "w2"),
        (94, 6, t["indigo"], 0.24, 1.0, "w3"),
    ]
    for base_y, amp, col, op, sw, cls in specs:
        pts = []
        for x in range(0, 1281, 40):
            y = base_y + math.sin(x / 160.0 * math.pi) * amp
            pts.append(f"{x},{y:.1f}")
        d = "M " + " L ".join(pts)
        waves.append(f'<path class="{cls}" d="{d}" fill="none" stroke="{col}" stroke-width="{sw}" opacity="{op}"/>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="114" viewBox="0 0 1120 114" role="img" aria-labelledby="ft-t">
<title id="ft-t">Profile footer</title>
<defs>
  <clipPath id="ft-clip"><rect x="1" y="1" width="1118" height="112" rx="16"/></clipPath>
  <style>
    .w1 {{ animation: drift 9s ease-in-out infinite; }}
    .w2 {{ animation: drift 12s ease-in-out infinite reverse; }}
    .w3 {{ animation: drift 15s ease-in-out infinite; }}
    @keyframes drift {{ 0%,100% {{ transform: translateX(0px); }} 50% {{ transform: translateX(-60px); }} }}
  </style>
</defs>
<g clip-path="url(#ft-clip)">
  <rect x="0" y="0" width="1120" height="114" fill="{t['surface']}"/>
  {''.join(waves)}
  <text x="560" y="45" text-anchor="middle" font-family="{FONT_SANS}" font-size="16" font-weight="600" letter-spacing="-0.2" fill="{t['ink']}">Built to run locally. Engineered to explain itself.</text>
  <text x="560" y="68" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.2" letter-spacing="1.2" fill="{t['ink_muted']}">{esc(profile['name'].upper())}  ·  PUNE, INDIA  ·  UPDATED {esc(profile['updated_at'])}</text>
</g>
<rect x="1" y="1" width="1118" height="112" rx="16" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>'''


def write_svg(filename: str, content: str) -> None:
    path = ASSETS_DIR / filename
    path.write_text(content.strip() + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate dual-theme GitHub profile SVGs.")
    parser.add_argument("--fetch", action="store_true", help="Fetch live data from GitHub before rendering.")
    args = parser.parse_args()

    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    contrib = json.loads(CONTRIB_PATH.read_text(encoding="utf-8"))

    if args.fetch:
        profile, contrib = fetch_live_data(profile, contrib)
        PROFILE_PATH.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        CONTRIB_PATH.write_text(json.dumps(contrib, indent=2) + "\n", encoding="utf-8")

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    generated: list[str] = []
    for theme_name in ("dark", "light"):
        write_svg(f"hero-{theme_name}.svg", build_hero_svg(profile, theme_name))
        write_svg(f"terminal-{theme_name}.svg", build_terminal_svg(profile, theme_name))
        write_svg(f"telemetry-{theme_name}.svg", build_telemetry_svg(profile, contrib, theme_name))
        write_svg(f"stack-{theme_name}.svg", build_stack_svg(theme_name))
        write_svg(f"footer-{theme_name}.svg", build_footer_svg(profile, theme_name))
        generated.extend([
            f"hero-{theme_name}.svg",
            f"terminal-{theme_name}.svg",
            f"telemetry-{theme_name}.svg",
            f"stack-{theme_name}.svg",
            f"footer-{theme_name}.svg",
        ])
        for cid, svg in build_flagship_cards(profile, theme_name).items():
            fn = f"{cid}-{theme_name}.svg"
            write_svg(fn, svg)
            generated.append(fn)
        for bid, svg in build_buttons(theme_name).items():
            fn = f"{bid}-{theme_name}.svg"
            write_svg(fn, svg)
            generated.append(fn)

    print(f"Generated {len(generated)} SVGs in {ASSETS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
