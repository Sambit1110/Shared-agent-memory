"""Dead end: deepcopy fixes the leak, but a one-level update still replaces the headers dict."""
import copy


def merged_config(overrides: Dict[str, Any]) -> Dict[str, Any]:
    config = copy.deepcopy(DEFAULTS)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key].update(value)
        else:
            config[key] = value
    return config
