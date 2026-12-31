"""Кладбище «Костяных рук»: надгробия и кресты → assets/sprites/graveyard.png и .json.

    .venv/bin/python tools/graveyard_props.py

Рисуются кодом (пиксель-арт 32×32): закруглённая плита, высокая плита с крестом, деревянный крест, сколотая плита.
Клиент расставляет их по полю рук случайно, без привязки к рукам (render/dark.gd, effects/bone_hands.json).
"""
import json
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "sprites")
SHAPES = ["round", "tall", "cross", "broken"]
BASE = (16, 28)                     # низ по середине — точка, которой спрайт ставится на землю
C=32
INK = (24, 20, 22, 255)             # контур
def outline(im):
    p=im.load(); w,h=im.size; pts=[]
    for y in range(h):
        for x in range(w):
            if p[x,y][3]==0 and any(0<=x+dx<w and 0<=y+dy<h and p[x+dx,y+dy][3] and p[x+dx,y+dy]!=INK for dx,dy in ((1,0),(-1,0),(0,1),(0,-1))):
                pts.append((x,y))
    for x,y in pts: p[x,y]=INK
    return im
def stone(shape):
    im=Image.new('RGBA',(C,C),(0,0,0,0)); d=ImageDraw.Draw(im)
    L,M,D=(150,148,158,255),(118,116,128,255),(86,84,96,255)
    if shape=='round':
        d.rectangle((9,12,22,28),fill=M); d.ellipse((9,5,22,18),fill=M)
        d.rectangle((9,12,10,28),fill=L); d.ellipse((9,5,13,12),fill=L)
        d.rectangle((20,12,22,28),fill=D)
        d.line((13,14,18,14),fill=D); d.line((13,17,18,17),fill=D); d.line((14,20,17,20),fill=D)
    elif shape=='tall':
        d.polygon([(11,9),(15,4),(16,4),(20,9),(20,28),(11,28)],fill=M)
        d.line((11,9,11,28),fill=L); d.line((20,9,20,28),fill=D)
        d.line((14,12,17,12),fill=D); d.line((15,10,15,15),fill=D)
    elif shape=='cross':
        W1,W2,W3=(150,108,70,255),(120,84,52,255),(92,62,38,255)
        d.rectangle((14,6,17,28),fill=W2); d.rectangle((9,11,22,13),fill=W2)
        d.line((14,6,14,28),fill=W1); d.line((9,11,22,11),fill=W1); d.line((17,6,17,28),fill=W3)
    elif shape=='broken':
        d.polygon([(9,14),(13,10),(17,12),(21,9),(22,28),(9,28)],fill=M)
        d.line((9,14,9,28),fill=L); d.line((22,10,22,28),fill=D); d.line((15,16,13,22),fill=D)
    # земля у основания
    d.rectangle((7,27,24,29),fill=(70,50,36,255)); d.line((8,27,23,27),fill=(96,70,48,255))
    return outline(im)


def main():
    sheet = Image.new("RGBA", (C * len(SHAPES), C))
    for i, s in enumerate(SHAPES):
        sheet.paste(stone(s), (i * C, 0))
    sheet.save(os.path.join(OUT, "graveyard.png"))
    with open(os.path.join(OUT, "graveyard.json"), "w") as f:
        json.dump({"size": C, "frames": {s: [i, 0] for i, s in enumerate(SHAPES)}, "base": list(BASE)}, f, indent=1)
        f.write("\n")
    print(f"graveyard: {len(SHAPES)} спрайта")


if __name__ == "__main__":
    main()
