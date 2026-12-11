#!/usr/bin/env python3
"""Render a captured terminal output (.txt) as a terminal-style PNG for the README/report."""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def render(txt: Path, png: Path, title: str) -> None:
    lines = [f"$ {title}"] + txt.read_text().rstrip().splitlines()
    width = max(len(line) for line in lines)
    fig = plt.figure(figsize=(max(6, width * 0.075), 0.168 * len(lines) + 0.25), dpi=150)
    fig.patch.set_facecolor("#1E1E1E")
    fig.text(0.015, 0.98, "\n".join(lines), family="DejaVu Sans Mono", fontsize=8.5,
             color="#D4D4D4", va="top", ha="left", linespacing=1.35)
    fig.savefig(png, facecolor=fig.get_facecolor())
    plt.close(fig)


if __name__ == "__main__":
    render(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
