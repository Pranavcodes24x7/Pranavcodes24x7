"""Post-process the 3D contribution SVG made by github-profile-3d-contrib.

1. Recolours the language pie chart and its legend with neon colours + a glow.
2. Adds "PRs" and "merged" counts to the stats row (next to stars and forks).

Usage (in GitHub Actions):
    python .github/scripts/neon_3d.py profile-3d-contrib/profile-neon.svg
Env: GITHUB_TOKEN, USERNAME. Only the Python standard library is used.
If anything unexpected happens, the SVG is left as it is and the job still passes.
"""

import json
import os
import re
import sys
import urllib.request

NEON = ["#39FF14", "#00F0FF", "#FF2BD6", "#FFE600", "#FF7A00"]
OTHER = "#6E7681"
SHIFT_X = -170  # move the stats row left to make room for the two new stats

PR_ICON = (
    "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Z"
    "m5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5"
    "a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354Z"
    "M3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Z"
    "m8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z"
)
MERGE_ICON = (
    "M5.45 5.154A4.25 4.25 0 0 0 9.25 7.5h1.378a2.251 2.251 0 1 1 0 1.5H9.25A5.734 5.734 0 0 1 5 7.123"
    "v3.505a2.25 2.25 0 1 1-1.5 0V5.372a2.25 2.25 0 1 1 1.95-.218Z"
    "M4.25 13.5a.75.75 0 1 0 0-1.5.75.75 0 0 0 0 1.5Zm8.5-4.5a.75.75 0 1 0 0-1.5.75.75 0 0 0 0 1.5Z"
    "M5 3.25a.75.75 0 1 0 0 .001V3.25Z"
)

GLOW = (
    '<defs><filter id="neonGlow" x="-50%" y="-50%" width="200%" height="200%">'
    '<feGaussianBlur stdDeviation="5" result="b"/>'
    '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>'
    "</filter></defs>"
)


def neon_pie(svg: str) -> str:
    slice_re = re.compile(
        r'(<path d="[^"]*" style="fill: )(#[0-9a-fA-F]{3,8})(;"[^>]*?stroke-width="2px")(><title>([^<]*)</title>)'
    )
    slices = slice_re.findall(svg)
    if not slices:
        print("neon_3d: pie chart not found, skipped recolouring")
        return svg

    palette = []
    for i, (_, _, _, _, title) in enumerate(slices):
        palette.append(OTHER if title.startswith("other ") else NEON[i % len(NEON)])

    it = iter(palette)
    svg = slice_re.sub(
        lambda m: f'{m.group(1)}{next(it)}{m.group(3)} filter="url(#neonGlow)"{m.group(4)}', svg
    )

    legend_re = re.compile(
        r'(<rect x="0" y="[^"]*" width="[^"]*" height="[^"]*" fill=")(#[0-9a-fA-F]{3,8})(" (?:class|stroke)=)'
    )
    it = iter(palette)
    svg = legend_re.sub(lambda m: f"{m.group(1)}{next(it, m.group(2))}{m.group(3)}", svg)

    return re.sub(r"(<svg[^>]*>)", r"\1" + GLOW, svg, count=1)


def fetch_pr_counts(user: str, token: str):
    url = os.environ.get("GITHUB_GRAPHQL_URL", "https://api.github.com/graphql")
    query = (
        "query($login:String!){user(login:$login){"
        "all:pullRequests{totalCount} merged:pullRequests(states:MERGED){totalCount}}}"
    )
    body = json.dumps({"query": query, "variables": {"login": user}}).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)["data"]["user"]
    return data["all"]["totalCount"], data["merged"]["totalCount"]


def add_pr_stats(svg: str, total: int, merged: int) -> str:
    start = svg.find('<g><text style="font-size: 32px; font-weight: bold;"')
    end = svg.find('<text style="font-size: 16px;"', start)
    if start < 0 or end < 0:
        print("neon_3d: stats row not found, skipped PR stats")
        return svg

    m = re.search(r'<text style="font-size: 24px;"[^>]*fill="([^"]+)"', svg[start:end])
    fg = m.group(1) if m else "#e6edf3"

    def stat(x_icon: int, icon: str, value: int, label: str) -> str:
        return (
            f'<g transform="translate({x_icon}, 802), scale(2)"><path fill-rule="evenodd" d="{icon}" fill="{fg}" class="fill-fg"></path></g>'
            f'<text x="{x_icon + 36}" y="830" text-anchor="start" fill="{fg}" class="fill-fg">'
            f'<tspan style="font-size: 32px; font-weight: bold;">{value}</tspan>'
            f'<tspan style="font-size: 24px;" dx="8">{label}</tspan><title>{value} {label}</title></text>'
        )

    extra = stat(870, PR_ICON, total, "PRs") + stat(1050, MERGE_ICON, merged, "merged")
    body = svg[start + 3 : end]  # stats elements, without the opening <g>
    return (
        svg[: start + 3]
        + f'<g transform="translate({SHIFT_X} 0)">'
        + body
        + extra
        + "</g>"
        + svg[end:]
    )


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "profile-3d-contrib/profile-neon.svg"
    with open(path, encoding="utf-8") as f:
        svg = f.read()

    svg = neon_pie(svg)

    token, user = os.environ.get("GITHUB_TOKEN"), os.environ.get("USERNAME")
    if token and user:
        try:
            total, merged = fetch_pr_counts(user, token)
            svg = add_pr_stats(svg, total, merged)
            print(f"neon_3d: PRs={total} merged={merged}")
        except Exception as exc:  # never fail the workflow over the stats
            print(f"neon_3d: could not fetch PR counts ({exc}), skipped PR stats")
    else:
        print("neon_3d: GITHUB_TOKEN/USERNAME not set, skipped PR stats")

    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)


if __name__ == "__main__":
    main()
