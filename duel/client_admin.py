"""Админ-меню сервера: загрузка обученных сетей из assets/ai и удаление их с сервера.

Экран доступен только аккаунту papanja (сервер присылает admin в auth/lobby). Сети уходят кусками
base64 — сообщение не длиннее 64 КБ, как у повторов. Список серверных сетей приходит сообщением bots.

A11-2b: это объект, а не примесь `Game`. Состояние — поля `Admin`; зависимости — конструктором:
сеть, окно, UI, стек экранов, `away` (подключён ли игрок), `account_admin()` (вошёл ли админ),
`notify()` (уведомление лобби) и `sync_menu()` (пересобрать меню после Esc).
"""
import base64
from pathlib import Path

import pygame

from . import ai_policy
from .config import AMMO_COLOR, BG, BLUE, GREY, HEIGHT, WHITE, WIDTH
from .i18n import t

CHUNK = 48 * 1024


class Admin:
    """Список сетей на сервере, их загрузка кусками и удаление."""

    def __init__(self, net_session, app, ui, screen_stack, away, account_admin, notify, sync_menu):
        self.net_session = net_session
        self.app = app
        self.ui = ui
        self.screen_stack = screen_stack
        self.away = away
        self.account_admin = account_admin
        self.notify = notify
        self.sync_menu = sync_menu
        self.list = []                    # строки: {"name", "local", "server", "size"}
        self.index = 0                    # выбранная строка
        self.back = "menu"                # куда вернуться по Esc
        self.uploading = None             # имя сети, которая грузится
        self.notice = None                # сообщение под списком

    def open(self):
        """Пункт «Админ»: только подключённый админ; иначе — понятная надпись."""
        if not self.account_admin() or not self.away.connected() or not self.net_session.lobby_conn:
            self.notify(t("admin.only_admin"))
            return
        self.back = "lobby" if self.screen_stack.name == "lobby" else "menu"
        self.index, self.uploading, self.notice = 0, None, None
        self.build()
        self.screen_stack.replace("admin")
        if self.net_session.lobby_conn:
            self.net_session.lobby_conn.send({"type": "admin_bots"})

    def build(self):
        """Строки: локальные сети из assets/ai и сети, которые уже лежат на сервере."""
        local = set(ai_policy.available())
        server = {b.get("name"): b for b in (self.net_session.lobby_bots or []) if isinstance(b, dict)}
        rows = []
        for name in sorted(local | set(server)):
            rows.append({"name": name, "local": name in local, "server": name in server,
                         "size": int((server.get(name) or {}).get("size") or 0)})
        self.list = rows
        self.index = max(0, min(self.index, len(rows) - 1)) if rows else 0

    def message(self, msg):
        """Ответы сервера: список сетей, итог загрузки/удаления, ошибка."""
        kind = msg.get("type")
        if kind == "bots":
            self.net_session.lobby_bots = [b for b in msg.get("list") or [] if isinstance(b, dict)]
            self.net_session.lobby_levels = [x for x in msg.get("levels") or [] if isinstance(x, str)] or \
                ["easy", "normal", "hard"]
            self.build()
        elif kind == "bot_uploaded":
            name = str(msg.get("name") or "")
            self.uploading = None
            self.notice = t("admin.uploaded_ok", name=name)
            self.net_session.lobby_conn.send({"type": "admin_bots"}) if self.net_session.lobby_conn else None
        elif kind == "bot_deleted":
            name = str(msg.get("name") or "")
            self.notice = t("admin.deleted_ok", name=name)
            self.net_session.lobby_conn.send({"type": "admin_bots"}) if self.net_session.lobby_conn else None
        elif kind == "bot_error":
            why = str(msg.get("error") or "data")
            self.uploading = None
            self.notice = t("admin.error", why=t("admin.err." + why))
            self.log(f"ошибка бота: {why}")

    def log(self, text):
        try:
            from .logs import log
            log.info("админ: %s", text)
        except Exception:
            pass

    def row(self):
        return self.list[self.index] if self.list else None

    def upload(self, row=None):
        """Прочитать локальную сеть из assets/ai и отправить её кусками."""
        row = row or self.row()
        if not row or not row.get("local") or not self.net_session.lobby_conn or self.uploading:
            return
        name = row["name"]
        try:
            raw = (Path(ai_policy.AI_DIR) / f"{name}.json").read_bytes()
        except OSError as e:
            self.notice = t("admin.error", why=str(e))
            return
        b64 = base64.b64encode(raw).decode()
        parts = [b64[i:i + CHUNK] for i in range(0, len(b64), CHUNK)]
        if not parts:
            self.notice = t("admin.error", why=t("admin.err.format"))
            return
        self.uploading = name
        self.notice = t("admin.uploading", name=name)
        for i, part in enumerate(parts):
            self.net_session.lobby_conn.send({"type": "bot_upload", "name": name, "i": i, "n": len(parts), "data": part})
        self.log(f"загружаю «{name}» ({len(raw)} байт, {len(parts)} частей)")

    def delete(self):
        row = self.row()
        if row and row.get("server") and self.net_session.lobby_conn:
            self.net_session.lobby_conn.send({"type": "bot_delete", "name": row["name"]})

    def click(self, i):
        if i != self.index:
            self.index = i
            return
        row = self.row()
        if row and row.get("local"):
            self.upload(row)

    def key(self, sc):
        n = len(self.list)
        if sc in (pygame.KSCAN_ESCAPE, pygame.KSCAN_BACKSPACE):
            self.screen_stack.replace(self.back)
            self.sync_menu()
        elif n and sc in (pygame.KSCAN_UP, pygame.KSCAN_W):
            self.index = (self.index - 1) % n
        elif n and sc in (pygame.KSCAN_DOWN, pygame.KSCAN_S):
            self.index = (self.index + 1) % n
        elif sc in (pygame.KSCAN_RETURN, pygame.KSCAN_KP_ENTER, pygame.KSCAN_SPACE):
            self.upload()
        elif sc == pygame.KSCAN_DELETE:
            self.delete()
        elif sc == pygame.KSCAN_R and self.net_session.lobby_conn:
            self.net_session.lobby_conn.send({"type": "admin_bots"})

    def draw(self):
        s = self.app.screen
        s.fill(BG)
        img = self.app.big.render(t("admin.title"), True, WHITE)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 48)))
        img = self.app.small.render(t("admin.subtitle"), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 88)))
        rows = self.list
        if not rows:
            img = self.app.font.render(t("admin.empty"), True, GREY)
            s.blit(img, img.get_rect(center=(WIDTH // 2, 220)))
        top, step, visible = 120, 34, 12
        first = max(0, min(self.index - visible // 2, len(rows) - visible)) if rows else 0
        for k, row in enumerate(rows[first:first + visible]):
            i = first + k
            rect = pygame.Rect(150, top + k * step, WIDTH - 300, 30)
            sel = i == self.index
            pygame.draw.rect(s, (36, 40, 56) if sel else (22, 25, 35), rect, border_radius=6)
            pygame.draw.rect(s, BLUE if sel else (60, 64, 80), rect, 2 if sel else 1, border_radius=6)
            self.ui.hit(rect, lambda i=i: self.click(i))
            status = t("admin.on_server") if row["server"] else \
                (t("admin.not_uploaded") if row["local"] else t("admin.server_only"))
            color = AMMO_COLOR if row["server"] else (GREY if row["local"] else (180, 120, 120))
            size = f"  ·  {row['size'] // 1024} КБ" if row["size"] else ""
            img = self.app.small.render(f"{row['name']}  —  {status}{size}", True, color)
            s.blit(img, img.get_rect(midleft=(rect.x + 10, rect.centery)))
        row = self.row()
        can_upload = bool(row and row.get("local") and not self.uploading)
        can_delete = bool(row and row.get("server") and not self.uploading)
        self.ui.button((WIDTH // 2 - 240, HEIGHT - 62), t("admin.upload"), self.upload,
                    w=180, color=AMMO_COLOR if can_upload else None)
        self.ui.button((WIDTH // 2, HEIGHT - 62), t("admin.delete"), self.delete,
                    w=180, color=(210, 120, 120) if can_delete else None)
        self.ui.button((WIDTH // 2 + 240, HEIGHT - 62), t("admin.back"),
                    lambda: self.screen_stack.replace(self.back), w=180)
        hint = t("admin.uploading", name=self.uploading) if self.uploading else t("admin.hint")
        img = self.app.small.render(hint, True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 100)))
        if self.notice:
            img = self.app.small.render(self.notice, True, AMMO_COLOR)
            s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 130)))
        pygame.display.flip()
