"""Катящийся шар-моб: 8 кадров качения (через 45°) из одной картинки с неподвижным светом и каплями.

    .venv/bin/python tools/mob_roll.py art/generated/mobs/01.png art/generated/mobs/01_roll --rot45 art/generated/mobs/01_rot45.png

Шар — круг по площади фигуры; всё за его краем — капли (неподвижный слой поверх, не крутятся).
Начинка крутится: 90/180/270 — без потерь; 45° — готовая картинка (--rot45, поворот Retro Diffusion «rotate»
начинки <out>_content.png), 135/225/315 — она же, доворотом на 90°. Свет исходного шара (размытая яркость)
возвращается в каждый кадр; цвета сводятся к палитре исходной картинки.
"""
import argparse
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import numpy as np  # noqa: E402
import pygame  # noqa: E402


def to_arr(s):
    rgb = pygame.surfarray.array3d(s).astype(float)            # (w, h, 3)
    a = pygame.surfarray.array_alpha(s).astype(float)
    return rgb, a


def to_surf(rgb, a):
    s = pygame.Surface(rgb.shape[:2], pygame.SRCALPHA)
    pygame.surfarray.blit_array(s, np.clip(rgb, 0, 255).astype(np.uint8))
    pa = pygame.surfarray.pixels_alpha(s)
    pa[:] = np.clip(a, 0, 255).astype(np.uint8)
    del pa
    return s


def blur(m, r):
    """Размытие квадратным окном (2r+1), края — повтор."""
    out = m.copy()
    for axis in (0, 1):
        p = np.pad(out, [(r, r) if i == axis else (0, 0) for i in range(2)], mode="edge")
        c = np.cumsum(p, axis=axis)
        c = np.concatenate([np.zeros_like(np.take(c, [0], axis=axis)), c], axis=axis)
        n = out.shape[axis]
        out = (np.take(c, range(2 * r + 1, 2 * r + 1 + n), axis=axis) - np.take(c, range(0, n), axis=axis)) / (2 * r + 1)
    return out


def centered(img, size, center):
    """Картинку img — на холст size так, чтобы центр её непрозрачной части попал в center."""
    bb = img.get_bounding_rect()
    out = pygame.Surface(size, pygame.SRCALPHA)
    out.blit(img, (round(center[0] - (bb.x + bb.w / 2)), round(center[1] - (bb.y + bb.h / 2))))
    return out


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("src")
    a.add_argument("out")
    a.add_argument("--rot45", default=None, help="начинка, повёрнутая на 45° (по часовой); нет — только 4 кадра")
    a.add_argument("--light", type=int, default=6, help="радиус размытия карты света, пикс")
    o = a.parse_args(argv)
    pygame.init()
    src = pygame.image.load(o.src)
    W, H = src.get_size()
    rgb, al = to_arr(src)
    solid = al > 0
    ys, xs = np.nonzero(solid.T)                              # строки, столбцы
    # круг шара: центр — по самой массивной части (без висящих капель), радиус — по площади
    mask = pygame.mask.from_surface(src)
    main_comp = max(mask.connected_components(), key=lambda c: c.count())
    cx, cy = main_comp.centroid()
    radius = (main_comp.count() / np.pi) ** 0.5
    X, Y = np.meshgrid(np.arange(W), np.arange(H), indexing="ij")
    inside = (X - cx) ** 2 + (Y - cy) ** 2 <= (radius + 0.5) ** 2
    drips = solid & ~inside
    content = src.copy()
    for x, y in zip(*np.nonzero(drips)):
        content.set_at((x, y), (0, 0, 0, 0))
    # капли по отдельности: форма относительно верхней точки (где капля касается шара)
    dmask = pygame.mask.Mask((W, H))
    for x, y in zip(*np.nonzero(drips)):
        dmask.set_at((int(x), int(y)))
    shapes = []
    for comp in dmask.connected_components():
        if comp.count() < 2:
            continue
        pts = [(x, y) for y in range(H) for x in range(W) if comp.get_at((x, y))]
        top = min(pts, key=lambda p: p[1])
        shapes.append([(x - top[0], y - top[1], src.get_at((x, y))) for x, y in pts])
    pygame.image.save(content, o.out + "_content.png")

    # карта света исходного шара: размытая яркость внутри круга
    crgb, calpha = to_arr(content)
    lum = crgb @ np.array([0.3, 0.59, 0.11])
    inner = calpha > 0
    light = blur(np.where(inner, lum, lum[inner].mean()), o.light)
    pal = np.array(sorted({tuple(c) for c in crgb[inner].astype(int)}), dtype=float)

    def relight(frame):
        """Свет как у исходного шара: яркость кадра × (свет исходный / свет повёрнутый), цвета — к палитре."""
        frgb, fa = to_arr(frame)
        fin = fa > 0
        flum = frgb @ np.array([0.3, 0.59, 0.11])
        flight = blur(np.where(fin, flum, flum[fin].mean() if fin.any() else 0), o.light)
        k = np.clip(light / np.maximum(flight, 1), 0.6, 1.6)[..., None]
        fixed = frgb * k
        flat = fixed[fin]
        d = ((flat[:, None, :] - pal[None, :, :]) ** 2 * np.array([0.3, 0.59, 0.11])).sum(-1)
        fixed[fin] = pal[d.argmin(1)]
        return to_surf(fixed, np.where(fin, 255, 0))

    rots = {0: content}
    for q in (1, 2, 3):
        rots[90 * q] = pygame.transform.rotate(content, -90 * q)          # по часовой — катится вправо
    if o.rot45:
        r45 = centered(pygame.image.load(o.rot45), (W, H), (cx, cy))
        for q in range(4):
            rots[45 + 90 * q] = pygame.transform.rotate(r45, -90 * q)
    rng = np.random.default_rng(7)                            # расстановка капель по кадрам — постоянная

    def drip(frame, i):
        """Капли стекают с боков — от крайних левой и правой точек шара (иногда ближе к низу), над землёй;
        в кадре то две справа и одна слева, то наоборот."""
        order = rng.permutation(len(shapes))
        right = set(order[: (len(shapes) + 1) // 2] if i % 2 == 0 else order[: len(shapes) // 2])
        ground = cy + radius - 2                              # ниже — не свисает (над землёй)
        for k, shape in enumerate(shapes):
            deg = rng.uniform(5, 50)                          # угол ниже горизонтали от бокового края
            t = np.radians(deg if k in right else 180 - deg)
            ex, ey = cx + (radius - 1) * np.cos(t), cy + (radius - 1) * np.sin(t)
            for dx, dy, c in shape:
                X0, Y0 = int(round(ex + dx)), int(round(ey + dy))
                if 0 <= X0 < W and 0 <= Y0 <= ground:
                    frame.set_at((X0, Y0), c)

    for i, ang in enumerate(sorted(rots)):                    # качение вбок: поворот в плоскости
        frame = centered(rots[ang], (W, H), (cx, cy)) if ang else content
        frame = relight(frame)
        drip(frame, i)
        pygame.image.save(frame, f"{o.out}{i}.png")

    # качение вверх/вниз: внутренность шара (без контура и края) сдвигается по кругу вниз — глаза и пасти уезжают
    # вниз и выныривают сверху; контур, свет и капли на месте
    inset = 3                                                 # столько пикселей края не двигается
    inr = radius - inset
    top, span = cy - inr, 2 * inr
    for i in range(8):
        shift = i * span / 8
        out = crgb.copy()
        for X in range(W):
            for Y in range(H):
                if (X - cx) ** 2 + (Y - cy) ** 2 > inr ** 2:
                    continue
                sy = int(round(top + (Y - top - shift) % span))
                if (X - cx) ** 2 + (sy - cy) ** 2 <= inr ** 2 and inner[X, sy]:
                    out[X, Y] = crgb[X, sy]
        frame = relight(to_surf(out, calpha))
        drip(frame, i + 3)
        pygame.image.save(frame, f"{o.out}v{i}.png")
    print(f"кадров: {len(rots)} вбок + 8 вверх/вниз; шар r={radius:.1f} центр=({cx},{cy}); капель: {int(drips.sum())} пикс")


if __name__ == "__main__":
    sys.exit(main())
