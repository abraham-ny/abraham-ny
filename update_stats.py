#!/usr/bin/env python3
"""Refresh the generated blocks in README.md.
In GitHub Actions: python update_stats.py
Offline on local clones (commit stats only): python update_stats.py DIR"""
import collections, datetime, glob, json, os, re, statistics, subprocess, sys, tempfile, urllib.request

USER = "abraham-ny"
MINE = re.compile(r"abraham|abummoja", re.I)
SKIP = re.compile(r"(^|/)(node_modules|vendor|third_party|build|dist|target|gradle)/|\.min\.|lock\.json$|\.lock$|\.(svg|json|jar|po|pot)$")

def api(path):
    req = urllib.request.Request("https://api.github.com" + path)
    if os.getenv("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req) as r:
        return json.load(r)

def pages(path):
    n = 1
    while True:
        batch = api(f"{path}?per_page=100&page={n}")
        yield from batch
        if len(batch) < 100:
            return
        n += 1

def git_log(repo):
    return subprocess.run(["git", "-C", repo, "log", "--all", "--no-merges", "--numstat",
        "--format=@%H|%an|%aI"], capture_output=True, text=True, errors="replace", check=True).stdout

def commits(repos):
    seen = {}
    for repo in repos:
        cur = None
        for line in git_log(repo).splitlines():
            if line.startswith("@"):
                sha, name, date = line[1:].split("|")
                cur = None
                if sha not in seen and MINE.search(name):
                    cur = seen[sha] = {"date": datetime.datetime.fromisoformat(date), "loc": 0,
                                       "repo": os.path.basename(repo.rstrip("/"))}
            elif cur and line:
                added, _, path = line.split("\t", 2)
                if added.isdigit() and not SKIP.search(path):
                    cur["loc"] += int(added)
    return list(seen.values())

def bar(n, top):
    return "█" * round(16 * n / top) if top else ""

def wrapped(cs):
    days = collections.Counter(c["date"].strftime("%A") for c in cs)
    parts = collections.Counter(("Night 00–06", "Morning 06–12", "Afternoon 12–18", "Evening 18–24")[c["date"].hour // 6] for c in cs)
    hour = collections.Counter(c["date"].hour for c in cs).most_common(1)[0][0]
    month = collections.Counter(c["date"].strftime("%B %Y") for c in cs).most_common(1)[0]
    repo = collections.Counter(c["repo"] for c in cs).most_common(1)[0]
    dates = sorted({c["date"].date() for c in cs})
    streak = best = 1
    for a, b in zip(dates, dates[1:]):
        streak = streak + 1 if (b - a).days == 1 else 1
        best = max(best, streak)
    locs = [c["loc"] for c in cs]
    year = max(dates).year
    out = ["| | |", "|---|---|",
        f"| Commits counted | **{len(cs):,}** ({sum(c['date'].year == year for c in cs):,} in {year}) |",
        f"| Active days | **{len(dates)}** |",
        f"| Longest streak | **{best} days** |",
        f"| Lines added per commit | **{statistics.median(locs):,.0f}** median, {statistics.mean(locs):,.0f} average |",
        f"| Favourite day | **{days.most_common(1)[0][0]}** |",
        f"| Peak hour | **{hour:02d}:00–{(hour + 1) % 24:02d}:00** |",
        f"| Busiest month | **{month[0]}** ({month[1]} commits) |",
        f"| Most committed project | **{repo[0]}** ({repo[1]} commits) |", "", "```text"]
    for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"):
        out.append(f"{d:<16}{days[d]:>5}  {bar(days[d], max(days.values()))}")
    out.append("")
    for p in ("Morning 06–12", "Afternoon 12–18", "Evening 18–24", "Night 00–06"):
        out.append(f"{p:<16}{parts[p]:>5}  {bar(parts[p], max(parts.values()))}")
    out += ["```", "", f"<sub>Public repos, my own commits only. Updated {datetime.date.today():%d %b %Y}.</sub>"]
    return "\n".join(out)

def downloads(names):
    rows = []
    for name in names:
        total = sum(a["download_count"] for r in pages(f"/repos/{USER}/{name}/releases") for a in r["assets"])
        if total:
            rows.append((total, name))
    out = [f"**{sum(t for t, _ in rows):,} downloads** across my GitHub releases", "", "| Project | Downloads |", "|---|---:|"]
    out += [f"| [{n}](https://github.com/{USER}/{n}/releases) | {t:,} |" for t, n in sorted(rows, reverse=True)]
    return "\n".join(out)

def replace(text, key, body):
    return re.sub(rf"(<!--{key}-->).*?(<!--/{key}-->)", lambda m: f"{m[1]}\n{body}\n{m[2]}", text, flags=re.S)

readme = open("README.md", encoding="utf-8").read()
if len(sys.argv) > 1:
    repos = [d for d in glob.glob(sys.argv[1] + "/*") if os.path.isdir(d + "/.git")]
else:
    names = [r["name"] for r in pages(f"/users/{USER}/repos")]
    readme = replace(readme, "downloads", downloads(names))
    tmp = tempfile.mkdtemp()
    repos = []
    for name in names:
        dest = os.path.join(tmp, name)
        subprocess.run(["git", "clone", "-q", f"https://github.com/{USER}/{name}", dest], check=True)
        repos.append(dest)
open("README.md", "w", encoding="utf-8").write(replace(readme, "wrapped", wrapped(commits(repos))))
