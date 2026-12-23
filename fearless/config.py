"""Paths and settings. GRID data lives outside the repo and is read by path."""
from __future__ import annotations

import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Official data repo, kept outside this project (never inside it).
_DEFAULT_DATA = ROOT.parent / "cloud9-grid-data-research" / "stl-hackathon-2026-grid-starter"
if not _DEFAULT_DATA.exists():
    _DEFAULT_DATA = ROOT.parent / "stl-hackathon-2026-grid-starter"
DATA_DIR = pathlib.Path(os.environ.get("STL_DATA_DIR", _DEFAULT_DATA))

# Derived caches go here; the folder is git-ignored.
CACHE_DIR = pathlib.Path(os.environ.get("FEARLESS_CACHE_DIR", ROOT / "data"))
DATASET_PATH = CACHE_DIR / "lol_dataset.json"
MODEL_PATH = CACHE_DIR / "winprob_model.json"

ROLES = ["top", "jungle", "mid", "bottom", "support"]


def grid_available() -> bool:
    return (DATA_DIR / "lol").is_dir() and (DATA_DIR / "meta" / "games.csv").exists()
