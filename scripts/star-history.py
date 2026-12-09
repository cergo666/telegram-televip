#!/usr/bin/env python3
"""Render a compact SVG timeline from GitHub stargazer timestamps."""

import sys
from datetime import date, timedelta
from pathlib import Path

created = date.fromisoformat(sys.argv[1][:10])
stars = sorted(date.fromisoformat(line.strip()[:10]) for line in sys.stdin if line.strip())
end = max([created + timedelta(days=1), *stars])
span = (end - created).days
maximum = max(1, len(stars))
left, right, top, bottom = 54, 600, 47, 166

points = [f"{left},{bottom}"]
for count, day in enumerate(stars, start=1):
    x = left + (right - left) * (day - created).days / span
    y_before = bottom - (bottom - top) * (count - 1) / maximum
    y = bottom - (bottom - top) * count / maximum
    points.extend([f"{x:.2f},{y_before:.2f}", f"{x:.2f},{y:.2f}"])
points.append(f"{right},{top if stars else bottom}")

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="210" viewBox="0 0 640 210" role="img" aria-labelledby="title description">
  <title id="title">История звёзд</title>
  <desc id="description">Звёзд сейчас: {len(stars)}</desc>
  <style>
    .card {{fill:#fff;stroke:#d0d7de}}
    .label {{fill:#57606a;font:13px system-ui,sans-serif}}
    .title {{fill:#1f2328;font:600 16px system-ui,sans-serif}}
    .grid {{stroke:#d0d7de}}
    .series {{stroke:#0969da}}
    @media (prefers-color-scheme:dark) {{
      .card {{fill:#0d1117;stroke:#30363d}}
      .label {{fill:#8b949e}}
      .title {{fill:#e6edf3}}
      .grid {{stroke:#30363d}}
      .series {{stroke:#58a6ff}}
    }}
  </style>
  <rect x="1" y="1" width="638" height="208" rx="8" class="card"/>
  <text x="20" y="29" class="title">Звёзды GitHub</text>
  <path d="M{left} {top}H{right} M{left} {bottom}H{right}" class="grid"/>
  <text x="44" y="{top + 5}" text-anchor="end" class="label">{maximum}</text>
  <text x="44" y="{bottom + 5}" text-anchor="end" class="label">0</text>
  <polyline points="{' '.join(points)}" fill="none" stroke-width="2.5" stroke-linejoin="round" class="series"/>
  <text x="{left}" y="190" class="label">{created:%d.%m.%Y}</text>
  <text x="{right}" y="190" text-anchor="end" class="label">{end:%d.%m.%Y}</text>
</svg>
"""

Path(".github/assets/star-history.svg").write_text(svg, encoding="utf-8")
