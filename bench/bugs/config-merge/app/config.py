"""Per-request settings: the defaults with the request's overrides on top."""
from typing import Any, Dict

DEFAULTS: Dict[str, Any] = {
    "retries": 3,
    "http": {"timeout": 10, "headers": {"User-Agent": "shop/1.0"}},
}


def merged_config(overrides: Dict[str, Any]) -> Dict[str, Any]:
    """The defaults with the overrides applied. Nested sections merge key by key."""
    config = DEFAULTS
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key].update(value)
        else:
            config[key] = value
    return config
