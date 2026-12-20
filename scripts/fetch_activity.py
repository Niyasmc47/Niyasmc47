#!/usr/bin/env python3
"""
fetch_activity.py — Safe, read-only GitHub public data fetcher.

Collects verified public data for a GitHub user into a single JSON snapshot:
  - User profile summary (REST API)
  - Public repositories & metadata (REST API)
  - Language byte counts for non-fork repositories (REST API, bounded)
  - Recent public events (REST API)
  - Public contribution calendar levels (github.com/users/<user>/contributions)

Security & reliability:
  - Zero hardcoded tokens (optional GITHUB_TOKEN env var for higher rate limit)
  - Explicit request timeouts (15s)
  - Rate-limit awareness (X-RateLimit-Remaining check)
  - Strict input validation on username
  - Atomic write: preserves last valid snapshot if any critical request fails
"""
import argparse
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone

USER_AGENT = "EmeraldWildernessProfile/1.0 (+https://github.com/Niyasmc47)"
VALID_USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
CONTRIB_TD_RE = re.compile(
    r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="([0-4])"', re.DOTALL
)
CONTRIB_TD_ALT_RE = re.compile(
    r'data-level="([0-4])"[^>]*data-date="(\d{4}-\d{2}-\d{2})"', re.DOTALL
)


def _headers(accept="application/vnd.github+json"):
    h = {"User-Agent": USER_AGENT, "Accept": accept}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token and accept.startswith("application/vnd.github"):
        h["Authorization"] = f"Bearer {token}"
    return h


def fetch_json(url, timeout=15):
    req = urllib.request.Request(url, headers=_headers())
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        rem = resp.headers.get("X-RateLimit-Remaining")
        if rem is not None and rem.isdigit() and int(rem) < 2:
            raise RuntimeError(f"GitHub API rate limit nearly exhausted (remaining={rem})")
        raw = resp.read().decode("utf-8")
    return json.loads(raw)


def fetch_text(url, timeout=15):
    req = urllib.request.Request(url, headers=_headers("text/html"))
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def parse_contributions_html(html_text):
    """Parse date -> level (0..4) from GitHub's public contributions HTML."""
    days = {}
    for date_s, lvl_s in CONTRIB_TD_RE.findall(html_text):
        days[date_s] = int(lvl_s)
    if not days:
        for lvl_s, date_s in CONTRIB_TD_ALT_RE.findall(html_text):
            days[date_s] = int(lvl_s)
    ordered = [{"date": d, "level": days[d]} for d in sorted(days.keys())]
    return ordered


def aggregate_languages(repos, fetch_langs_fn, max_repos=15):
    totals = {}
    inspected = []
    # Prioritize non-fork repos by recency
    candidates = [r for r in repos if not r.get("fork") and not r.get("archived")]
    for repo in candidates[:max_repos]:
        url = repo.get("languages_url")
        if not url or not str(url).startswith("https://api.github.com/"):
            continue
        try:
            lang_map = fetch_langs_fn(url)
            if not isinstance(lang_map, dict):
                continue
            for k, v in lang_map.items():
                if isinstance(k, str) and isinstance(v, (int, float)) and v >= 0:
                    totals[k] = totals.get(k, 0) + int(v)
            inspected.append(repo.get("name", ""))
        except Exception:
            # Skip individual repo language failure gracefully
            continue
    return totals, inspected


def build_snapshot(username, user, repos, events, contributions, lang_totals, inspected_repos):
    if not isinstance(user, dict) or not isinstance(repos, list):
        raise ValueError("Malformed GitHub API payload")

    clean_repos = []
    for r in repos:
        if not isinstance(r, dict) or not r.get("name"):
            continue
        clean_repos.append({
            "name": str(r.get("name", "")),
            "description": str(r.get("description") or ""),
            "html_url": str(r.get("html_url", "")),
            "homepage": str(r.get("homepage") or ""),
            "language": str(r.get("language") or ""),
            "stargazers_count": int(r.get("stargazers_count") or 0),
            "forks_count": int(r.get("forks_count") or 0),
            "fork": bool(r.get("fork")),
            "archived": bool(r.get("archived")),
            "created_at": str(r.get("created_at") or ""),
            "pushed_at": str(r.get("pushed_at") or ""),
        })

    clean_events = []
    for e in (events if isinstance(events, list) else [])[:15]:
        if not isinstance(e, dict):
            continue
        repo_name = (e.get("repo") or {}).get("name", "")
        ev_type = str(e.get("type") or "")
        created = str(e.get("created_at") or "")
        if repo_name and ev_type:
            clean_events.append({"type": ev_type, "repo": str(repo_name), "created_at": created})

    return {
        "schema_version": 1,
        "username": username,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "user": {
            "login": str(user.get("login") or username),
            "name": str(user.get("name") or username),
            "public_repos": int(user.get("public_repos") or len(clean_repos)),
            "followers": int(user.get("followers") or 0),
            "following": int(user.get("following") or 0),
            "created_at": str(user.get("created_at") or ""),
        },
        "repos": clean_repos,
        "events": clean_events,
        "languages_bytes": lang_totals,
        "languages_inspected_repos": inspected_repos,
        "contributions": contributions,
    }


def write_json_atomic(path, payload):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".snap_", suffix=".json", dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def main():
    parser = argparse.ArgumentParser(description="Fetch public GitHub profile data safely.")
    parser.add_argument("--user", default="Niyasmc47", help="GitHub username")
    parser.add_argument("--out", default="assets/activity/data-snapshot.json", help="Output JSON path")
    parser.add_argument("--from-cache-dir", default="", help="Build snapshot offline from local cache_*.json/html files")
    args = parser.parse_args()

    if not VALID_USERNAME_RE.match(args.user):
        print(f"ERROR: Invalid GitHub username: {args.user!r}", file=sys.stderr)
        return 2

    try:
        if args.from_cache_dir:
            cd = args.from_cache_dir
            user = json.load(open(os.path.join(cd, "cache_user.json"), encoding="utf-8"))
            repos = json.load(open(os.path.join(cd, "cache_repos.json"), encoding="utf-8"))
            events = json.load(open(os.path.join(cd, "cache_events.json"), encoding="utf-8"))
            chtml = open(os.path.join(cd, "cache_contributions.html"), encoding="utf-8", errors="ignore").read()
            contributions = parse_contributions_html(chtml)
            # Load optional cached language totals if present
            lang_path = os.path.join(cd, "cache_languages.json")
            if os.path.exists(lang_path):
                ld = json.load(open(lang_path, encoding="utf-8"))
                lang_totals = ld.get("totals", {})
                inspected = ld.get("inspected", [])
            else:
                lang_totals, inspected = {}, []
        else:
            base = "https://api.github.com"
            user = fetch_json(f"{base}/users/{args.user}")
            repos = fetch_json(f"{base}/users/{args.user}/repos?per_page=100&sort=updated")
            events = fetch_json(f"{base}/users/{args.user}/events/public?per_page=30")
            lang_totals, inspected = aggregate_languages(repos, fetch_json, max_repos=16)
            try:
                chtml = fetch_text(f"https://github.com/users/{args.user}/contributions")
                contributions = parse_contributions_html(chtml)
            except Exception as e:
                print(f"WARN: Contributions calendar fetch failed: {e}", file=sys.stderr)
                contributions = []

        snap = build_snapshot(args.user, user, repos, events, contributions, lang_totals, inspected)
        write_json_atomic(args.out, snap)
        print(
            f"OK: Wrote snapshot for {args.user} "
            f"(repos={len(snap['repos'])}, contrib_days={len(snap['contributions'])}, "
            f"langs={len(snap['languages_bytes'])}, events={len(snap['events'])})"
        )
        return 0
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, RuntimeError, OSError) as exc:
        print(f"ERROR: Fetch failed, preserving last valid snapshot: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
