from __future__ import annotations

import json
from pathlib import Path

from shuttle_planner.models import ProblemInput


def load_problem(path: Path, depart_override: str | None = None) -> ProblemInput:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if depart_override:
        raw["depart_time"] = depart_override
    return ProblemInput.model_validate(raw)
