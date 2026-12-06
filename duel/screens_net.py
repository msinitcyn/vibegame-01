"""Совместимость: экраны сети переехали в `duel/ui/net.py` (A11 close)."""
from .ui.net import NetScreens

NetScreensMixin = NetScreens
__all__ = ["NetScreens", "NetScreensMixin"]
