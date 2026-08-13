"""
data_layer/__init__.py
----------------------
Public API for the data layer.

IMPORTANT: AngelOneProvider is NOT imported here at module level.
The SmartAPI SDK (SmartConnect) hits api.ipify.org on import, which causes
a ~13-second network timeout in replay/offline mode.

Use the get_provider() factory to obtain the correct provider at runtime.
"""
from .base_provider import BaseDataProvider, TickData
from .replay_provider import ReplayProvider
from .storage import DatabaseStorage


def get_provider(data_source: str, **kwargs):
    """
    Factory that lazily constructs only the requested provider.
    AngelOneProvider (and its SmartAPI SDK) is imported only when
    data_source == 'angelone' — zero network activity in replay mode.
    """
    if data_source == "angelone":
        from .angel_one_provider import AngelOneProvider  # deferred import
        return AngelOneProvider()
    else:
        replay_speed = kwargs.get("replay_speed", 5.0)
        return ReplayProvider(replay_speed=replay_speed)


__all__ = [
    "BaseDataProvider", "TickData",
    "ReplayProvider", "DatabaseStorage",
    "get_provider",
]
