"""Draw Vision's mark, the fan of organ pipes beside the name in the header, as the program icon and the website's.
python Tools/Release/make_icon.py    needs Pillow"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
INK, IVORY, BRASS = '#211923', '#FFF3D8', '#FFB37E'
PIPES = [(15, IVORY), (27, BRASS), (40, BRASS), (31, BRASS), (21, IVORY)]      # as MainMenuWidget.cpp draws them


def mark(size):
    big = size*8 if size < 128 else size*4
    image = Image.new('RGBA', (big, big))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, big-1, big-1), big*.2, fill=INK)
    wide, gap = big*.105, big*.045
    x = (big-5*wide-4*gap)/2
    for height, colour in PIPES:
        tall = big*.62*height/40
        draw.rounded_rectangle((x, big*.81-tall, x+wide, big*.81), wide*.4, fill=colour)
        x += wide+gap
    return image.resize((size, size), Image.LANCZOS)


if __name__ == '__main__':
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    icon = ROOT/'Build/Windows/Application.ico'
    icon.parent.mkdir(parents=True, exist_ok=True)
    pictures = [mark(s) for s in sizes]
    pictures[-1].save(icon, sizes=[(s, s) for s in sizes], append_images=pictures[:-1])
    (ROOT/'docs/site').mkdir(parents=True, exist_ok=True)
    mark(256).save(ROOT/'docs/site/icon.png')
