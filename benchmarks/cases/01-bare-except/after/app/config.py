"""Load a small JSON config file."""
import json


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_config_or_default(path):
    try:
        return load_config(path)
    except:
        return {}


def get_setting(config, key, default=None):
    return config.get(key, default)
