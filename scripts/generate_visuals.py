#!/usr/bin/env python3
"""
generate_visuals.py — Generates GitHub-safe SVG visualizations from verified data.

Outputs (dark + light pairs):
  assets/activity/living-terrain-{dark,light}.svg  — Real GitHub contribution levels
  assets/activity/growth-rings-{dark,light}.svg    — Real repository language bytes
  assets/activity/signal-ridge-{dark,light}.svg    — Real recent public repo updates

Design principles:
  - Emerald Wilderness — Lime Edition palette ONLY (zero blue/cyan/purple)
  - No fake landscapes, no fabricated numbers
  - Safe XML/HTML escaping on all external strings
  - Preserves last valid asset on invalid input
  - Skips writing unchanged files to avoid unnecessary automated commits
"""
import argparse
import hashlib
import html
import json
import math
import os
import sys
import tempfile


def esc(text, max_len=120):
    s = str(text or "").strip().replace("\n", " ").replace("\r", " ")
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return html.escape(s, quote=True)


def tokens(mode):
    if mode == "dark":
        return {
            "bg": "#10170B",
            "surface": "#151F0E",
            "border": "#2A3E1A",
            "text": "#F0F5E6",
            "muted": "#A9B895",
            "dim": "#74865F",
            "accent": "#C4F83B",
            "accent2": "#80D628",
            "sun": "#E5FF91",
            "grid_bg": "#1B2912",
            "levels": ["#1B2912", "#2F5019", "#4F851F", "#80D628", "#C4F83B"],
            "ring_colors": ["#C4F83B", "#80D628", "#E5FF91", "#9BE02E", "#5EA31C", "#3D6C17"],
        }
    return {
        "bg": "#F0F5E6",
        "surface": "#F4F8EC",
        "border": "#C5D5AA",
        "text": "#10170B",
        "muted": "#3A4F26",
        "dim": "#5B7045",
        "accent": "#3C6E0D",
        "accent2": "#5A9618",
        "sun": "#C4F83B",
        "grid_bg": "#E1EBC9",
        "levels": ["#E1EBC9", "#B4D182", "#84B541", "#548C18", "#2E5B08"],
        "ring_colors": ["#2E5B08", "#4A8014", "#6FA826", "#5E941C", "#3E6B12", "#263B16"],
    }


def write_if_changed(path, content):
    """Write SVG atomically only if content SHA-256 differs from existing file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    new_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if os.path.exists(path):
        old_hash = hashlib.sha256(open(path, "rb").read()).hexdigest()
        if old_hash == new_hash:
            return False
    fd, tmp_path = tempfile.mkstemp(prefix=".svg_", suffix=".svg", dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
    return True


def render_living_terrain(snapshot, mode):
    t = tokens(mode)
    w, h = 1120, 270
    contribs = snapshot.get("contributions") or []
    active_days = sum(1 for d in contribs if int(d.get("level", 0)) > 0)
    peak_days = sum(1 for d in contribs if int(d.get("level", 0)) >= 3)
    date_start = contribs[0]["date"] if contribs else "N/A"
    date_end = contribs[-1]["date"] if contribs else "N/A"

    # Build real contribution matrix (up to 53 weeks x 7 days)
    cells = []
    if contribs:
        recent = contribs[-371:]  # last ~53 weeks
        cols = math.ceil(len(recent) / 7)
        cell_s = 11.2
        gap = 2.6
        ox = 352
        oy = 78
        for idx, day in enumerate(recent):
            c = idx // 7
            r = idx % 7
            lvl = max(0, min(4, int(day.get("level", 0))))
            x = ox + c * (cell_s + gap)
            y = oy + r * (cell_s + gap)
            d_label = esc(day.get("date", ""))
            cells.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell_s}" height="{cell_s}" rx="2.5" '
                f'fill="{t["levels"][lvl]}"><title>{d_label}: level {lvl}/4</title></rect>'
            )
        # Subtle weekly peak bar elevation underneath the calendar (genuine level sums per week)
        bar_base = 224
        for c in range(cols):
            wk = recent[c * 7 : (c + 1) * 7]
            score = sum(int(d.get("level", 0)) for d in wk)
            bh = 2.5 if score == 0 else min(34.0, 4.0 + score * 2.1)
            x = ox + c * (cell_s + gap)
            bcol = t["levels"][0] if score == 0 else (t["levels"][4] if score >= 8 else (t["levels"][3] if score >= 4 else t["levels"][2]))
            cells.append(
                f'<rect x="{x:.1f}" y="{bar_base - bh:.1f}" width="{cell_s}" height="{bh:.1f}" rx="2" fill="{bcol}" opacity="0.92"/>'
            )
    else:
        cells.append(
            f'<text x="720" y="146" text-anchor="middle" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" '
            f'font-size="12" fill="{t["muted"]}">No contribution calendar data available yet.</text>'
        )

    # Legend swatches
    leg = []
    for i, col in enumerate(t["levels"]):
        lx = 980 + i * 16
        leg.append(f'<rect x="{lx}" y="236" width="11" height="11" rx="2.2" fill="{col}"/>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Living Terrain: GitHub contribution activity for {esc(snapshot.get('username'))} from {esc(date_start)} to {esc(date_end)}">
  <title>Living Terrain — GitHub Contribution Activity</title>
  <rect width="{w}" height="{h}" rx="14" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="36" y="42" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="10.5" letter-spacing="2.4" fill="{t['accent']}">LIVING TERRAIN  ·  VERIFIED DATA</text>
  <text x="36" y="76" font-family="Georgia,'Times New Roman',serif" font-size="25" fill="{t['text']}">Contribution Calendar</text>
  <text x="36" y="102" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif" font-size="12.5" fill="{t['muted']}">Top: daily contribution intensity (0–4).</text>
  <text x="36" y="120" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif" font-size="12.5" fill="{t['muted']}">Bottom: weekly elevation profile.</text>

  <!-- Real summary stats -->
  <line x1="36" y1="146" x2="292" y2="146" stroke="{t['border']}"/>
  <text x="36" y="176" font-family="Georgia,'Times New Roman',serif" font-size="30" fill="{t['accent']}">{active_days}</text>
  <text x="36" y="196" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="10" letter-spacing="1.2" fill="{t['muted']}">ACTIVE DAYS</text>
  <text x="158" y="176" font-family="Georgia,'Times New Roman',serif" font-size="30" fill="{t['text']}">{peak_days}</text>
  <text x="158" y="196" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="10" letter-spacing="1.2" fill="{t['muted']}">HIGH-OUTPUT DAYS</text>

  <text x="36" y="244" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="9.5" fill="{t['dim']}">{esc(date_start)}  →  {esc(date_end)}  ·  GITHUB PUBLIC GRAPH</text>

  <text x="352" y="64" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="9.5" letter-spacing="1.6" fill="{t['dim']}">53-WEEK INTENSITY MATRIX</text>
  <text x="352" y="190" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="9.5" letter-spacing="1.6" fill="{t['dim']}">WEEKLY ELEVATION</text>
  <g>{"".join(cells)}</g>

  <text x="944" y="245" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="9" fill="{t['dim']}">Less</text>
  <g>{"".join(leg)}</g>
  <text x="1064" y="245" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="9" fill="{t['dim']}">More</text>
</svg>
'''


def render_growth_rings(snapshot, mode):
    t = tokens(mode)
    w, h = 540, 290
    raw_langs = snapshot.get("languages_bytes") or {}
    inspected = snapshot.get("languages_inspected_repos") or []
    items = [(k, int(v)) for k, v in raw_langs.items() if int(v) > 0]
    items.sort(key=lambda kv: kv[1], reverse=True)
    top = items[:6]
    total = sum(v for _, v in items) or 1

    cx, cy = 148, 174
    rings = []
    legend = []
    if top:
        for i, (name, byte_count) in enumerate(top):
            pct = byte_count / total * 100.0
            r = 80 - i * 11
            circ = 2 * math.pi * r
            # Proportional arc length with subtle minimum so small languages remain visible
            frac = max(0.08, min(1.0, pct / 100.0))
            dash = circ * frac
            col = t["ring_colors"][i % len(t["ring_colors"])]
            rings.append(
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["grid_bg"]}" stroke-width="6.5"/>'
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{col}" stroke-width="6.5" '
                f'stroke-linecap="round" stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 {cx} {cy})">'
                f'<title>{esc(name)}: {byte_count:,} bytes ({pct:.1f}%)</title></circle>'
            )
            ly = 98 + i * 26
            legend.append(
                f'<rect x="280" y="{ly-7}" width="10" height="4" rx="2" fill="{col}"/>'
                f'<text x="298" y="{ly}" font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',sans-serif" font-size="12.5" fill="{t["text"]}">{esc(name, 16)}</text>'
                f'<text x="506" y="{ly}" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="11" fill="{t["muted"]}">{pct:.1f}%</text>'
            )
        mb = total / (1024 * 1024)
        footnote = f"{len(inspected)} PUBLIC REPOS · {mb:.2f} MB (BYTES, NOT PROFICIENCY)"
    else:
        rings.append(
            f'<text x="{w//2}" y="160" text-anchor="middle" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" '
            f'font-size="12" fill="{t["muted"]}">Language data unavailable.</text>'
        )
        footnote = "NO DATA AVAILABLE"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Growth Rings: Repository language share measured in bytes">
  <title>Growth Rings — Language Bytes</title>
  <rect width="{w}" height="{h}" rx="14" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="28" y="36" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="10.5" letter-spacing="2.2" fill="{t['accent']}">GROWTH RINGS</text>
  <text x="28" y="62" font-family="Georgia,'Times New Roman',serif" font-size="20" fill="{t['text']}">Repository Language Bytes</text>
  <g>{"".join(rings)}</g>
  <g>{"".join(legend)}</g>
  <text x="28" y="268" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="9" letter-spacing="0.5" fill="{t['dim']}">{esc(footnote, 64)}</text>
</svg>
'''


def render_signal_ridge(snapshot, mode):
    t = tokens(mode)
    w, h = 540, 290
    repos = [r for r in (snapshot.get("repos") or []) if not r.get("fork")]
    repos.sort(key=lambda r: r.get("pushed_at", ""), reverse=True)
    recent = repos[:5]

    rows = []
    if recent:
        # Vertical timeline spine
        rows.append(f'<line x1="42" y1="96" x2="42" y2="{96 + (len(recent)-1)*35}" stroke="{t["border"]}" stroke-width="1.5"/>')
        for i, r in enumerate(recent):
            ry = 98 + i * 35
            date_s = str(r.get("pushed_at", ""))[:10] or "—"
            name = esc(r.get("name", ""), 26)
            lang = esc(r.get("language", "") or "Docs", 14)
            dot_c = t["accent"] if i == 0 else t["accent2"]
            rows.append(
                f'<circle cx="42" cy="{ry-4}" r="4.5" fill="{dot_c}"/>'
                f'<text x="60" y="{ry}" font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',sans-serif" font-size="13" font-weight="600" fill="{t["text"]}">{name}</text>'
                f'<text x="366" y="{ry}" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="10.5" fill="{t["accent"]}">{lang}</text>'
                f'<text x="508" y="{ry}" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="10.5" fill="{t["muted"]}">{esc(date_s)}</text>'
            )
    else:
        rows.append(
            f'<text x="270" y="160" text-anchor="middle" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" '
            f'font-size="12" fill="{t["muted"]}">No recent public repository updates found.</text>'
        )

    fetched = str(snapshot.get("fetched_at", ""))[:10] or "—"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Signal Ridge: Recent public repository updates">
  <title>Signal Ridge — Recent Public Updates</title>
  <rect width="{w}" height="{h}" rx="14" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="28" y="36" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="10.5" letter-spacing="2.2" fill="{t['accent']}">SIGNAL RIDGE</text>
  <text x="28" y="62" font-family="Georgia,'Times New Roman',serif" font-size="20" fill="{t['text']}">Recent Public Updates</text>
  <g>{"".join(rows)}</g>
  <text x="28" y="268" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="9" letter-spacing="0.5" fill="{t['dim']}">SOURCE: GITHUB REST API · UPDATED {esc(fetched)}</text>
</svg>
'''


def main():
    parser = argparse.ArgumentParser(description="Generate Emerald Wilderness SVG visuals.")
    parser.add_argument("--input", default="assets/activity/data-snapshot.json", help="Input snapshot JSON")
    parser.add_argument("--out-dir", default="assets/activity", help="Output directory for SVGs")
    args = parser.parse_args()

    try:
        with open(args.input, encoding="utf-8") as f:
            snapshot = json.load(f)
        if not isinstance(snapshot, dict):
            raise ValueError("Snapshot root must be a JSON object")
    except Exception as exc:
        print(f"ERROR: Could not read snapshot {args.input!r}: {exc}", file=sys.stderr)
        return 1

    changed = 0
    for mode in ("dark", "light"):
        outputs = {
            f"living-terrain-{mode}.svg": render_living_terrain(snapshot, mode),
            f"growth-rings-{mode}.svg": render_growth_rings(snapshot, mode),
            f"signal-ridge-{mode}.svg": render_signal_ridge(snapshot, mode),
        }
        for fname, content in outputs.items():
            if write_if_changed(os.path.join(args.out_dir, fname), content):
                changed += 1
                print(f"UPDATED: {fname}")
            else:
                print(f"UNCHANGED: {fname}")
    print(f"Done ({changed} files updated).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
