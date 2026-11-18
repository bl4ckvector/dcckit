import json

ALL_SEQUENCES = "[ All Sequences ]"
ALL_SHOTS = "[ All Shots ]"

_SUPE_DATA_PATH    = r"Q:\METAL\data\supe_data.json"
_STORAGE_LOG_ROOT  = r"Q:\METAL\data\storage_manager"


def _load_supes() -> set[str]:
    """Return lowercase usernames that have supe role. Empty set on any failure."""
    try:
        with open(_SUPE_DATA_PATH, "r", encoding="utf-8") as f:
            data: dict = json.load(f)
        return {k.lower() for k, v in data.items() if v == "supe"}
    except Exception:
        return set()


_CATEGORY_MAP = {
    "renders": "Renders",
    "render":  "Renders",
    "geo":     "Caches",
    "cache":   "Caches",
    "caches":  "Caches",
    "sim":     "Caches",
    "sims":    "Caches",
    "scenes":  "Scene",
    "scene":   "Scene",
    "hip":     "Scene",
}

_CHIP_STYLE = {
    "Renders": ("#004A5E", "#00D2FF"),
    "Caches":  ("#4A3000", "#FFAA00"),
    "Scene":   ("#380050", "#CC66FF"),
}
