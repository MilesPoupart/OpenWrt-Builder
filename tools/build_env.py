"""Keep builder settings out of upstream Make, configure and feed processes."""
import os

# A self-hosted runner can inherit legacy names even after a workflow update.
# In particular, LVM2 configure converts GROUP to install -g unconditionally.
_LEGACY = frozenset("""
    GROUP STAGE MODE PHASE PRESET SCOPE PAIRS SPLIT STARTUP FETCH_MODE DOCKER_MODE
    BOARD BACKGROUND TREE MIRRORS BUILDER RUN_CACHE
""".split())


def upstream_env(**overrides):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("OWRT_") and key not in _LEGACY}
    env.update(overrides)
    return env
