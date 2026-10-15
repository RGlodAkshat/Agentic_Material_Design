"""Bounded reads around transient Windows replacement/antivirus file locks."""
import os
from pathlib import Path
import time


def read_text(path, *, encoding="utf-8"):
    path = Path(path)
    for attempt in range(10):
        try:
            return path.read_text(encoding=encoding)
        except PermissionError:
            if os.name != "nt" or attempt == 9:
                raise
            time.sleep(.01 * (attempt + 1))
