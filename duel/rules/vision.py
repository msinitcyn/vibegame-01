"""Видимость: дым. Внутрь дыма видно, только зайдя в то же облако (магам, мобам, стражам, ястребу)."""


class VisionRules:

    def smoke_hides(self, x, y, team):
        """Точка в дыму, где нет никого из команды team (как кусты: внутри одного облака видят друг друга)."""
        for sm in self.smokes:
            if sm.under(x, y) and not any(q.team == team and q.dead_at is None and sm.under(q.x, q.y)
                                          for q in self.players):
                return True
        return False

    def smoke_between(self, a, b):
        """b в дыму, а a — не в том же облаке: снаружи в дым не видно (мобам, стражам, ястребу) — надо зайти."""
        return any(sm.under(b.x, b.y) and not sm.under(a.x, a.y) for sm in self.smokes)
