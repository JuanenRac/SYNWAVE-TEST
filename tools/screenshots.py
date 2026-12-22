# =============================================================================
# SYNWAVE - tools/screenshots.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Takes the screenshots of the README in docs/screenshots by running the software: see .github/workflows/screenshots.yml."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from termshot import draw, run  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"


def main() -> None:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}

    def shot(command: str) -> tuple[str, str]:
        return command, run(command, env=env, cwd=ROOT)

    draw(OUT / "scenarios.png", [shot("python -m synwave_sim bench")], 40)
    # The events come first, then one reading per step: only the start fits, the rest is counted.
    draw(OUT / "high-vswr-trip.png", [shot("python -m synwave_sim bench high_vswr_trip 1")], 34)
    draw(OUT / "readings.png", [shot("python -m synwave_sim 1")], 20)


if __name__ == "__main__":
    main()
