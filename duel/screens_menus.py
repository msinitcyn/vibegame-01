"""Совместимость: экраны меню переехали в `duel/ui/menus.py` (A11 close)."""
from .ui.menus import MenuScreens, bot_level_name

MenuScreensMixin = MenuScreens
__all__ = ["MenuScreens", "MenuScreensMixin", "bot_level_name"]
