"""Credential-free startup milestones for managed hosting logs."""

import json
import logging
import resource
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGGER = logging.getLogger("nfl.research.startup")


def event(stage, error=None):
    # Callers supply fixed stage names; never exception text, locals or settings.
    data = {
        "stage": stage,
        "peak_memory_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    if error is not None:
        data["exception"] = type(error).__name__
        frames = []
        trace = error.__traceback__
        while trace is not None:
            path = Path(trace.tb_frame.f_code.co_filename).resolve()
            if path.is_relative_to(ROOT) and path.suffix == ".py":
                frames.append(
                    {"file": str(path.relative_to(ROOT)), "line": trace.tb_lineno}
                )
            trace = trace.tb_next
        data["frames"] = frames[-6:]
    LOGGER.warning("RESEARCH_STARTUP %s", json.dumps(data, sort_keys=True))
