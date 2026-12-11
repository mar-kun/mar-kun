"""
Generate dark_mode.svg / light_mode.svg for the GitHub profile README.
Runs in GitHub Actions every day. Standard library only.
"""
import datetime as dt
import html
import json
import os
import urllib.request
from pathlib import Path

# ===== Edit here =====================================================
USERNAME = "mar-kun"
HEADER = "markun@mar-kun"
BIRTHDAY = "1997-06-30"          # e.g. "1997-05-01" -> Uptime is calculated automatically
AGE_FALLBACK = "29 years"  # shown when BIRTHDAY is None

SECTIONS = [
    (None, [
        ("Role", "Frontend Engineer"),
        ("Location", "Japan"),
        ("Uptime", "__UPTIME__"),
        ("Position.Current", "TLB (since Mar 2025)"),
        ("Position.Previous", "TLE (Oct 2022 - Feb 2025)"),
        ("Work", "Web application development"),
    ]),
    ("Skills", [
        ("Languages.Programming", "TypeScript, JavaScript"),
        ("Languages.Markup", "HTML, CSS, Sass"),
        ("Frameworks", "React, Next.js"),
        ("Libraries", "React Query, Radix UI, React Hook Form"),
        ("Tools.Dev", "Git, GitHub Actions, ESLint, Storybook"),
        ("Tools.Other", "Figma, Sentry, Google Apps Script"),
    ]),
    ("Background", [
        ("Career", "Acupuncturist & Massage Therapist"),
        ("Period", "May 2019 - Sep 2022"),
        ("School", "Kokusai Shinkyu Vocational College"),
        ("Licenses", "Acupuncturist, Massage Therapist"),
    ]),
    ("Personal", [
        ("Hobbies", "Whisky, Games"),
        ("Fun fact", "I can fix your stiff shoulders"),
    ]),
]
# =====================================================================

ROOT = Path(__file__).parent
CACHE = ROOT / "cache" / "stats.json"
LINE_CHARS = 54          # width of each right-side line (characters)
ART_COLS = 50
CHAR_W = 9.6             # px per character at 16px
LINE_H = 20
PAD = 30

THEMES = {
    "dark_mode.svg": dict(bg="#161b22", text="#c9d1d9", key="#ffa657",
                          value="#a5d6ff", cc="#616e7f", art="#c9d1d9"),
    "light_mode.svg": dict(bg="#f6f8fa", text="#24292f", key="#953800",
                           value="#0a3069", cc="#c2cfde", art="#24292f"),
}


def uptime():
    if not BIRTHDAY:
        return AGE_FALLBACK
    b = dt.date.fromisoformat(BIRTHDAY)
    t = dt.date.today()
    months = (t.year - b.year) * 12 + t.month - b.month
    if t.day < b.day:
        months -= 1
    y, m = divmod(months, 12)
    anchor_m = b.month + months
    ay, am = b.year + (anchor_m - 1) // 12, (anchor_m - 1) % 12 + 1
    day = min(b.day, [31, 29 if ay % 4 == 0 and (ay % 100 or ay % 400 == 0) else 28,
                      31, 30, 31, 30, 31, 31, 30, 31, 30, 31][am - 1])
    d = (t - dt.date(ay, am, day)).days
    plural = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
    return f"{plural(y, 'year')}, {plural(m, 'month')}, {plural(d, 'day')}"


def gql(query, variables, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]


def fetch_stats():
    token = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("no token")
    repos, stars, cursor = 0, 0, None
    while True:
        d = gql("""query($login:String!,$cursor:String){user(login:$login){
            createdAt followers{totalCount}
            repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,REPOSITORY]){totalCount}
            repositories(ownerAffiliations:OWNER,isFork:false,first:100,after:$cursor){
              totalCount nodes{stargazerCount} pageInfo{hasNextPage endCursor}}}}""",
                {"login": USERNAME, "cursor": cursor}, token)["user"]
        repos = d["repositories"]["totalCount"]
        stars += sum(n["stargazerCount"] for n in d["repositories"]["nodes"])
        if not d["repositories"]["pageInfo"]["hasNextPage"]:
            break
        cursor = d["repositories"]["pageInfo"]["endCursor"]
    start = int(d["createdAt"][:4])
    years = range(start, dt.date.today().year + 1)
    fields = " ".join(
        f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z")'
        "{totalCommitContributions}" for y in years)
    c = gql(f"query($login:String!){{user(login:$login){{{fields}}}}}", {"login": USERNAME}, token)["user"]
    commits = sum(v["totalCommitContributions"] for v in c.values())
    return {"repos": repos, "contributed": d["repositoriesContributedTo"]["totalCount"],
            "stars": stars, "commits": commits, "followers": d["followers"]["totalCount"]}


def load_stats():
    try:
        s = fetch_stats()
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(s))
        return s
    except Exception as e:  # keep the previous numbers if the API fails
        print("stats fetch failed:", e)
        if CACHE.exists():
            return json.loads(CACHE.read_text())
        return {k: "-" for k in ("repos", "contributed", "stars", "commits", "followers")}


def esc(s):
    return html.escape(str(s), quote=False)


def kv(key, value, width):
    """key: ...... value  (dots fill up to width)"""
    dots = width - len(key) - len(str(value)) - 3
    dots_s = " " + "." * max(dots, 1) + " "
    return (f'<tspan class="key">{esc(key)}</tspan>:<tspan class="cc">{dots_s}</tspan>'
            f'<tspan class="value">{esc(value)}</tspan>'), len(key) + 1 + len(dots_s) + len(str(value))


def header(title, width):
    s = f"{title} -" if title.startswith(HEADER) else f"- {title} -"
    return esc(s + "—" * (width - len(s))), width


def build_lines(stats):
    lines = [header(HEADER, LINE_CHARS)]
    for title, items in SECTIONS:
        if title:
            lines.append(header(title, LINE_CHARS))
        for k, v in items:
            lines.append(kv(k, uptime() if v == "__UPTIME__" else v, LINE_CHARS))
    lines.append(header("GitHub Stats", LINE_CHARS))
    half = (LINE_CHARS - 3) // 2
    for (k1, v1), (k2, v2) in [
        (("Repos", stats["repos"]), ("Stars", stats["stars"])),
        (("Commits", stats["commits"]), ("Followers", stats["followers"])),
    ]:
        a, la = kv(k1, v1, half)
        b, lb = kv(k2, v2, LINE_CHARS - 3 - half)
        lines.append((a + " | " + b, la + 3 + lb))
    return lines


def render(theme, lines, art):
    art_w = ART_COLS * CHAR_W
    right_x = PAD + art_w + 30
    width = int(right_x + LINE_CHARS * CHAR_W + PAD)
    rows = max(len(lines), len(art))
    height = PAD * 2 + rows * LINE_H - 4
    art_y = PAD + (len(lines) - len(art)) * LINE_H / 2 + 16 if len(art) < len(lines) else PAD + 16
    out = [f'<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" font-family="Consolas,\'Courier New\',monospace" '
           f'width="{width}px" height="{height}px" font-size="16px">',
           "<style>",
           f".key{{fill:{theme['key']};}} .value{{fill:{theme['value']};}} .cc{{fill:{theme['cc']};}}",
           "text,tspan{white-space:pre;}",
           "</style>",
           f'<rect width="{width}px" height="{height}px" fill="{theme["bg"]}" rx="15"/>',
           f'<text x="{PAD}" y="{art_y}" fill="{theme["art"]}" class="ascii">']
    for i, row in enumerate(art):
        out.append(f'<tspan x="{PAD}" y="{art_y + i * LINE_H}" textLength="{art_w}" '
                   f'lengthAdjust="spacingAndGlyphs">{esc(row)}</tspan>')
    out.append("</text>")
    out.append(f'<text x="{right_x}" y="{PAD + 16}" fill="{theme["text"]}">')
    for i, (markup, n) in enumerate(lines):
        out.append(f'<tspan x="{right_x}" y="{PAD + 16 + i * LINE_H}" textLength="{n * CHAR_W}" '
                   f'lengthAdjust="spacingAndGlyphs">{markup}</tspan>')
    out.append("</text></svg>")
    return "\n".join(out)


def main():
    art = (ROOT / "ascii_art.txt").read_text(encoding="utf-8").splitlines()
    lines = build_lines(load_stats())
    for name, theme in THEMES.items():
        (ROOT / name).write_text(render(theme, lines, art), encoding="utf-8")
        print("wrote", name)


if __name__ == "__main__":
    main()
