"""A11-1: у Game нет адаптеров состояния — только явный фасад для тестов и аддонов."""
import ast
import inspect

import pytest

from duel.game import Game, _FACADE_NAMES, _REMOVED_ADAPTERS


def test_facade_is_exactly_six_names():
    assert _FACADE_NAMES == frozenset({"match", "snap", "settings", "net", "paused", "countdown"})


def test_game_has_no_removed_adapters(game):
    for name in _REMOVED_ADAPTERS:
        assert name not in vars(Game), f"Game.{name} всё ещё свойство-адаптер"
        assert not hasattr(game, name), f"Game.{name} всё ещё доступен"


def test_facade_reads_and_writes_the_owner(game, monkeypatch):
    monkeypatch.setattr(game, "match", object())
    assert game.session.match is game.match
    monkeypatch.setattr(game, "snap", {"winner": "blue"})
    assert game.session.snap is game.snap
    monkeypatch.setattr(game, "paused", True)
    assert game.session.paused is True
    monkeypatch.setattr(game, "settings", {"lang": "en"})
    assert game.app.settings is game.settings
    monkeypatch.setattr(game, "net", object())
    assert game.net_session.net is game.net
    monkeypatch.setattr(game, "countdown", 2.5)
    assert game.play_view.countdown == 2.5


def test_removed_name_assignment_raises_with_owner_hint(game):
    with pytest.raises(AttributeError, match="session.replay"):
        game.replay = None
    with pytest.raises(AttributeError, match="settings_view.page"):
        game.settings_page = "main"


def _self_attrs(source):
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id == "self"):
            yield node.attr, node.lineno


def test_duel_code_does_not_use_facade_or_removed_names():
    """В миксинах и экранах — только владельцы; фасад живёт для тестов и аддонов."""
    forbidden = set(_FACADE_NAMES) | set(_REMOVED_ADAPTERS)
    for base in Game.__mro__:
        if base is object or base is Game:
            continue
        module = inspect.getmodule(base)
        if module is None or not module.__name__.startswith("duel."):
            continue
        for name, line in _self_attrs(inspect.getsource(base)):
            assert name not in forbidden, f"{module.__name__}:{line}: self.{name} — фасад/адаптер"
        source = inspect.getsource(base)
        for call in ast.walk(ast.parse(source)):
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                    and call.func.id in ("getattr", "setattr", "hasattr") and len(call.args) >= 2
                    and isinstance(call.args[0], ast.Name) and call.args[0].id == "self"
                    and isinstance(call.args[1], ast.Constant) and call.args[1].value in forbidden):
                raise AssertionError(f"{module.__name__}: {call.func.id}(self, {call.args[1].value!r})")


def test_mro_classes_have_no_shared_members():
    """Иначе «какая версия метода работала» зависит от порядка базовых классов."""
    import collections
    seen = collections.defaultdict(list)
    for base in Game.__mro__:
        if base is object:
            continue
        for name, value in vars(base).items():
            if name.startswith("__"):
                continue
            if callable(value) or isinstance(value, (property, staticmethod, classmethod)):
                seen[name].append(base.__name__)
    shared = {name: owners for name, owners in seen.items() if len(owners) > 1}
    assert not shared, shared
