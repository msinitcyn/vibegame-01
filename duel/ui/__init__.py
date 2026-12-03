"""Пакет геометрии интерфейса: указатель окно ↔ поле и раскладка кадра."""
from .layout import FrameLayout, LayoutMetrics, build_layout
from .pointer import Pointer

__all__ = ["FrameLayout", "LayoutMetrics", "Pointer", "build_layout"]
