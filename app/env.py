"""Tiny .env loader (no dependency). Real environment variables win over the file."""
import os
import re
from pathlib import Path


def load(path=None):
    p = Path(path or Path(__file__).resolve().parent.parent / ".env")
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = re.split(r"\s+#", v)[0].strip().strip("\"'")
        if v:
            os.environ.setdefault(k.strip(), v)
