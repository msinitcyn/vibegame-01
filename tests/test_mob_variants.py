"""Мобы-варианты: одна модель — другой уровень (поворот оттенка и размер), характеристики не трогаем."""
from duel import sprites
from duel.config import MOB_VARIANTS


def test_medium_ranged_is_weak_ranged_model_recolored_and_bigger(game):
    model, look = MOB_VARIANTS["mob_medium_ranged"]
    assert model == "mob_weak_ranged" and sprites.own_sheet("mob_medium_ranged")
    assert sprites.sheet_scale("mob_medium_ranged") == sprites.sheet_scale(model) * look["scale"]
    frame = sprites.frame_names(model)[0]
    a, b = sprites._base(model, frame), sprites._base("mob_medium_ranged", frame)
    assert a.get_size() == b.get_size()
    pts = [(x, y) for y in range(a.get_height()) for x in range(a.get_width())]
    assert all(a.get_at(p).a == b.get_at(p).a for p in pts)                       # тот же силуэт
    assert any(a.get_at(p) != b.get_at(p) for p in pts)                           # другой цвет
