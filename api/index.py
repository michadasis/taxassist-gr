"""Vercel entry point: Vercel runs every Python file in api/ as a serverless function.

All /api/* requests are rewritten to this function (see vercel.json), and FastAPI routes them as usual.
The backend code is bundled next to it with "includeFiles".
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.main import app  # noqa: E402, F401  (Vercel looks for a variable called "app")
