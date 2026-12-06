"""Отрисовка партии: тонкие делегаты в `duel/ui/play.py` (A12-2).

`ScreensMixin` остаётся точкой входа `Game`/таблицы экранов; код кадра — в `duel/ui/play.py`.
"""

from .screens_menus import MenuScreensMixin
from .screens_net import NetScreensMixin
from .ui.play import PlayUI


class ScreensMixin(MenuScreensMixin, NetScreensMixin):
    """Делегаты отрисовки партии; подмешиваются в Game."""

    def slot_key(self, *args, **kwargs):
        return PlayUI(self.context).slot_key(*args, **kwargs)

    def draw_countdown(self, *args, **kwargs):
        return PlayUI(self.context).draw_countdown(*args, **kwargs)

    def inventory_rects(self, *args, **kwargs):
        return PlayUI(self.context).inventory_rects(*args, **kwargs)

    def layout_metrics(self, *args, **kwargs):
        return PlayUI(self.context).layout_metrics(*args, **kwargs)

    def build_frame_layout(self, *args, **kwargs):
        return PlayUI(self.context).build_frame_layout(*args, **kwargs)

    def ensure_layout(self, *args, **kwargs):
        return PlayUI(self.context).ensure_layout(*args, **kwargs)

    def draw_wave_timer(self, *args, **kwargs):
        return PlayUI(self.context).draw_wave_timer(*args, **kwargs)

    def shops_visible(self, *args, **kwargs):
        return PlayUI(self.context).shops_visible(*args, **kwargs)

    def item_at(self, *args, **kwargs):
        return PlayUI(self.context).item_at(*args, **kwargs)

    def status_at(self, *args, **kwargs):
        return PlayUI(self.context).status_at(*args, **kwargs)

    def hud_mouse(self, *args, **kwargs):
        return PlayUI(self.context).hud_mouse(*args, **kwargs)

    def draw_hud_tooltips(self, *args, **kwargs):
        return PlayUI(self.context).draw_hud_tooltips(*args, **kwargs)

    def draw_hit_tooltip(self, *args, **kwargs):
        return PlayUI(self.context).draw_hit_tooltip(*args, **kwargs)

    def shop_cursor(self, *args, **kwargs):
        return PlayUI(self.context).shop_cursor(*args, **kwargs)

    def shop_at(self, *args, **kwargs):
        return PlayUI(self.context).shop_at(*args, **kwargs)

    def draw_shops(self, *args, **kwargs):
        return PlayUI(self.context).draw_shops(*args, **kwargs)

    def draw_shop_tooltip(self, *args, **kwargs):
        return PlayUI(self.context).draw_shop_tooltip(*args, **kwargs)

    def draw_shop_cursor(self, *args, **kwargs):
        return PlayUI(self.context).draw_shop_cursor(*args, **kwargs)

    def draw_hud(self, *args, **kwargs):
        return PlayUI(self.context).draw_hud(*args, **kwargs)

    def field_background(self, *args, **kwargs):
        return PlayUI(self.context).field_background(*args, **kwargs)

    def field_background_draw(self, *args, **kwargs):
        return PlayUI(self.context).field_background_draw(*args, **kwargs)

    def draw_team_hud(self, *args, **kwargs):
        return PlayUI(self.context).draw_team_hud(*args, **kwargs)

    def draw_leader_stars(self, *args, **kwargs):
        return PlayUI(self.context).draw_leader_stars(*args, **kwargs)

    def name_line(self, *args, **kwargs):
        return PlayUI(self.context).name_line(*args, **kwargs)

    def status_chips(self, *args, **kwargs):
        return PlayUI(self.context).status_chips(*args, **kwargs)

    def draw_pause(self, *args, **kwargs):
        return PlayUI(self.context).draw_pause(*args, **kwargs)

    def draw_hold(self, *args, **kwargs):
        return PlayUI(self.context).draw_hold(*args, **kwargs)

    def blit_field(self, *args, **kwargs):
        return PlayUI(self.context).blit_field(*args, **kwargs)

    def scene_frame(self, *args, **kwargs):
        return PlayUI(self.context).scene_frame(*args, **kwargs)

    def ally_under_cursor(self, *args, **kwargs):
        return PlayUI(self.context).ally_under_cursor(*args, **kwargs)

    def lasso_spot(self, *args, **kwargs):
        return PlayUI(self.context).lasso_spot(*args, **kwargs)

    def sentry_spot(self, *args, **kwargs):
        return PlayUI(self.context).sentry_spot(*args, **kwargs)

    def water_spot(self, *args, **kwargs):
        return PlayUI(self.context).water_spot(*args, **kwargs)

    def acid_spot(self, *args, **kwargs):
        return PlayUI(self.context).acid_spot(*args, **kwargs)

    def target_zone(self, *args, **kwargs):
        return PlayUI(self.context).target_zone(*args, **kwargs)

    def zone_candidates(self, *args, **kwargs):
        return PlayUI(self.context).zone_candidates(*args, **kwargs)

    def draw_target_zone(self, *args, **kwargs):
        return PlayUI(self.context).draw_target_zone(*args, **kwargs)

    def draw_armed_previews(self, *args, **kwargs):
        return PlayUI(self.context).draw_armed_previews(*args, **kwargs)

    def death_clock(self, *args, **kwargs):
        return PlayUI(self.context).death_clock(*args, **kwargs)

    def death_shown(self, *args, **kwargs):
        return PlayUI(self.context).death_shown(*args, **kwargs)

    def draw(self, *args, **kwargs):
        return PlayUI(self.context).draw(*args, **kwargs)

    def draw_pick_field(self, *args, **kwargs):
        return PlayUI(self.context).draw_pick_field(*args, **kwargs)

    def draw_play_field(self, *args, **kwargs):
        return PlayUI(self.context).draw_play_field(*args, **kwargs)

    def draw_cursor(self, *args, **kwargs):
        return PlayUI(self.context).draw_cursor(*args, **kwargs)

    def draw_hud_layer(self, *args, **kwargs):
        return PlayUI(self.context).draw_hud_layer(*args, **kwargs)

    def draw_play_ui(self, *args, **kwargs):
        return PlayUI(self.context).draw_play_ui(*args, **kwargs)
