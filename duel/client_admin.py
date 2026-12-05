"""Админ-меню сервера: загрузка обученных сетей из assets/ai и удаление их с сервера.

Экран доступен только аккаунту papanja (сервер присылает admin в auth/lobby). Сети уходят кусками
base64 — сообщение не длиннее 64 КБ, как у повторов. Список серверных сетей приходит сообщением bots.
"""
import base64
from pathlib import Path

import pygame

from . import ai_policy
from .config import AMMO_COLOR, BG, BLUE, GREY, HEIGHT, WHITE, WIDTH
from .i18n import t
from .screen_context import screen_method

CHUNK = 48 * 1024


class AdminMixin:
    @screen_method
    def open_admin(self):
        """Пункт «Админ»: только подключённый админ; иначе — понятная надпись."""
        if not self.account_admin or not self.away.connected() or not self.net_session.lobby_conn:
            self.notify(t("admin.only_admin"))
            return
        self.admin_back = "lobby" if self.state == "lobby" else "menu"
        self.admin_index, self.admin_uploading, self.admin_notice = 0, None, None
        self.admin_build()
        self.state = "admin"
        if self.net_session.lobby_conn:
            self.net_session.lobby_conn.send({"type": "admin_bots"})

    @screen_method
    def admin_build(self):
        """Строки: локальные сети из assets/ai и сети, которые уже лежат на сервере."""
        local = set(ai_policy.available())
        server = {b.get("name"): b for b in (self.net_session.lobby_bots or []) if isinstance(b, dict)}
        rows = []
        for name in sorted(local | set(server)):
            rows.append({"name": name, "local": name in local, "server": name in server,
                         "size": int((server.get(name) or {}).get("size") or 0)})
        self.admin_list = rows
        self.admin_index = max(0, min(self.admin_index, len(rows) - 1)) if rows else 0

    @screen_method
    def admin_message(self, msg):
        """Ответы сервера: список сетей, итог загрузки/удаления, ошибка."""
        kind = msg.get("type")
        if kind == "bots":
            self.net_session.lobby_bots = [b for b in msg.get("list") or [] if isinstance(b, dict)]
            self.net_session.lobby_levels = [x for x in msg.get("levels") or [] if isinstance(x, str)] or \
                ["easy", "normal", "hard"]
            self.admin_build()
        elif kind == "bot_uploaded":
            name = str(msg.get("name") or "")
            self.admin_uploading = None
            self.admin_notice = t("admin.uploaded_ok", name=name)
            self.net_session.lobby_conn.send({"type": "admin_bots"}) if self.net_session.lobby_conn else None
        elif kind == "bot_deleted":
            name = str(msg.get("name") or "")
            self.admin_notice = t("admin.deleted_ok", name=name)
            self.net_session.lobby_conn.send({"type": "admin_bots"}) if self.net_session.lobby_conn else None
        elif kind == "bot_error":
            why = str(msg.get("error") or "data")
            self.admin_uploading = None
            self.admin_notice = t("admin.error", why=t("admin.err." + why))
            self.log_admin(f"ошибка бота: {why}")

    @screen_method
    def log_admin(self, text):
        try:
            from .logs import log
            log.info("админ: %s", text)
        except Exception:
            pass

    @screen_method
    def admin_row(self):
        return self.admin_list[self.admin_index] if self.admin_list else None

    @screen_method
    def admin_upload(self, row=None):
        """Прочитать локальную сеть из assets/ai и отправить её кусками."""
        row = row or self.admin_row()
        if not row or not row.get("local") or not self.net_session.lobby_conn or self.admin_uploading:
            return
        name = row["name"]
        try:
            raw = (Path(ai_policy.AI_DIR) / f"{name}.json").read_bytes()
        except OSError as e:
            self.admin_notice = t("admin.error", why=str(e))
            return
        b64 = base64.b64encode(raw).decode()
        parts = [b64[i:i + CHUNK] for i in range(0, len(b64), CHUNK)]
        if not parts:
            self.admin_notice = t("admin.error", why=t("admin.err.format"))
            return
        self.admin_uploading = name
        self.admin_notice = t("admin.uploading", name=name)
        for i, part in enumerate(parts):
            self.net_session.lobby_conn.send({"type": "bot_upload", "name": name, "i": i, "n": len(parts), "data": part})
        self.log_admin(f"загружаю «{name}» ({len(raw)} байт, {len(parts)} частей)")

    @screen_method
    def admin_delete(self):
        row = self.admin_row()
        if row and row.get("server") and self.net_session.lobby_conn:
            self.net_session.lobby_conn.send({"type": "bot_delete", "name": row["name"]})

    @screen_method
    def admin_click(self, i):
        if i != self.admin_index:
            self.admin_index = i
            return
        row = self.admin_row()
        if row and row.get("local"):
            self.admin_upload(row)

    @screen_method
    def admin_key(self, sc):
        n = len(self.admin_list)
        if sc in (pygame.KSCAN_ESCAPE, pygame.KSCAN_BACKSPACE):
            self.state = self.admin_back
            self.sync_menu()
        elif n and sc in (pygame.KSCAN_UP, pygame.KSCAN_W):
            self.admin_index = (self.admin_index - 1) % n
        elif n and sc in (pygame.KSCAN_DOWN, pygame.KSCAN_S):
            self.admin_index = (self.admin_index + 1) % n
        elif sc in (pygame.KSCAN_RETURN, pygame.KSCAN_KP_ENTER, pygame.KSCAN_SPACE):
            self.admin_upload()
        elif sc == pygame.KSCAN_DELETE:
            self.admin_delete()
        elif sc == pygame.KSCAN_R and self.net_session.lobby_conn:
            self.net_session.lobby_conn.send({"type": "admin_bots"})

    @screen_method
    def draw_admin(self):
        s = self.app.screen
        s.fill(BG)
        img = self.app.big.render(t("admin.title"), True, WHITE)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 48)))
        img = self.app.small.render(t("admin.subtitle"), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 88)))
        rows = self.admin_list
        if not rows:
            img = self.app.font.render(t("admin.empty"), True, GREY)
            s.blit(img, img.get_rect(center=(WIDTH // 2, 220)))
        top, step, visible = 120, 34, 12
        first = max(0, min(self.admin_index - visible // 2, len(rows) - visible)) if rows else 0
        for k, row in enumerate(rows[first:first + visible]):
            i = first + k
            rect = pygame.Rect(150, top + k * step, WIDTH - 300, 30)
            sel = i == self.admin_index
            pygame.draw.rect(s, (36, 40, 56) if sel else (22, 25, 35), rect, border_radius=6)
            pygame.draw.rect(s, BLUE if sel else (60, 64, 80), rect, 2 if sel else 1, border_radius=6)
            self.ui.hit(rect, lambda i=i: self.admin_click(i))
            status = t("admin.on_server") if row["server"] else \
                (t("admin.not_uploaded") if row["local"] else t("admin.server_only"))
            color = AMMO_COLOR if row["server"] else (GREY if row["local"] else (180, 120, 120))
            size = f"  ·  {row['size'] // 1024} КБ" if row["size"] else ""
            img = self.app.small.render(f"{row['name']}  —  {status}{size}", True, color)
            s.blit(img, img.get_rect(midleft=(rect.x + 10, rect.centery)))
        row = self.admin_row()
        can_upload = bool(row and row.get("local") and not self.admin_uploading)
        can_delete = bool(row and row.get("server") and not self.admin_uploading)
        self.ui.button((WIDTH // 2 - 240, HEIGHT - 62), t("admin.upload"), self.admin_upload,
                    w=180, color=AMMO_COLOR if can_upload else None)
        self.ui.button((WIDTH // 2, HEIGHT - 62), t("admin.delete"), self.admin_delete,
                    w=180, color=(210, 120, 120) if can_delete else None)
        self.ui.button((WIDTH // 2 + 240, HEIGHT - 62), t("admin.back"), lambda: setattr(self, "state", self.admin_back),
                    w=180)
        hint = t("admin.uploading", name=self.admin_uploading) if self.admin_uploading else t("admin.hint")
        img = self.app.small.render(hint, True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 100)))
        if self.admin_notice:
            img = self.app.small.render(self.admin_notice, True, AMMO_COLOR)
            s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 130)))
        pygame.display.flip()
