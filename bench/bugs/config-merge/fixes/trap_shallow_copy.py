"""Dead end: copy the defaults first. A shallow copy still shares the nested http section."""
def merged_config(overrides: Dict[str, Any]) -> Dict[str, Any]:
    config = dict(DEFAULTS)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key].update(value)
        else:
            config[key] = value
    return config
