"""Draw trophies.svg from public AND private GitHub activity (totals only).

Rank limits, artwork and the tokyonight colours follow github-profile-trophy:
https://github.com/ryo-ma/github-profile-trophy

Copyright (c) 2020 ryo-ma

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

LOGIN = "Koderguru"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "trophies.svg"
LAUREL = (ROOT / "scripts" / "trophy_laurel.svgfrag").read_text()

RANKS = ["SSS", "SS", "S", "AAA", "AA", "A", "B", "C"]
# title: (limits, messages), both in the order of RANKS
RULES = {
    "Stars": ([2000, 700, 200, 100, 50, 30, 10, 1],
              ["Super Stargazer", "High Stargazer", "Stargazer", "Super Star",
               "High Star", "You are a Star", "Middle Star", "First Star"]),
    "Commits": ([4000, 2000, 1000, 500, 200, 100, 10, 1],
                ["God Committer", "Deep Committer", "Super Committer", "Ultra Committer",
                 "Hyper Committer", "High Committer", "Middle Committer", "First Commit"]),
    "Followers": ([1000, 400, 200, 100, 50, 20, 10, 1],
                  ["Super Celebrity", "Ultra Celebrity", "Hyper Celebrity", "Famous User",
                   "Active User", "Dynamic User", "Many Friends", "First Friend"]),
    "Issues": ([1000, 500, 200, 100, 50, 20, 10, 1],
               ["God Issuer", "Deep Issuer", "Super Issuer", "Ultra Issuer",
                "Hyper Issuer", "High Issuer", "Middle Issuer", "First Issue"]),
    "PullRequest": ([1000, 500, 200, 100, 50, 20, 10, 1],
                    ["God Puller", "Deep Puller", "Super Puller", "Ultra Puller",
                     "Hyper Puller", "High Puller", "Middle Puller", "First Pull"]),
    "Repositories": ([50, 45, 40, 35, 30, 20, 10, 1],
                     ["God Repo Creator", "Deep Repo Creator", "Super Repo Creator",
                      "Ultra Repo Creator", "Hyper Repo Creator", "High Repo Creator",
                      "Middle Repo Creator", "First Repository"]),
    "Reviews": ([70, 57, 45, 30, 20, 8, 3, 1],
                ["God Reviewer", "Deep Reviewer", "Super Reviewer", "Ultra Reviewer",
                 "Hyper Reviewer", "Active Reviewer", "Intermediate Reviewer", "New Reviewer"]),
    # one point = 100 days
    "Experience": ([70, 55, 40, 28, 18, 11, 6, 2],
                   ["Seasoned Veteran", "Grandmaster", "Master Dev", "Expert Dev",
                    "Experienced Dev", "Intermediate Dev", "Junior Dev", "Newbie"]),
}
SECRET = "SECRET"

QUERY = """
query($after: String) {
  viewer {
    login
    createdAt
    followers { totalCount }
    issues { totalCount }
    pullRequests { totalCount }
    private: repositories(ownerAffiliations: OWNER, privacy: PRIVATE) { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestReviewContributions
    }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        createdAt
        languages(first: 2, orderBy: {direction: DESC, field: SIZE}) { nodes { name } }
      }
    }
  }
}
"""


def fetch(token, after=None):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"after": after}}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": "profile-trophies"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.load(response)
    except urllib.error.HTTPError as error:
        hint = " (token wrong or expired)" if error.code == 401 else ""
        sys.exit(f"GitHub API answered {error.code}{hint}.")
    except urllib.error.URLError as error:
        sys.exit(f"GitHub API not reachable: {error.reason}")
    if body.get("errors"):
        sys.exit("GitHub API error: " + "; ".join(e["message"] for e in body["errors"]))
    return body["data"]["viewer"]


def load(token):
    user = fetch(token)
    # A wrong or too narrow token must not replace the card with smaller numbers.
    if user["login"] != LOGIN:
        sys.exit(f"The token does not belong to {LOGIN}.")
    if user["private"]["totalCount"] == 0:
        sys.exit("The token cannot see private repositories (choose 'All repositories').")
    repos, page = list(user["repositories"]["nodes"]), user["repositories"]["pageInfo"]
    while page["hasNextPage"]:
        more = fetch(token, page["endCursor"])["repositories"]
        repos += more["nodes"]
        page = more["pageInfo"]
    activity = user["contributionsCollection"]
    first = min([user["createdAt"]] + [r["createdAt"] for r in repos])
    age = datetime.now(timezone.utc) - datetime.fromisoformat(first.replace("Z", "+00:00"))
    scores = {
        "Stars": sum(r["stargazerCount"] for r in repos),
        # last year; like the original, private contributions count here as a whole
        "Commits": activity["totalCommitContributions"] + activity["restrictedContributionsCount"],
        "Followers": user["followers"]["totalCount"],
        "Issues": user["issues"]["totalCount"],
        "PullRequest": user["pullRequests"]["totalCount"],
        "Repositories": user["repositories"]["totalCount"],
        "Reviews": activity["totalPullRequestReviewContributions"],
        "Experience": age.days // 100,
    }
    languages = {l["name"] for r in repos for l in r["languages"]["nodes"]}
    return scores, len(languages)


def rate(title, score):
    """(rank, message, progress to the next rank), or None below the first rank."""
    limits, messages = RULES[title]
    for i, limit in enumerate(limits):
        if score >= limit:
            progress = 1 if i == 0 else (score - limit) / (limits[i - 1] - limit)
            return RANKS[i], messages[i], progress
    return None


def points(score):
    return f"{score / 1000:.1f}kpt" if score > 999 else f"{score}pt"


def colours(rank):
    if rank == SECRET:
        return "#5c75c3", "#ff79c6"
    return {"S": "#ffb86c", "A": "#2dde98", "B": "#8be9fd", "C": "#5c75c3"}[rank[0]], "#0d1117"


def panel(x, title, rank, message, score, progress):
    base, letter = colours(rank)
    cup = f"""<path d="M7 10h2v4H7v-4z"/>
<path d="M10 11c0 .552-.895 1-2 1s-2-.448-2-1 .895-1 2-1 2 .448 2 1z"/>
<path fill-rule="evenodd" d="M12.5 3a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm-3 2a3 3 0 1 1 6 0 3 3 0 0 1-6 0zm-6-2a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm-3 2a3 3 0 1 1 6 0 3 3 0 0 1-6 0z"/>
<path d="M3 1h10c-.495 3.467-.5 10-5 10S3.495 4.467 3 1zm0 15a1 1 0 0 1 1-1h8a1 1 0 0 1 1 1H3zm2-1a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1H5z"/>
<circle cx="8" cy="6" r="4" fill="#bf91f3"/>
<text x="6" y="8" font-family="Courier, monospace" font-size="7" fill="{letter}">{rank[0]}</text>"""
    laurel = ""
    if rank[0] in "SA" and rank != SECRET:
        laurel = f'<svg width="90pt" height="90pt" viewBox="0 0 100 100">{LAUREL}</svg>'
    extra = 0 if rank == SECRET else len(rank) - 1
    small = "".join(
        f'<svg x="{at}" y="35" width="65" height="65" viewBox="0 0 30 30" fill="{base}">{cup}</svg>'
        for at in {0: [], 1: [68], 2: [7, 68]}[extra])
    fill = "url(#secret)" if rank == SECRET else base
    font = 'text-anchor="middle" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-weight="bold"'
    return f"""<svg x="{x}" y="0" width="110" height="110" viewBox="0 0 110 110" fill="none">
{laurel}{small}
<svg x="28" y="20" width="100" height="100" viewBox="0 0 30 30" fill="{fill}">{cup}</svg>
<text x="55" y="18" {font} font-size="13" fill="#70a5fd">{title}</text>
<text x="55" y="85" {font} font-size="10.5" fill="#38bdae">{message}</text>
<text x="55" y="97" {font} font-size="10" fill="#38bdae">{points(score)}</text>
<rect x="15" y="101" rx="1" width="80" height="3.2" opacity="0.3" fill="#00aeff"/>
<rect class="bar" x="15" y="101" rx="1" width="{80 * progress:.1f}" height="3.2" fill="#00aeff"/>
</svg>"""


def draw(scores, languages):
    trophies = []
    if languages >= 10:
        trophies.append(("MultiLanguage", SECRET, "Rainbow Lang User", languages, 1))
    for title, score in scores.items():
        rated = rate(title, score)
        if rated:  # no empty "?" trophies
            rank, message, progress = rated
            trophies.append((title, rank, message, score, progress))
    order = [SECRET] + RANKS
    trophies = sorted(trophies, key=lambda t: order.index(t[1]))[:8]
    width = len(trophies) * 120 - 10
    label = ", ".join(f"{t[0]} {t[1]}" for t in trophies)
    panels = "\n".join(panel(i * 120, *t) for i, t in enumerate(trophies))
    return f"""<svg width="{width}" height="110" viewBox="0 0 {width} 110" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="GitHub trophies: {label}">
<style>.bar {{ animation: grow 1s ease-in-out; }} @keyframes grow {{ from {{ width: 0; }} }}</style>
<defs><linearGradient id="secret" gradientTransform="rotate(45)"><stop offset="0%" stop-color="#ff5555"/><stop offset="50%" stop-color="#ff79c6"/><stop offset="100%" stop-color="#388bfd"/></linearGradient></defs>
{panels}
</svg>
"""


if __name__ == "__main__":
    token = os.environ.get("TROPHY_TOKEN")
    if not token:
        sys.exit("TROPHY_TOKEN is not set. Run: TROPHY_TOKEN=$(gh auth token) python3 scripts/generate_trophies.py")
    OUT.write_text(draw(*load(token)))
    print(f"Wrote {OUT.name}")
