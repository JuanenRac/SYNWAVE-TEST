# =============================================================================
# SYNWAVE - src/synwave_sim/__main__.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""python -m synwave_sim [seed]: prints ten simulated readings, one JSON object per line."""
import json
import sys

from synwave_sim.amplifier import simulate

for reading in simulate(int(sys.argv[1]) if len(sys.argv) > 1 else 1, 10, silent_from=8):
    print(json.dumps(reading))
