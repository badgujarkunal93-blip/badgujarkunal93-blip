#!/usr/bin/env python3
"""
Zero-dependency SVG generator for Kunal Badgujar's GitHub profile README.

Produces dual-theme (Obsidian Studio dark + Drafting Paper light) bespoke
animated SVGs with zero external fonts, scripts, or third-party widgets.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import math
import os
import re
import sys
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

# Excluded repository/language digests (kept out of public profile summary)
EXCLUDED_REPO_HASHES = {
    "b9f15efb485f6dce595250d984ac329a3a69dac9435ab5cb2015f8044f9cd3d0",
    "6fbfdd0639674af88c583638ae693331c3bcf69e9f11023b164f9b7537604665",
}
EXCLUDED_LANG_HASHES = {
    "521fe5c9ece1aa1f8b66228171598263574aefc6fa4ba06a61747ec81ee9f5a3",
    "d514590f895d710729d16ecfff3947014783dd8ca59c36e44a60504671389c1f",
    "a618021cd31d606d24579442560aefb7169a4f3cee55376f7f70d325f51f1901",
    "86f51b17077aee2d7885528286a00aa632489cfee188cc99fbec881feb06dca7",
}


def _digest(name: str) -> str:
    return hashlib.sha256(name.strip().lower().encode("utf-8")).hexdigest()


def _is_excluded_repo(name: str) -> bool:
    return _digest(name) in EXCLUDED_REPO_HASHES


def _is_excluded_lang(name: str) -> bool:
    return _digest(name) in EXCLUDED_LANG_HASHES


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
        "coral": "#EE8A62",
        "coral_soft": "#341F17",
        "indigo": "#A5B4FC",
        "indigo_soft": "#1E223A",
        "amber": "#F5C469",
        "amber_soft": "#332814",
        "shadow": "#050809",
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
        "coral": "#C2410C",
        "coral_soft": "#FBEAE2",
        "indigo": "#4338CA",
        "indigo_soft": "#E7E8FB",
        "amber": "#B45309",
        "amber_soft": "#F9EFD9",
        "shadow": "#D8CFC0",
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
        "User-Agent": "kunal-profile-svg-generator/2.0",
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
        repos = http_json(
            f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated",
            token,
        )
        if isinstance(repos, list):
            own = [
                r for r in repos
                if not r.get("fork")
                and r.get("name", "").lower() != username.lower()
                and not _is_excluded_repo(r.get("name", ""))
            ]
            profile["stats"]["own_repos"] = len(own)
            profile["stats"]["live_demos"] = sum(1 for r in own if r.get("homepage"))

            if token:
                lang_bytes: dict[str, int] = defaultdict(int)
                for r in own:
                    try:
                        lb = http_json(r["languages_url"], token)
                        if isinstance(lb, dict):
                            for k, v in lb.items():
                                if not _is_excluded_lang(k):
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
                            "name": "GDScript / Other",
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
        ("01", "Applied AI & LLM Applications", t["mint"]),
        ("02", "Full-Stack Product Engineering", t["coral"]),
        ("03", "Interactive 3D & Simulation", t["indigo"]),
        ("04", "Developer & Research Tools", t["amber"]),
    ]
    role_markup = [
        f'<g class="role-item r{i}">'
        f'<text x="74" y="256" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" fill="{col}">{num}</text>'
        f'<text x="100" y="256" font-family="{FONT_SANS}" font-size="13.5" font-weight="550" fill="{t["ink_soft"]}">{esc(label)}</text>'
        f'</g>'
        for i, (num, label, col) in enumerate(roles)
    ]

    grid_lines = []
    for gx in range(56, 1120, 56):
        grid_lines.append(f'<line x1="{gx}" y1="44" x2="{gx}" y2="390" stroke="{t["grid"]}" stroke-width="1"/>')
    for gy in range(88, 390, 44):
        grid_lines.append(f'<line x1="0" y1="{gy}" x2="1120" y2="{gy}" stroke="{t["grid"]}" stroke-width="1"/>')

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
    p_bot = ("#241916", "#1A120F", "#140D0B") if theme_name == "dark" else ("#FBECE5", "#E9CFC2", "#F3DFD5")
    p_mid = ("#132929", "#0D1E1E", "#0A1718") if theme_name == "dark" else ("#E4F4F2", "#C2E3DE", "#D5ECE9")
    p_top = ("#1B1E30", "#131524", "#0F111E") if theme_name == "dark" else ("#E9EAFB", "#CBCFF0", "#DBDFF6")

    metric_items = [
        (f"{stats['own_repos']}", "PROJECTS BUILT", t["coral"]),
        (f"{stats['live_demos']}", "LIVE DEPLOYMENTS", t["mint"]),
        (f"{stats['contributions_year']:,}", "CONTRIBUTIONS / YR", t["indigo"]),
        (f"{stats['active_days']}", "ACTIVE DAYS", t["ink_muted"]),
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
<title id="hero-title">Kunal Badgujar — Full-Stack and Applied AI Builder</title>
<desc id="hero-desc">Architectural hero banner for Kunal Badgujar, B.Tech CSE AI and ML student at MIT AOE Pune and Open-Source and AI Development Intern at Vicharanashala, IIT Ropar.</desc>
<defs>
  <clipPath id="hero-clip"><rect x="1" y="1" width="1118" height="388" rx="18"/></clipPath>
  <radialGradient id="glow-mint" cx="78%" cy="46%" r="36%">
    <stop offset="0%" stop-color="{t['mint']}" stop-opacity="{glow_op}"/>
    <stop offset="100%" stop-color="{t['mint']}" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="glow-coral" cx="84%" cy="76%" r="28%">
    <stop offset="0%" stop-color="{t['coral']}" stop-opacity="{glow2_op}"/>
    <stop offset="100%" stop-color="{t['coral']}" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="accent-line" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{t['coral']}"/>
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
  <rect x="0" y="0" width="1120" height="390" fill="{t['bg']}"/>
  <g opacity="0.55">{''.join(grid_lines)}</g>
  <rect x="0" y="0" width="1120" height="390" fill="url(#glow-mint)"/>
  <rect x="0" y="0" width="1120" height="390" fill="url(#glow-coral)"/>
  <rect x="0" y="0" width="1120" height="2.5" fill="url(#accent-line)"/>

  <rect x="0" y="2.5" width="1120" height="41.5" fill="{t['surface']}" fill-opacity="0.72"/>
  <line x1="0" y1="44" x2="1120" y2="44" stroke="{t['border']}" stroke-width="1"/>
  <circle cx="52" cy="24" r="4" fill="{t['mint']}" class="pulse"/>
  <circle cx="52" cy="24" r="8" fill="{t['mint']}" opacity="0.16" class="pulse"/>
  <text x="68" y="28" font-family="{FONT_MONO}" font-size="11" font-weight="600" letter-spacing="1.1" fill="{t['ink_muted']}">PUNE, IN  ·  {esc(profile['coords'])}</text>
  <text x="1068" y="28" text-anchor="end" font-family="{FONT_MONO}" font-size="11" font-weight="500" letter-spacing="0.8" fill="{t['ink_muted']}">MIT AOE '29  ·  <tspan fill="{t['mint']}">IIT ROPAR INTERN</tspan></text>

  <line x1="658" y1="44" x2="658" y2="390" stroke="{t['border']}" stroke-width="1" stroke-dasharray="3 5" opacity="0.8"/>

  <rect x="52" y="88" width="16" height="2" rx="1" fill="{t['coral']}"/>
  <text x="76" y="93" font-family="{FONT_MONO}" font-size="11" font-weight="600" letter-spacing="1.8" fill="{t['coral']}">FULL-STACK &amp; APPLIED AI BUILDER</text>

  <text x="50" y="160" font-family="{FONT_SANS}" font-size="60" font-weight="750" letter-spacing="-2.1" fill="{t['ink']}">{esc(profile['name'])}</text>
  <text x="52" y="198" font-family="{FONT_SANS}" font-size="19" font-weight="400" letter-spacing="-0.2" fill="{t['ink_soft']}">{esc(profile['tagline'])}</text>

  <rect x="52" y="232" width="336" height="38" rx="19" fill="{t['surface_2']}" stroke="{t['border_hi']}" stroke-width="1"/>
  {''.join(role_markup)}

  <line x1="52" y1="304" x2="616" y2="304" stroke="{t['border']}" stroke-width="1"/>
  {''.join(metrics_svg)}

  <g class="orbit">
    <ellipse cx="876" cy="222" rx="184" ry="118" fill="none" stroke="{t['border_hi']}" stroke-width="1" stroke-dasharray="4 7"/>
    <ellipse cx="876" cy="222" rx="142" ry="86" fill="none" stroke="{t['border']}" stroke-width="1"/>
  </g>
  <path d="M686 74 h14 M686 74 v14 M1066 74 h-14 M1066 74 v14 M686 364 h14 M686 364 v-14 M1066 364 h-14 M1066 364 v-14" fill="none" stroke="{t['ink_dim']}" stroke-width="1.2" opacity="0.6"/>
  <text x="700" y="88" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1" fill="{t['ink_dim']}">ARCH_MAP // 2026</text>
  <text x="1052" y="360" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1" fill="{t['ink_dim']}">BUILD_LOG : ACTIVE</text>

  <polygon points="876,246 986,296 876,340 766,296" fill="{t['shadow']}" opacity="{0.36 if theme_name == 'dark' else 0.28}"/>

  <line x1="876" y1="100" x2="876" y2="306" stroke="{t['mint']}" stroke-width="1.2" opacity="0.28"/>
  <line x1="816" y1="134" x2="816" y2="286" stroke="{t['indigo']}" stroke-width="1.1" class="trace-slow" opacity="0.5"/>
  <line x1="936" y1="134" x2="936" y2="286" stroke="{t['coral']}" stroke-width="1.1" class="trace" opacity="0.65"/>

  <g class="float-a">
    {iso_plane(c_x, 266, 116, 50, 15, *p_bot, t['coral'])}
    <path d="M826 258 L868 239 M846 269 L892 248 M868 279 L916 257" stroke="{t['coral']}" stroke-width="2" stroke-linecap="round" opacity="0.5"/>
    <circle cx="802" cy="266" r="3" fill="{t['coral']}"/>
    <line x1="992" y1="266" x2="1018" y2="266" stroke="{t['coral']}" stroke-width="1"/>
    <text x="1024" y="263" font-family="{FONT_MONO}" font-size="9" font-weight="700" letter-spacing="0.8" fill="{t['coral']}">01</text>
    <text x="1024" y="275" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{t['ink_soft']}">Web</text>
  </g>

  <g class="float-b">
    {iso_plane(c_x, 202, 116, 50, 15, *p_mid, t['mint'])}
    <path d="M830 202 L876 180 L924 200 L876 222 Z" fill="none" stroke="{t['mint']}" stroke-width="1.1" opacity="0.45"/>
    <path d="M830 202 L924 200 M876 180 L876 222" stroke="{t['mint']}" stroke-width="1" opacity="0.35"/>
    <circle cx="830" cy="202" r="3.5" fill="{t['mint']}"/>
    <circle cx="876" cy="180" r="3.5" fill="{t['mint']}"/>
    <circle cx="924" cy="200" r="3.5" fill="{t['mint']}"/>
    <circle cx="876" cy="222" r="3.5" fill="{t['mint']}"/>
    <circle cx="876" cy="201" r="5" fill="{t['mint']}" class="pulse"/>
    <line x1="760" y1="202" x2="736" y2="202" stroke="{t['mint']}" stroke-width="1"/>
    <text x="730" y="199" text-anchor="end" font-family="{FONT_MONO}" font-size="9" font-weight="700" letter-spacing="0.8" fill="{t['mint']}">02</text>
    <text x="730" y="211" text-anchor="end" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{t['ink_soft']}">AI</text>
  </g>

  <g class="float-c">
    {iso_plane(c_x, 138, 116, 50, 15, *p_top, t['indigo'])}
    <polygon points="876,97 902,109 876,121 850,109" fill="{t['indigo']}" fill-opacity="0.22" stroke="{t['indigo']}" stroke-width="1.3"/>
    <polygon points="850,109 876,121 876,146 850,134" fill="{t['indigo']}" fill-opacity="0.14" stroke="{t['indigo']}" stroke-width="1.2"/>
    <polygon points="876,121 902,109 902,134 876,146" fill="{t['indigo']}" fill-opacity="0.32" stroke="{t['indigo']}" stroke-width="1.2"/>
    <circle cx="876" cy="121" r="2.6" fill="{t['ink']}"/>
    <line x1="992" y1="138" x2="1018" y2="138" stroke="{t['indigo']}" stroke-width="1"/>
    <text x="1024" y="135" font-family="{FONT_MONO}" font-size="9" font-weight="700" letter-spacing="0.8" fill="{t['indigo']}">03</text>
    <text x="1024" y="147" font-family="{FONT_SANS}" font-size="11" font-weight="600" fill="{t['ink_soft']}">3D</text>
  </g>

  <rect x="0" y="0" width="1120" height="390" filter="url(#hero-grain)" opacity="0.8"/>
</g>
<rect x="1" y="1" width="1118" height="388" rx="18" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>'''


# ---------------------------------------------------------------------------
# 2. QUICK-NAV DOCK PILLS (130 x 34 each — 6 across in a single clean row)
# ---------------------------------------------------------------------------
def build_nav_pills(theme_name: str) -> dict[str, str]:
    t = THEMES[theme_name]
    specs = [
        ("nav-saras", "SARAS AI", t["indigo"]),
        ("nav-optima", "OPTIMA AI", t["amber"]),
        ("nav-locentra", "LOCENTRA", t["mint"]),
        ("nav-studymate", "STUDYMATE", t["coral"]),
        ("nav-linkedin", "LINKEDIN", t["indigo"]),
        ("nav-email", "EMAIL", t["mint"]),
    ]
    out: dict[str, str] = {}
    for idx, (key, label, col) in enumerate(specs):
        delay = idx * 0.45
        out[key] = f'''<svg xmlns="http://www.w3.org/2000/svg" width="130" height="34" viewBox="0 0 130 34" role="img" aria-label="{label}">
<defs>
  <clipPath id="{key}-c"><rect x="1" y="1" width="128" height="32" rx="16"/></clipPath>
  <linearGradient id="{key}-s" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{col}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{col}" stop-opacity="0.22"/>
    <stop offset="100%" stop-color="{col}" stop-opacity="0"/>
  </linearGradient>
  <style>
    .dot {{ animation: dp 2.8s ease-in-out infinite; animation-delay: {delay:.2f}s; }}
    .sheen {{ animation: sh 6.5s ease-in-out infinite; animation-delay: {delay:.2f}s; }}
    @keyframes dp {{ 0%,100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    @keyframes sh {{ 0% {{ transform: translateX(-140px); }} 45%,100% {{ transform: translateX(160px); }} }}
  </style>
</defs>
<g clip-path="url(#{key}-c)">
  <rect x="1" y="1" width="128" height="32" rx="16" fill="{t['surface']}"/>
  <rect class="sheen" x="0" y="0" width="90" height="34" fill="url(#{key}-s)"/>
</g>
<rect x="1" y="1" width="128" height="32" rx="16" fill="none" stroke="{t['border_hi']}" stroke-width="1"/>
<circle class="dot" cx="20" cy="17" r="3" fill="{col}"/>
<text x="31" y="20.8" font-family="{FONT_MONO}" font-size="10.2" font-weight="650" letter-spacing="0.8" fill="{t['ink_soft']}">{esc(label)}</text>
<text x="115" y="20.8" text-anchor="end" font-family="{FONT_MONO}" font-size="10" fill="{t['ink_dim']}">↗</text>
</svg>'''
    return out


# ---------------------------------------------------------------------------
# 3. SECTION HEADER STRIPS (1120 x 42)
# ---------------------------------------------------------------------------
def build_section_headers(theme_name: str) -> dict[str, str]:
    t = THEMES[theme_name]
    sections = [
        ("sec-flagship", "01", "FLAGSHIP BUILDS", "4 live apps", t["indigo"]),
        ("sec-more", "02", "MORE NOTABLE WORK", "6 selected projects", t["coral"]),
        ("sec-telemetry", "03", "ACTIVITY & LANGUAGE", "auto-refreshed", t["mint"]),
        ("sec-stack", "04", "TOOLKIT BLUEPRINT", "core stack", t["amber"]),
        ("sec-connect", "05", "CONNECT", "open to collaborate", t["mint"]),
    ]
    out: dict[str, str] = {}
    for key, num, title, meta, col in sections:
        out[key] = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="42" viewBox="0 0 1120 42" role="img" aria-label="{esc(title)}">
<rect x="0" y="15" width="3" height="14" rx="1.5" fill="{col}"/>
<text x="14" y="26" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" letter-spacing="1.6" fill="{col}">{num}</text>
<text x="38" y="26" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" letter-spacing="1.8" fill="{t['ink']}">{esc(title)}</text>
<line x1="{len(title)*11 + 56}" y1="22" x2="{1096 - len(meta)*7.3 - 14:.1f}" y2="22" stroke="{t['border']}" stroke-width="1"/>
<text x="1116" y="26" text-anchor="end" font-family="{FONT_MONO}" font-size="10.2" letter-spacing="0.9" fill="{t['ink_dim']}">{esc(meta.upper())}</text>
</svg>'''
    return out


# ---------------------------------------------------------------------------
# 4. MODERN DEVELOPER ID PASS + "WHAT I BUILD" (1120 x 326)
# ---------------------------------------------------------------------------
def build_terminal_svg(profile: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    is_dark = theme_name == "dark"

    # 2x2 plain-English info tiles (zero CLI jargon, instant 1-second scan)
    info_tiles = [
        (28, 158, "EDUCATION", "MIT AOE, Pune", "B.Tech CSE (AI & ML) · '29", t["mint"], t["mint_soft"],
         '<path d="M12 7 L21 11.5 L12 16 L3 11.5 Z" fill="none" stroke="{c}" stroke-width="1.5" stroke-linejoin="round"/>'
         '<path d="M6.5 13.4 v3.4 c0 1.4 2.5 2.4 5.5 2.4 s5.5 -1 5.5 -2.4 v-3.4" fill="none" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/>'),
        (312, 158, "INTERNSHIP", "IIT Ropar", "Vicharanashala Lab · AI & OSS", t["indigo"], t["indigo_soft"],
         '<rect x="4.5" y="8.5" width="15" height="10.5" rx="2" fill="none" stroke="{c}" stroke-width="1.5"/>'
         '<path d="M9 8.5 v-1.8 a1.2 1.2 0 0 1 1.2 -1.2 h3.6 a1.2 1.2 0 0 1 1.2 1.2 v1.8 M4.5 13 h15" fill="none" stroke="{c}" stroke-width="1.3"/>'),
        (28, 224, "BASED IN", "Pune, India", "Maharashtra · IST (UTC+5:30)", t["coral"], t["coral_soft"],
         '<path d="M12 20 s-5.5 -4.8 -5.5 -9.1 a5.5 5.5 0 0 1 11 0 c0 4.3 -5.5 9.1 -5.5 9.1 z" fill="none" stroke="{c}" stroke-width="1.5" stroke-linejoin="round"/>'
         '<circle cx="12" cy="10.8" r="2" fill="{c}"/>'),
        (312, 224, "HIGHLIGHTS", "Saras · Optima", "Locentra · StudyMate (Live)", t["amber"], t["amber_soft"],
         '<polygon points="13,4.5 6.5,13 11.5,13 10.5,19.5 17.5,10.8 12.4,10.8" fill="none" stroke="{c}" stroke-width="1.5" stroke-linejoin="round"/>'),
    ]
    tiles_svg = []
    for tx, ty, lbl, val, sub, accent, soft, icon in info_tiles:
        tiles_svg.append(
            f'<g>'
            f'<rect x="{tx}" y="{ty}" width="268" height="56" rx="11" fill="{t["surface_2"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<rect x="{tx+12}" y="{ty+12}" width="32" height="32" rx="9" fill="{soft}"/>'
            f'<g transform="translate({tx+16}, {ty+16})">{icon.format(c=accent)}</g>'
            f'<text x="{tx+54}" y="{ty+20}" font-family="{FONT_MONO}" font-size="8.6" font-weight="700" letter-spacing="1.2" fill="{accent}">{esc(lbl)}</text>'
            f'<text x="{tx+54}" y="{ty+35.5}" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t["ink"]}">{esc(val)}</text>'
            f'<text x="{tx+54}" y="{ty+49}" font-family="{FONT_SANS}" font-size="10.5" fill="{t["ink_muted"]}">{esc(sub)}</text>'
            f'</g>'
        )

    # Crisp decorative barcode bars along bottom pass strip
    widths = [2, 1, 3, 1, 1, 2, 1, 2, 3, 1, 2, 1, 1, 3, 1, 2, 1, 2, 2, 1, 3, 1, 1, 2, 2, 1, 3, 1, 2, 1, 1, 3, 2, 1, 2, 1]
    bx = 28
    barcode_svg = []
    for i, bw in enumerate(widths):
        if i % 2 == 0:
            barcode_svg.append(f'<rect x="{bx}" y="294" width="{bw * 1.4:.1f}" height="15" rx="0.5" fill="{t["ink_dim"]}" opacity="0.72"/>')
        bx += bw * 1.4 + 2.3

    tracks = [
        ("01", "AI & Smart Apps", "Study tools, chatbots & LLM pipelines", "RAG · Groq · Gemini · FastAPI", t["mint"], t["mint_soft"], "t0",
         '<circle cx="677" cy="96" r="3" fill="{c}"/>'
         '<circle cx="669" cy="108" r="2.3" fill="{c}" opacity="0.75"/>'
         '<circle cx="685" cy="108" r="2.3" fill="{c}" opacity="0.75"/>'
         '<path d="M677 99 L669 106 M677 99 L685 106 M671.5 108 H682.5" stroke="{c}" stroke-width="1.2"/>'),
        ("02", "Web Products", "Full-stack apps shipped live to users", "Next.js · React 19 · TypeScript · SQL", t["coral"], t["coral_soft"], "t1",
         '<rect x="668" y="179" width="18" height="14" rx="2.5" fill="none" stroke="{c}" stroke-width="1.5"/>'
         '<path d="M673 197 h8 M677 193 v4" stroke="{c}" stroke-width="1.5" stroke-linecap="round"/>'),
        ("03", "3D & Game Dev", "Simulations & interactive browser 3D", "Three.js · WebGL · Godot 4 · NumPy", t["indigo"], t["indigo_soft"], "t2",
         '<polygon points="677,264 686,269 677,274 668,269" fill="none" stroke="{c}" stroke-width="1.35"/>'
         '<polygon points="668,269 677,274 677,284 668,279" fill="none" stroke="{c}" stroke-width="1.35"/>'
         '<polygon points="677,274 686,269 686,279 677,284" fill="{c}" fill-opacity="0.22" stroke="{c}" stroke-width="1.35"/>'),
    ]
    tracks_svg = []
    ty = 64
    for num, title, desc, stack, col, soft, cls, icon in tracks:
        tracks_svg.append(
            f'<g class="track {cls}">'
            f'<rect x="646" y="{ty}" width="454" height="76" rx="12" fill="{t["surface_2"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<rect x="646" y="{ty+16}" width="3.5" height="44" rx="1.75" fill="{col}"/>'
            f'<rect x="660" y="{ty+21}" width="34" height="34" rx="9" fill="{soft}"/>'
            f'{icon.format(c=col)}'
            f'<text x="706" y="{ty+26}" font-family="{FONT_SANS}" font-size="14.5" font-weight="720" fill="{t["ink"]}">{esc(title)}</text>'
            f'<text x="706" y="{ty+44.5}" font-family="{FONT_SANS}" font-size="11.6" fill="{t["ink_soft"]}">{esc(desc)}</text>'
            f'<text x="706" y="{ty+62.5}" font-family="{FONT_MONO}" font-size="9.8" fill="{t["ink_dim"]}">{esc(stack)}</text>'
            f'<text x="1084" y="{ty+27}" text-anchor="end" font-family="{FONT_MONO}" font-size="10.8" font-weight="700" fill="{col}" opacity="0.9">{num}</text>'
            f'<circle class="tdot {cls}-d" cx="1080" cy="{ty+57}" r="3" fill="{col}"/>'
            f'</g>'
        )
        ty += 86

    av_g1 = "#133B3A" if is_dark else "#D9F0EC"
    av_g2 = "#23254D" if is_dark else "#E3E5FC"
    sheen_op = "0.14" if is_dark else "0.42"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="326" viewBox="0 0 1120 326" role="img" aria-labelledby="id-title id-desc">
<title id="id-title">Kunal Badgujar — Developer ID Card and Focus Areas</title>
<desc id="id-desc">Modern developer studio pass showing education at MIT AOE Pune, internship at IIT Ropar, location in Pune, featured projects, and three focus areas.</desc>
<defs>
  <clipPath id="pass-clip"><rect x="1" y="1" width="606" height="324" rx="18"/></clipPath>
  <clipPath id="av-clip"><rect x="28" y="68" width="74" height="74" rx="16"/></clipPath>
  <linearGradient id="pass-top" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{t['mint']}"/>
    <stop offset="50%" stop-color="{t['indigo']}"/>
    <stop offset="100%" stop-color="{t['coral']}"/>
  </linearGradient>
  <linearGradient id="av-bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{av_g1}"/>
    <stop offset="100%" stop-color="{av_g2}"/>
  </linearGradient>
  <linearGradient id="holo" x1="0" y1="0" x2="1" y2="0.4">
    <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
    <stop offset="45%" stop-color="{t['mint']}" stop-opacity="{sheen_op}"/>
    <stop offset="55%" stop-color="{t['indigo']}" stop-opacity="{sheen_op}"/>
    <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
  </linearGradient>
  <style>
    .pulse {{ animation: pulse 2.4s ease-in-out infinite; }}
    .holo-sweep {{ animation: sweep 7.5s ease-in-out infinite; }}
    .av-sheen {{ animation: avs 5s ease-in-out infinite; }}
    .tdot {{ animation: pulse 3s ease-in-out infinite; }}
    .t1-d {{ animation-delay: 1s; }}
    .t2-d {{ animation-delay: 2s; }}
    @keyframes pulse {{ 0%,100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    @keyframes sweep {{ 0% {{ transform: translateX(-320px) skewX(-18deg); }} 42%,100% {{ transform: translateX(740px) skewX(-18deg); }} }}
    @keyframes avs {{ 0% {{ transform: translateX(-90px) skewX(-20deg); }} 48%,100% {{ transform: translateX(120px) skewX(-20deg); }} }}
  </style>
</defs>

<!-- LEFT CARD: Modern Developer ID Pass -->
<g clip-path="url(#pass-clip)">
  <rect x="0" y="0" width="608" height="326" fill="{t['surface']}"/>
  <rect x="0" y="0" width="608" height="3" fill="url(#pass-top)"/>

  <!-- Lanyard cutout slot -->
  <rect x="278" y="13" width="52" height="9" rx="4.5" fill="{t['bg']}" stroke="{t['border_hi']}" stroke-width="1"/>

  <!-- Top pass header -->
  <text x="28" y="42" font-family="{FONT_MONO}" font-size="10.2" font-weight="700" letter-spacing="1.6" fill="{t['ink_muted']}">DEVELOPER ID  ·  <tspan fill="{t['ink_dim']}">2025–2029</tspan></text>
  <rect x="444" y="25" width="136" height="24" rx="12" fill="{t['mint_soft']}" stroke="{t['mint']}" stroke-opacity="0.5" stroke-width="1"/>
  <circle cx="458" cy="37" r="3.2" fill="{t['mint']}" class="pulse"/>
  <text x="468" y="40.5" font-family="{FONT_MONO}" font-size="9.4" font-weight="700" letter-spacing="0.8" fill="{t['mint']}">OPEN TO COLLAB</text>
  <line x1="28" y1="56" x2="580" y2="56" stroke="{t['border']}" stroke-width="1"/>

  <!-- Holographic Avatar Emblem -->
  <g clip-path="url(#av-clip)">
    <rect x="28" y="68" width="74" height="74" rx="16" fill="url(#av-bg)"/>
    <rect class="av-sheen" x="28" y="60" width="38" height="92" fill="url(#holo)"/>
  </g>
  <rect x="28" y="68" width="74" height="74" rx="16" fill="none" stroke="{t['mint']}" stroke-opacity="0.55" stroke-width="1.3"/>
  <text x="65" y="114" text-anchor="middle" font-family="{FONT_SANS}" font-size="27" font-weight="800" letter-spacing="-1.2" fill="{t['ink']}">KB</text>
  <circle cx="96" cy="136" r="7" fill="{t['surface']}"/>
  <circle cx="96" cy="136" r="4.5" fill="{t['mint']}" class="pulse"/>

  <!-- Identity Title Block -->
  <text x="120" y="94" font-family="{FONT_SANS}" font-size="24" font-weight="760" letter-spacing="-0.6" fill="{t['ink']}">{esc(profile['name'])}</text>
  <text x="120" y="116" font-family="{FONT_SANS}" font-size="13.2" font-weight="500" fill="{t['ink_soft']}">CS &amp; AI/ML Student · Full-Stack App Builder</text>
  <rect x="120" y="126" width="138" height="20" rx="6" fill="{t['surface_2']}" stroke="{t['border']}" stroke-width="0.9"/>
  <text x="129" y="139.5" font-family="{FONT_MONO}" font-size="9.8" fill="{t['ink_muted']}">@{esc(profile['username'])}</text>

  <!-- 2x2 Plain-English Info Cards -->
  {''.join(tiles_svg)}

  <!-- Tear-line + Barcode footer -->
  <line x1="28" y1="286" x2="580" y2="286" stroke="{t['border']}" stroke-width="1" stroke-dasharray="4 4"/>
  {''.join(barcode_svg)}
  <text x="412" y="305" text-anchor="end" font-family="{FONT_MONO}" font-size="9.2" letter-spacing="0.9" fill="{t['ink_dim']}">PASS ID · KB-04-2029</text>
  <rect x="430" y="293" width="150" height="19" rx="9.5" fill="{t['surface_2']}" stroke="{t['border']}" stroke-width="0.9"/>
  <circle cx="443" cy="302.5" r="2.6" fill="{t['mint']}"/>
  <text x="453" y="305.8" font-family="{FONT_MONO}" font-size="8.8" font-weight="700" letter-spacing="0.8" fill="{t['ink_soft']}">PUNE · INDIA · 2026</text>

  <!-- Holographic badge sheen sweep -->
  <rect class="holo-sweep" x="0" y="0" width="180" height="326" fill="url(#holo)"/>
</g>
<rect x="1" y="1" width="606" height="324" rx="18" fill="none" stroke="{t['border_hi']}" stroke-width="1.2"/>

<!-- RIGHT CARD: What I Build (3 Friendly Focus Areas) -->
<rect x="627" y="1" width="492" height="324" rx="18" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1.2"/>
<text x="646" y="38" font-family="{FONT_MONO}" font-size="10.8" font-weight="700" letter-spacing="1.5" fill="{t['ink_muted']}">WHAT I BUILD</text>
<text x="1100" y="38" text-anchor="end" font-family="{FONT_MONO}" font-size="10" letter-spacing="0.8" fill="{t['ink_dim']}">3 FOCUS AREAS</text>
<line x1="646" y1="50" x2="1100" y2="50" stroke="{t['border']}" stroke-width="1"/>
{''.join(tracks_svg)}
</svg>'''


# ---------------------------------------------------------------------------
# 5. FLAGSHIP BENTO CARDS (548 x 240) + ACTION MINI-PILLS (266 x 34)
# ---------------------------------------------------------------------------
def card_shell(t: dict, eyebrow: str, badge: str, title: str, sub: str, detail: str, chips: list[str], accent: str, accent_soft: str, metric: str, art_svg: str, cid: str, css: str = "") -> str:
    chip_svg = []
    cx = 28
    for ch in chips:
        cw = max(46, len(ch) * 7.1 + 18)
        chip_svg.append(
            f'<rect x="{cx:.1f}" y="192" width="{cw:.1f}" height="24" rx="6" fill="{t["surface_2"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<text x="{cx + cw/2:.1f}" y="207.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.2" fill="{t["ink_soft"]}">{esc(ch)}</text>'
        )
        cx += cw + 8

    bw = max(46, len(badge) * 6.8 + 16)
    lines = detail.split("|")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="548" height="240" viewBox="0 0 548 240" role="img" aria-labelledby="{cid}-t">
<title id="{cid}-t">{esc(title)} — {esc(sub)}</title>
<defs>
  <clipPath id="{cid}-clip"><rect x="1" y="1" width="546" height="238" rx="16"/></clipPath>
  <radialGradient id="{cid}-glow" cx="85%" cy="48%" r="45%">
    <stop offset="0%" stop-color="{accent}" stop-opacity="0.18"/>
    <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="{cid}-sheen" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{accent}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{accent}" stop-opacity="0.9"/>
    <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
  </linearGradient>
  <style>.beam {{ animation: beam 5.5s ease-in-out infinite; }} @keyframes beam {{ 0% {{ transform: translateX(-220px); }} 60%,100% {{ transform: translateX(620px); }} }} .arrow {{ animation: arr 2.6s ease-in-out infinite; }} @keyframes arr {{ 0%,100% {{ transform: translateX(0px); }} 50% {{ transform: translateX(4px); }} }} {css}</style>
</defs>
<g clip-path="url(#{cid}-clip)">
  <rect x="0" y="0" width="548" height="240" fill="{t['surface']}"/>
  <rect x="0" y="0" width="548" height="240" fill="url(#{cid}-glow)"/>
  <rect x="0" y="0" width="548" height="3" fill="{accent}" opacity="0.35"/>
  <rect class="beam" x="0" y="0" width="190" height="3.2" fill="url(#{cid}-sheen)"/>

  <text x="28" y="34" font-family="{FONT_MONO}" font-size="10" font-weight="600" letter-spacing="1.2" fill="{accent}">{esc(eyebrow)}</text>
  <text x="{520 - bw - 10:.1f}" y="34" text-anchor="end" font-family="{FONT_MONO}" font-size="10.2" font-weight="600" fill="{t['ink_muted']}">{esc(metric)}</text>
  <rect x="{520 - bw:.1f}" y="19" width="{bw:.1f}" height="21" rx="10.5" fill="{accent_soft}" stroke="{accent}" stroke-opacity="0.45" stroke-width="1"/>
  <text x="{520 - bw/2:.1f}" y="33" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.6" font-weight="700" fill="{accent}">{esc(badge)}</text>

  {art_svg}

  <text x="28" y="90" font-family="{FONT_SANS}" font-size="29" font-weight="760" letter-spacing="-0.8" fill="{t['ink']}">{esc(title)}</text>
  <text x="28" y="118" font-family="{FONT_SANS}" font-size="14" font-weight="550" fill="{t['ink_soft']}">{esc(sub)}</text>
  <text x="28" y="142" font-family="{FONT_SANS}" font-size="12.2" fill="{t['ink_muted']}">{esc(lines[0].strip())}</text>
  <text x="28" y="160" font-family="{FONT_SANS}" font-size="12.2" fill="{t['ink_muted']}">{esc(lines[1].strip() if len(lines) > 1 else '')}</text>
  <text class="arrow" x="520" y="208" text-anchor="end" font-family="{FONT_MONO}" font-size="10.6" font-weight="600" fill="{accent}">OPEN →</text>
  {''.join(chip_svg)}
</g>
<rect x="1" y="1" width="546" height="238" rx="16" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>'''


def build_flagship_cards(profile: dict, theme_name: str) -> dict[str, str]:
    t = THEMES[theme_name]
    fl = profile["flagships"]
    out: dict[str, str] = {}

    # 1. Saras AI — lecture player + checkpoint dots
    sa = fl["sarasai"]
    sa_art = f'''
    <g transform="translate(348, 68)">
      <rect x="8" y="8" width="160" height="104" rx="11" fill="{t['bg']}" stroke="{t['border_hi']}" stroke-width="1.2"/>
      <rect x="18" y="18" width="140" height="56" rx="7" fill="{t['indigo_soft']}" stroke="{t['indigo']}" stroke-opacity="0.4" stroke-width="1"/>
      <polygon points="82,36 82,56 100,46" fill="{t['indigo']}"/>
      <line x1="22" y1="88" x2="154" y2="88" stroke="{t['border_hi']}" stroke-width="3" stroke-linecap="round"/>
      <line x1="22" y1="88" x2="108" y2="88" stroke="{t['indigo']}" stroke-width="3" stroke-linecap="round"/>
      <circle cx="52" cy="88" r="4.5" fill="{t['mint']}"/>
      <circle cx="88" cy="88" r="4.5" fill="{t['coral']}" class="dotpulse"/>
      <circle cx="128" cy="88" r="4" fill="{t['surface_3']}" stroke="{t['border_hi']}" stroke-width="1.2"/>
      <text x="22" y="104" font-family="{FONT_MONO}" font-size="8.4" fill="{t['ink_dim']}">34 CH · 68 QUIZZES</text>
    </g>'''
    out["card-saras"] = card_shell(
        t, sa["eyebrow"], sa["badge"], sa["title"], sa["subtitle"], sa["detail"],
        sa["chips"], t["indigo"], t["indigo_soft"], sa["metric"], sa_art, "c-sa",
        ".dotpulse { animation: dp 2.2s ease-in-out infinite; } @keyframes dp { 0%,100% { r: 4.5; opacity: 1; } 50% { r: 6.2; opacity: 0.55; } }",
    )

    # 2. Optima AI — code diff + animated benchmark bar
    op = fl["SML-Code-Optimiser"]
    op_art = f'''
    <g transform="translate(348, 68)">
      <rect x="8" y="8" width="160" height="104" rx="11" fill="{t['bg']}" stroke="{t['border_hi']}" stroke-width="1.2"/>
      <rect x="20" y="21" width="110" height="5" rx="2.5" fill="{t['coral']}" opacity="0.55"/>
      <rect x="20" y="32" width="132" height="5" rx="2.5" fill="{t['coral']}" opacity="0.4"/>
      <rect x="20" y="43" width="88" height="5" rx="2.5" fill="{t['coral']}" opacity="0.32"/>
      <line x1="20" y1="57" x2="156" y2="57" stroke="{t['border']}" stroke-width="1" stroke-dasharray="3 3"/>
      <rect x="20" y="67" width="76" height="5" rx="2.5" fill="{t['mint']}" opacity="0.9"/>
      <rect x="20" y="78" width="52" height="5" rx="2.5" fill="{t['mint']}" opacity="0.72"/>
      <rect x="20" y="94" width="136" height="7" rx="3.5" fill="{t['surface_2']}"/>
      <rect x="20" y="94" width="96" height="7" rx="3.5" fill="{t['amber']}" class="bench"/>
    </g>'''
    out["card-optima"] = card_shell(
        t, op["eyebrow"], op["badge"], op["title"], op["subtitle"], op["detail"],
        op["chips"], t["amber"], t["amber_soft"], op["metric"], op_art, "c-op",
        ".bench { animation: bench 3.2s ease-in-out infinite; } @keyframes bench { 0%,100% { width: 58px; } 50% { width: 122px; } }",
    )

    # 3. Locentra — animated indoor localization anchor grid & radar pulse
    lo = fl["Locentra"]
    lo_art = f'''
    <g transform="translate(348, 68)">
      <rect x="8" y="8" width="160" height="104" rx="11" fill="{t['bg']}" stroke="{t['border_hi']}" stroke-width="1.2"/>
      <path d="M40 18 V102 M72 18 V102 M104 18 V102 M136 18 V102 M18 40 H158 M18 66 H158 M18 92 H158" stroke="{t['grid']}" stroke-width="1"/>
      <circle cx="92" cy="58" r="18" fill="none" stroke="{t['mint']}" stroke-opacity="0.45" stroke-width="1.1" class="ring"/>
      <circle cx="92" cy="58" r="34" fill="none" stroke="{t['mint']}" stroke-opacity="0.22" stroke-width="1" stroke-dasharray="3 4"/>
      <line x1="34" y1="30" x2="92" y2="58" stroke="{t['mint']}" stroke-width="0.9" stroke-dasharray="2 3" opacity="0.6"/>
      <line x1="142" y1="34" x2="92" y2="58" stroke="{t['indigo']}" stroke-width="0.9" stroke-dasharray="2 3" opacity="0.6"/>
      <line x1="48" y1="90" x2="92" y2="58" stroke="{t['coral']}" stroke-width="0.9" stroke-dasharray="2 3" opacity="0.6"/>
      <circle cx="34" cy="30" r="3.5" fill="{t['mint']}"/>
      <circle cx="142" cy="34" r="3.5" fill="{t['indigo']}"/>
      <circle cx="48" cy="90" r="3.5" fill="{t['coral']}"/>
      <circle cx="92" cy="58" r="4.5" fill="{t['mint']}" class="target"/>
      <circle cx="92" cy="58" r="2" fill="{t['bg']}"/>
    </g>'''
    out["card-locentra"] = card_shell(
        t, lo["eyebrow"], lo["badge"], lo["title"], lo["subtitle"], lo["detail"],
        lo["chips"], t["mint"], t["mint_soft"], lo["metric"], lo_art, "c-lo",
        ".ring { transform-origin: 92px 58px; animation: ringPulse 2.8s ease-in-out infinite; } @keyframes ringPulse { 0%,100% { transform: scale(0.88); opacity: 0.7; } 50% { transform: scale(1.18); opacity: 0.2; } } .target { animation: tPulse 2.2s ease-in-out infinite; } @keyframes tPulse { 0%,100% { opacity: 1; } 50% { opacity: 0.65; } }",
    )

    # 4. StudyMate — stacked study cards + animated mastery bars
    sm = fl["StudyMate"]
    sm_art = f'''
    <g transform="translate(348, 68)">
      <rect x="26" y="18" width="128" height="86" rx="9" fill="{t['surface_3']}" stroke="{t['border_hi']}" stroke-width="1" transform="rotate(-4 90 61)"/>
      <rect x="16" y="12" width="144" height="96" rx="10" fill="{t['bg']}" stroke="{t['coral']}" stroke-opacity="0.7" stroke-width="1.3"/>
      <text x="30" y="34" font-family="{FONT_MONO}" font-size="8.8" font-weight="700" fill="{t['coral']}">MASTERY CHECK</text>
      <circle cx="142" cy="30" r="4" fill="{t['mint']}"/>
      <rect x="30" y="47" width="114" height="6" rx="3" fill="{t['surface_2']}"/>
      <rect x="30" y="47" width="92" height="6" rx="3" fill="{t['mint']}" class="mbar"/>
      <rect x="30" y="62" width="114" height="6" rx="3" fill="{t['surface_2']}"/>
      <rect x="30" y="62" width="68" height="6" rx="3" fill="{t['amber']}"/>
      <rect x="30" y="77" width="114" height="6" rx="3" fill="{t['surface_2']}"/>
      <rect x="30" y="77" width="102" height="6" rx="3" fill="{t['coral']}"/>
      <text x="30" y="97" font-family="{FONT_MONO}" font-size="8.2" fill="{t['ink_dim']}">DETERMINISTIC SCORE</text>
    </g>'''
    out["card-studymate"] = card_shell(
        t, sm["eyebrow"], sm["badge"], sm["title"], sm["subtitle"], sm["detail"],
        sm["chips"], t["coral"], t["coral_soft"], sm["metric"], sm_art, "c-sm",
        ".mbar { animation: mb 3.2s ease-in-out infinite; } @keyframes mb { 0%,100% { width: 72px; } 50% { width: 106px; } }",
    )
    return out


def build_card_actions(theme_name: str) -> dict[str, str]:
    t = THEMES[theme_name]
    out: dict[str, str] = {}
    colors = {
        "saras": t["indigo"],
        "optima": t["amber"],
        "locentra": t["mint"],
        "studymate": t["coral"],
    }
    for idx, (name, accent) in enumerate(colors.items()):
        d = idx * 0.5
        out[f"act-{name}-live"] = f'''<svg xmlns="http://www.w3.org/2000/svg" width="266" height="34" viewBox="0 0 266 34" role="img" aria-label="Live demo">
<defs>
  <clipPath id="al-{name}"><rect x="1" y="1" width="264" height="32" rx="9"/></clipPath>
  <linearGradient id="as-{name}" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{accent}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{accent}" stop-opacity="0.22"/>
    <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
  </linearGradient>
  <style>
    .ld {{ animation: ld 2.4s ease-in-out infinite; animation-delay: {d:.2f}s; }}
    .ls {{ animation: ls 6.4s ease-in-out infinite; animation-delay: {d:.2f}s; }}
    @keyframes ld {{ 0%,100% {{ opacity: 1; }} 50% {{ opacity: 0.3; }} }}
    @keyframes ls {{ 0% {{ transform: translateX(-120px); }} 42%,100% {{ transform: translateX(300px); }} }}
  </style>
</defs>
<g clip-path="url(#al-{name})">
  <rect x="1" y="1" width="264" height="32" rx="9" fill="{t['surface_2']}"/>
  <rect class="ls" x="0" y="0" width="110" height="34" fill="url(#as-{name})"/>
</g>
<rect x="1" y="1" width="264" height="32" rx="9" fill="none" stroke="{accent}" stroke-opacity="0.52" stroke-width="1"/>
<circle class="ld" cx="88" cy="17" r="3" fill="{accent}"/>
<text x="100" y="20.8" font-family="{FONT_MONO}" font-size="10.4" font-weight="700" letter-spacing="1.0" fill="{accent}">LIVE DEMO ↗</text>
</svg>'''
        out[f"act-{name}-src"] = f'''<svg xmlns="http://www.w3.org/2000/svg" width="266" height="34" viewBox="0 0 266 34" role="img" aria-label="Source code">
<rect x="1" y="1" width="264" height="32" rx="9" fill="{t['surface']}" stroke="{t['border_hi']}" stroke-width="1"/>
<text x="133" y="20.8" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.4" font-weight="650" letter-spacing="1.0" fill="{t['ink_soft']}">SOURCE CODE →</text>
</svg>'''
    return out


# ---------------------------------------------------------------------------
# 6. MORE NOTABLE WORK — HORIZONTAL BENTO MINI-CARDS (548 x 120)
# ---------------------------------------------------------------------------
def build_more_cards(theme_name: str) -> dict[str, str]:
    t = THEMES[theme_name]
    specs = [
        ("mini-eirene", "EIRENE", "CARE PLATFORM", "Elderly care & medication management workspace",
         "React 19 · NestJS · PostgreSQL", t["mint"], t["mint_soft"], "",
         '<path d="M24 30 l-6-6 a4 4 0 0 1 5.6-5.6 L24 19.2 l0.4-0.8 a4 4 0 0 1 5.6 5.6 z" fill="none" stroke="{c}" stroke-width="1.6" stroke-linejoin="round"/>'),
        ("mini-netsage", "NetSage AI", "NETWORK AI", "Cisco IOS fault parsing with explainable review",
         "Python · Streamlit · Gemini · Claude", t["indigo"], t["indigo_soft"], "",
         '<circle cx="24" cy="18" r="2.6" fill="{c}"/><circle cx="17" cy="30" r="2.4" fill="{c}"/><circle cx="31" cy="30" r="2.4" fill="{c}"/><path d="M24 20.6 L17 27.6 M24 20.6 L31 27.6 M19.4 30 H28.6" stroke="{c}" stroke-width="1.2"/>'),
        ("mini-glucosaathi", "GlucoSaathi", "HEALTH AI PROTOTYPE", "Indian meal understanding & explainable T1D support",
         "React · FastAPI · IFCT 2017", t["coral"], t["coral_soft"], "",
         '<path d="M16 24 h16 a8 8 0 0 1 -16 0 z" fill="none" stroke="{c}" stroke-width="1.5"/><path d="M20 19 q1 -3 2 0 M26 19 q1 -3 2 0" fill="none" stroke="{c}" stroke-width="1.3" stroke-linecap="round"/>'),
        ("mini-vehicleverse", "VehicleVerse", "3D SIMULATION", "Interactive 3D C++ inheritance simulator",
         "TypeScript · Three.js · WebGL", t["amber"], t["amber_soft"], "LIVE",
         '<path d="M15 27 l2-6 h14 l2 6 z" fill="none" stroke="{c}" stroke-width="1.5" stroke-linejoin="round"/><circle cx="19" cy="28.5" r="2.2" fill="{c}"/><circle cx="29" cy="28.5" r="2.2" fill="{c}"/>'),
        ("mini-holdout", "Holdout", "GAME DEV", "Fast-paced 3D medieval wave survival shooter",
         "Godot 4 · GDScript", t["coral"], t["coral_soft"], "",
         '<circle cx="24" cy="24" r="7.5" fill="none" stroke="{c}" stroke-width="1.5"/><path d="M24 14 v4 M24 30 v4 M14 24 h4 M30 24 h4" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/><circle cx="24" cy="24" r="1.8" fill="{c}"/>'),
        ("mini-portfolio", "Digital Portfolio", "WEBGL / 3D", "3D portfolio with Groq assistant & chess engine",
         "React · Three.js · GSAP · Groq", t["mint"], t["mint_soft"], "",
         '<polygon points="24,15 33,20 24,25 15,20" fill="none" stroke="{c}" stroke-width="1.35"/><polygon points="15,20 24,25 24,33 15,28" fill="none" stroke="{c}" stroke-width="1.35"/><polygon points="24,25 33,20 33,28 24,33" fill="{c}" fill-opacity="0.25" stroke="{c}" stroke-width="1.35"/>'),
    ]
    out: dict[str, str] = {}
    for idx, (key, title, domain, desc, stack, accent, soft, badge, icon) in enumerate(specs):
        delay = idx * 0.65
        badge_svg = ""
        if badge:
            badge_svg = (
                f'<rect x="466" y="18" width="54" height="19" rx="9.5" fill="{soft}" stroke="{accent}" stroke-opacity="0.45" stroke-width="1"/>'
                f'<text x="493" y="30.8" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" font-weight="700" fill="{accent}">{badge}</text>'
            )
        out[key] = f'''<svg xmlns="http://www.w3.org/2000/svg" width="548" height="120" viewBox="0 0 548 120" role="img" aria-label="{esc(title)} — {esc(desc)}">
<defs>
  <style>
    .spine {{ animation: sp 3.8s ease-in-out infinite; animation-delay: {delay:.2f}s; }}
    .go {{ animation: go 2.8s ease-in-out infinite; animation-delay: {delay:.2f}s; }}
    @keyframes sp {{ 0%,100% {{ opacity: 0.95; }} 50% {{ opacity: 0.42; }} }}
    @keyframes go {{ 0%,100% {{ transform: translateX(0px); }} 50% {{ transform: translateX(3px); }} }}
  </style>
</defs>
<rect x="1" y="1" width="546" height="118" rx="14" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1.2"/>
<rect class="spine" x="1" y="22" width="3.5" height="76" rx="1.75" fill="{accent}"/>
<g transform="translate(18, 12)">
  <rect x="6" y="6" width="36" height="36" rx="10" fill="{soft}"/>
  {icon.format(c=accent)}
</g>
<text x="74" y="31" font-family="{FONT_MONO}" font-size="9.5" font-weight="650" letter-spacing="1.2" fill="{accent}">{esc(domain)}</text>
{badge_svg}
<text x="74" y="54" font-family="{FONT_SANS}" font-size="18.5" font-weight="720" letter-spacing="-0.4" fill="{t['ink']}">{esc(title)}</text>
<text x="74" y="76" font-family="{FONT_SANS}" font-size="12.6" fill="{t['ink_muted']}">{esc(desc)}</text>
<text x="74" y="99" font-family="{FONT_MONO}" font-size="10.2" fill="{t['ink_dim']}">{esc(stack)}</text>
<text class="go" x="520" y="99" text-anchor="end" font-family="{FONT_MONO}" font-size="11" font-weight="650" fill="{accent}">REPO →</text>
</svg>'''
    return out


# ---------------------------------------------------------------------------
# 7. ISOMETRIC CONTRIBUTION SKYLINE + LANGUAGE DNA (1120 x 462)
# ---------------------------------------------------------------------------
def build_telemetry_svg(profile: dict, contrib: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    stats = profile["stats"]
    days = contrib.get("days", [])
    max_count = max((d.get("count", 0) for d in days), default=1) or 1

    weeks: list[list[dict | None]] = []
    current_week: list[dict | None] = [None] * 7
    started = False
    for d in days:
        parsed = dt.date.fromisoformat(d["date"])
        row = (parsed.weekday() + 1) % 7
        if started and row == 0:
            weeks.append(current_week)
            current_week = [None] * 7
        started = True
        current_week[row] = d
    if any(x is not None for x in current_week):
        weeks.append(current_week)

    n_cols = len(weeks)
    c_dx, c_dy = 15.8, 2.2
    r_dx, r_dy = -16.5, 9.0
    gap = 0.78

    def proj(col: float, row: float) -> tuple[float, float]:
        return col * c_dx + row * r_dx, col * c_dy + row * r_dy

    corners = [proj(0, 0), proj(n_cols, 0), proj(n_cols, 7), proj(0, 7)]
    min_x = min(p[0] for p in corners)
    max_x = max(p[0] for p in corners)
    min_y = min(p[1] for p in corners)

    ox = (1120 - (max_x - min_x)) / 2 - min_x
    oy = 148 - min_y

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
            tx, ty = proj(ci + 0.5, 7.0)
            if not month_labels or abs(ci - month_labels[-1][0]) >= 3:
                month_labels.append((ci, ox + tx, oy + ty + 20, MONTH_NAMES[pdate.month - 1]))
    month_svg = [
        f'<line x1="{mx:.1f}" y1="{my - 11:.1f}" x2="{mx:.1f}" y2="{my - 16:.1f}" stroke="{t["border_hi"]}" stroke-width="0.9"/>'
        f'<text x="{mx:.1f}" y="{my:.1f}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" fill="{t["ink_dim"]}">{lbl}</text>'
        for _, mx, my, lbl in month_labels
    ]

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
            h = 2.6 if cnt == 0 else 7.0 + (cnt / max_count) ** 0.68 * 70.0
            c0, c1 = ci + margin, ci + 1 - margin
            r0, r1 = ri + margin, ri + 1 - margin
            bx0, by0 = proj(c0, r0)
            bx1, by1 = proj(c1, r0)
            bx2, by2 = proj(c1, r1)
            bx3, by3 = proj(c0, r1)
            b = [(ox + bx0, oy + by0), (ox + bx1, oy + by1), (ox + bx2, oy + by2), (ox + bx3, oy + by3)]
            u = [(x, y - h) for x, y in b]
            top_poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in u)
            left_poly = f"{u[3][0]:.1f},{u[3][1]:.1f} {u[2][0]:.1f},{u[2][1]:.1f} {b[2][0]:.1f},{b[2][1]:.1f} {b[3][0]:.1f},{b[3][1]:.1f}"
            right_poly = f"{u[2][0]:.1f},{u[2][1]:.1f} {u[1][0]:.1f},{u[1][1]:.1f} {b[1][0]:.1f},{b[1][1]:.1f} {b[2][0]:.1f},{b[2][1]:.1f}"
            stroke_c = t["border"] if lvl == 0 else t["bg"]
            sw = "0.35" if lvl == 0 else "0.45"
            towers.append(
                f'<polygon points="{left_poly}" fill="{t[f"sky_{lvl}_left"]}" stroke="{stroke_c}" stroke-width="{sw}" stroke-linejoin="round"/>'
                f'<polygon points="{right_poly}" fill="{t[f"sky_{lvl}_right"]}" stroke="{stroke_c}" stroke-width="{sw}" stroke-linejoin="round"/>'
                f'<polygon points="{top_poly}" fill="{t[f"sky_{lvl}_top"]}" stroke="{stroke_c}" stroke-width="{sw}" stroke-linejoin="round"/>'
            )
            if lvl == 4:
                tcx = (u[0][0] + u[2][0]) / 2
                tcy = (u[0][1] + u[2][1]) / 2
                towers.append(f'<circle cx="{tcx:.1f}" cy="{tcy:.1f}" r="2.2" fill="#FFF3EB" class="beacon"/>')
                if peak_coords is None or cnt > peak_coords[2]:
                    peak_coords = (tcx, tcy, cnt, cell["date"])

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
            f'<line x1="{px:.1f}" y1="{py-2:.1f}" x2="{px:.1f}" y2="{py-24:.1f}" stroke="{t["coral"]}" stroke-width="1.1"/>'
            f'<line x1="{px:.1f}" y1="{py-24:.1f}" x2="{lx:.1f}" y2="{py-24:.1f}" stroke="{t["coral"]}" stroke-width="1.1"/>'
            f'<circle cx="{px:.1f}" cy="{py-24:.1f}" r="2.4" fill="{t["coral"]}"/>'
            f'<text x="{lx + (-5 if anchor == "end" else 5):.1f}" y="{py-20.5:.1f}" text-anchor="{anchor}" '
            f'font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="0.6" fill="{t["coral"]}">{esc(plabel)}</text>'
        )

    lang_colors = [t["indigo"], t["amber"], t["mint"], t["coral"], t["ink_dim"]]
    langs = profile.get("languages", [])
    bar_x, bar_w, bar_y, bar_h = 38.0, 1044.0, 404.0, 10.0
    seg_svg = []
    leg_svg = []
    cur_x = bar_x
    leg_x = bar_x
    for i, item in enumerate(langs):
        pct = float(item["pct"])
        col = lang_colors[i % len(lang_colors)]
        w = max(5.0, bar_w * (pct / 100.0))
        if i == len(langs) - 1:
            w = max(5.0, bar_x + bar_w - cur_x)
        seg_svg.append(f'<rect x="{cur_x:.1f}" y="{bar_y:.1f}" width="{max(1.5, w - 2):.1f}" height="{bar_h:.1f}" fill="{col}"/>')
        cur_x += w
        leg_svg.append(
            f'<circle cx="{leg_x + 4:.1f}" cy="435" r="4" fill="{col}"/>'
            f'<text x="{leg_x + 13:.1f}" y="438.5" font-family="{FONT_MONO}" font-size="10.8" fill="{t["ink_soft"]}">'
            f'{esc(item["name"])} <tspan fill="{t["ink_dim"]}">{pct:.1f}%</tspan></text>'
        )
        leg_x += len(item["name"]) * 6.9 + 74

    span_label = format_month_span(contrib.get("range_start", ""), contrib.get("range_end", ""))
    heat_legend = [f'<text x="958" y="82" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="{t["ink_dim"]}">LESS</text>']
    for i in range(5):
        heat_legend.append(f'<rect x="{968 + i*14}" y="73" width="10" height="10" rx="2" fill="{t[f"sky_{i}_top"]}"/>')
    heat_legend.append(f'<text x="1044" y="82" font-family="{FONT_MONO}" font-size="9.5" fill="{t["ink_dim"]}">MORE</text>')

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
<text x="38" y="34" font-family="{FONT_MONO}" font-size="10.5" font-weight="600" letter-spacing="1.5" fill="{t['mint']}">ACTIVITY SKYLINE  ·  {esc(span_label.upper())}</text>
<text x="38" y="64" font-family="{FONT_SANS}" font-size="25" font-weight="720" letter-spacing="-0.6" fill="{t['ink']}">{stats['contributions_year']:,} <tspan font-weight="400" font-size="20" fill="{t['ink_muted']}">contributions in the last year</tspan></text>

<g transform="translate(768, 22)">
  <rect x="0" y="0" width="96" height="36" rx="8" fill="{t['surface_2']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="48" y="16" text-anchor="middle" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['ink']}">{stats['active_days']}</text>
  <text x="48" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.2" letter-spacing="0.7" fill="{t['ink_dim']}">ACTIVE DAYS</text>
  <rect x="106" y="0" width="96" height="36" rx="8" fill="{t['surface_2']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="154" y="16" text-anchor="middle" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['coral']}">{stats['peak_count']}</text>
  <text x="154" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.2" letter-spacing="0.7" fill="{t['ink_dim']}">PEAK DAY</text>
  <rect x="212" y="0" width="102" height="36" rx="8" fill="{t['surface_2']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="263" y="16" text-anchor="middle" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['mint']}">{stats['longest_streak']}d</text>
  <text x="263" y="29" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.2" letter-spacing="0.7" fill="{t['ink_dim']}">BEST STREAK</text>
</g>
{''.join(heat_legend)}

<polygon points="{bp_drop_l}" fill="{t['shadow']}" opacity="0.55"/>
<polygon points="{bp_drop_r}" fill="{t['shadow']}" opacity="0.35"/>
<polygon points="{bp_pts}" fill="{t['surface_2']}" stroke="{t['border_hi']}" stroke-width="1"/>
{''.join(towers)}
{callout_svg}
{''.join(month_svg)}

<line x1="38" y1="378" x2="1082" y2="378" stroke="{t['border']}" stroke-width="1"/>
<text x="38" y="395" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1.2" fill="{t['ink_dim']}">LANGUAGE DNA</text>
<text x="1082" y="395" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="{t['ink_dim']}">AUTO-REFRESHED VIA GITHUB ACTIONS</text>
<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t['surface_2']}"/>
<g clip-path="url(#bar-clip)">{''.join(seg_svg)}</g>
{''.join(leg_svg)}
</svg>'''


# ---------------------------------------------------------------------------
# 8. TOOLKIT BLUEPRINT (1120 x 176)
# ---------------------------------------------------------------------------
def build_stack_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    cols = [
        ("LANGUAGES", t["coral"], ["TypeScript", "Python", "JavaScript", "C++", "GDScript", "SQL", "HTML / CSS"]),
        ("FRONTEND & 3D", t["mint"], ["React 19", "Next.js", "Vite", "Tailwind CSS", "Three.js", "Godot 4", "GSAP"]),
        ("BACKEND & AI", t["indigo"], ["Node.js", "Express", "NestJS", "FastAPI", "Prisma", "Streamlit", "RAG / LLMs"]),
        ("DATA & CLOUD", t["amber"], ["PostgreSQL", "SQLite", "Supabase", "Firebase", "Docker", "Vercel", "Git"]),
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
        tx = x0 + 26
        ty = 58
        for item in items:
            tw = max(46, len(item) * 6.8 + 15)
            if tx + tw > x0 + 262:
                tx = x0 + 26
                ty += 31
            col_svg.append(
                f'<rect x="{tx:.1f}" y="{ty}" width="{tw:.1f}" height="24" rx="6" fill="{t["surface_2"]}" stroke="{t["border"]}" stroke-width="0.9"/>'
                f'<text x="{tx + tw/2:.1f}" y="{ty + 15.5}" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.1" fill="{t["ink_soft"]}">{esc(item)}</text>'
            )
            tx += tw + 7

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="176" viewBox="0 0 1120 176" role="img" aria-labelledby="stk-t">
<title id="stk-t">Technical toolkit blueprint</title>
<rect x="1" y="1" width="1118" height="174" rx="16" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1.2"/>
{''.join(col_svg)}
</svg>'''


# ---------------------------------------------------------------------------
# 9. CONNECT PILL BUTTONS (168 x 42)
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
        "btn-email": ("EMAIL", t["coral"],
                      '<rect x="2.8" y="5.2" width="18.4" height="13.6" rx="2.5" fill="none" stroke="{c}" stroke-width="1.8"/>'
                      '<path d="M3.5 6.8l8.5 6.4 8.5-6.4" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>'),
        "btn-repos": ("ALL REPOS", t["mint"],
                      '<path d="M4.5 5.5A2.5 2.5 0 0 1 7 3h11.5v15H7a2.5 2.5 0 0 0-2.5 2.5z" fill="none" stroke="{c}" stroke-width="1.7" stroke-linejoin="round"/>'
                      '<path d="M4.5 20.5V5.5M7 18h11.5v3H7a2.5 2.5 0 0 1-2.5-2.5z" fill="none" stroke="{c}" stroke-width="1.7" stroke-linejoin="round"/>'),
    }
    res: dict[str, str] = {}
    for idx, (key, (label, accent, icon)) in enumerate(specs.items()):
        delay = idx * 0.55
        res[key] = f'''<svg xmlns="http://www.w3.org/2000/svg" width="168" height="42" viewBox="0 0 168 42" role="img" aria-label="{label}">
<defs>
  <clipPath id="{key}-c"><rect x="1" y="1" width="166" height="40" rx="10"/></clipPath>
  <linearGradient id="{key}-s" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{accent}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{accent}" stop-opacity="0.22"/>
    <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
  </linearGradient>
  <style>.sh {{ animation: sh 6.2s ease-in-out infinite; animation-delay: {delay:.2f}s; }} @keyframes sh {{ 0% {{ transform: translateX(-120px); }} 42%,100% {{ transform: translateX(200px); }} }}</style>
</defs>
<g clip-path="url(#{key}-c)">
  <rect x="1" y="1" width="166" height="40" rx="10" fill="{t['surface']}"/>
  <rect class="sh" x="0" y="0" width="90" height="42" fill="url(#{key}-s)"/>
</g>
<rect x="1" y="1" width="166" height="40" rx="10" fill="none" stroke="{t['border_hi']}" stroke-width="1.2"/>
<g transform="translate(26, 9)">{icon.format(c=accent)}</g>
<text x="58" y="25.5" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" letter-spacing="1.1" fill="{t['ink']}">{label}</text>
</svg>'''
    return res


# ---------------------------------------------------------------------------
# 10. FOOTER HORIZON (1120 x 114)
# ---------------------------------------------------------------------------
def build_footer_svg(profile: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    waves = []
    for base_y, amp, col, op, sw, cls in [
        (78, 8, t["mint"], 0.30, 1.3, "w1"),
        (86, 10, t["coral"], 0.25, 1.1, "w2"),
        (94, 6, t["indigo"], 0.24, 1.0, "w3"),
    ]:
        pts = [f"{x},{base_y + math.sin(x / 160.0 * math.pi) * amp:.1f}" for x in range(0, 1281, 40)]
        waves.append(f'<path class="{cls}" d="M {" L ".join(pts)}" fill="none" stroke="{col}" stroke-width="{sw}" opacity="{op}"/>')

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
  <text x="560" y="45" text-anchor="middle" font-family="{FONT_SANS}" font-size="16" font-weight="600" letter-spacing="-0.2" fill="{t['ink']}">Build useful software. Keep it clear and explainable.</text>
  <text x="560" y="68" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.2" letter-spacing="1.2" fill="{t['ink_muted']}">{esc(profile['name'].upper())}  ·  PUNE, INDIA  ·  UPDATED {esc(profile['updated_at'])}</text>
</g>
<rect x="1" y="1" width="1118" height="112" rx="16" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>'''


def write_svg(filename: str, content: str) -> None:
    (ASSETS_DIR / filename).write_text(content.strip() + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate dual-theme GitHub profile SVGs.")
    parser.add_argument("--fetch", action="store_true", help="Refresh live GitHub telemetry first.")
    args = parser.parse_args()

    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    contrib = json.loads(CONTRIB_PATH.read_text(encoding="utf-8"))

    if args.fetch:
        profile, contrib = fetch_live_data(profile, contrib)
        PROFILE_PATH.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        CONTRIB_PATH.write_text(json.dumps(contrib, indent=2) + "\n", encoding="utf-8")

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    expected: set[str] = set()
    for theme_name in ("dark", "light"):
        bundles: dict[str, str] = {
            f"hero-{theme_name}.svg": build_hero_svg(profile, theme_name),
            f"terminal-{theme_name}.svg": build_terminal_svg(profile, theme_name),
            f"telemetry-{theme_name}.svg": build_telemetry_svg(profile, contrib, theme_name),
            f"stack-{theme_name}.svg": build_stack_svg(theme_name),
            f"footer-{theme_name}.svg": build_footer_svg(profile, theme_name),
        }
        for group in (
            build_nav_pills(theme_name),
            build_section_headers(theme_name),
            build_flagship_cards(profile, theme_name),
            build_card_actions(theme_name),
            build_more_cards(theme_name),
            build_buttons(theme_name),
        ):
            for k, v in group.items():
                bundles[f"{k}-{theme_name}.svg"] = v

        for fn, svg in bundles.items():
            write_svg(fn, svg)
            expected.add(fn)

    # Remove stale SVGs not in the current design set
    removed = 0
    for existing in ASSETS_DIR.glob("*.svg"):
        if existing.name not in expected:
            existing.unlink()
            removed += 1

    print(f"Generated {len(expected)} SVGs in {ASSETS_DIR} (removed {removed} stale)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
