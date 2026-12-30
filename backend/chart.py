"""Standalone vector chart export, independent of the web application."""

from html import escape
from math import ceil


def hydrograph(record):
    x = record["snapshot"]["input"]
    obs = [q for q in (x["obs"] or []) if q is not None]
    sim = [row["Q"] for row in record["result"]["series"]]
    top = max(1, ceil(max(sim + obs) * 1.05 / 5)) * 5
    title = escape(record["snapshot"]["name"])
    chunks = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 380" font-family="sans-serif" fill="#22364e">',
        '<rect width="900" height="380" fill="white"/>',
        f'<text x="32" y="37" font-size="20">{title} · 流量 (m³/s)</text>',
    ]
    for i in range(6):
        y = 310 - i * 46
        chunks.append(
            f'<path d="M86 {y}H864" stroke="#dfe6ed"/><text x="73" y="{y + 5}" text-anchor="end">{top * i / 5:g}</text>'
        )
    count = record["result"].get("forecast_count", len(sim))
    if 0 < count < len(sim):
        boundary = 86 + 778 * (len(sim) - count - .5) / max(1, len(sim) - 1)
        chunks.append(f'<path d="M{boundary:.2f} 78V310" stroke="#557d8a" stroke-dasharray="4 4"/>')
        chunks.append(f'<text x="86" y="60" font-size="13">预报开始 {x["time"][-count]}</text>')
    for j, (a, color, label) in enumerate(
        ((sim, "#007c82", "模拟"), (obs, "#db761e", "实测"))
    ):
        if not a:
            continue
        xx = 690 + j * 96
        chunks.append(f'<text x="{xx}" y="37" fill="{color}">● {label}</text>')
        pts = [
            (86 + 778 * i / max(1, len(sim) - 1), 310 - 230 * q / top)
            for i, q in enumerate(a)
        ]
        coords = " ".join(f"{u:.2f},{v:.2f}" for u, v in pts)
        chunks.append(
            f'<polyline points="{coords}" stroke="{color}" stroke-width="2.5" fill="none"/>'
        )
        for u, v in pts:
            chunks.append(f'<circle cx="{u:.2f}" cy="{v:.2f}" r="2" fill="{color}"/>')
    chunks.append(
        f'<text x="86" y="346">{x["time"][0]}</text><text x="864" y="346" text-anchor="end">{x["time"][-1]}</text></svg>'
    )
    return "".join(chunks)
