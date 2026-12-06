"""A13-3: в `duel/` нет очевидно мёртвых методов (отчёт tools/dead_methods.py)."""


def test_no_dead_methods():
    from tools import dead_methods

    assert dead_methods.candidates() == []
