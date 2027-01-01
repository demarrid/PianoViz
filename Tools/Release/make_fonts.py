"""Make the interface fonts in Content/Fonts from the files their makers publish.

Every one may be given away with Vision, and its licence lies beside it:

    HankenGrotesk-Regular.ttf, HankenGrotesk-SemiBold.ttf  Hanken Grotesk, SIL OFL 1.1
    Jost-Regular.ttf, Jost-SemiBold.ttf      two weights of Jost*, with closer lines, SIL Open Font License 1.1
    Tinos-Regular.ttf, -Italic.ttf, -Bold.ttf  the Latin part, for words printed in the music, SIL Open Font License 1.1
    SortsMillGoudy-Regular.ttf, -Italic.ttf  unchanged, SIL Open Font License 1.1
    VisionIcons.ttf                          the icons Vision uses, from Fluent UI System Icons, MIT licence

The icons keep the character codes the code already used, so a glyph is still written "\\uE768" for Play.
The results are in Git. Run this only to add an icon or to take a newer version:

    python Tools/Release/make_fonts.py folder-with-the-downloads

It needs fonttools, and these files in that folder:

    github.com/google/fonts, ofl/hankengrotesk: HankenGrotesk[wght].ttf and OFL.txt as HankenGrotesk-OFL.txt
    github.com/google/fonts, ofl/jost:             Jost[wght].ttf, and OFL.txt as Jost-OFL.txt
    github.com/google/fonts, ofl/sortsmillgoudy:   SortsMillGoudy-Regular.ttf, SortsMillGoudy-Italic.ttf, and OFL.txt as SortsMillGoudy-OFL.txt
    github.com/google/fonts, ofl/tinos:         Tinos-Regular.ttf, Tinos-Italic.ttf, Tinos-Bold.ttf, and OFL.txt as Tinos-OFL.txt
    github.com/microsoft/fluentui-system-icons:    fonts/FluentSystemIcons-Regular.ttf and .json, -Filled.ttf and .json, and LICENSE
"""
import json
import shutil
import sys
from pathlib import Path

from fontTools import subset
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

FONTS = Path(__file__).resolve().parents[2] / 'Content/Fonts'

# Code: (name in Fluent UI System Icons, filled or not)
ICONS = {
    0xE706: ('weather_sunny', 0), 0xE70D: ('chevron_down', 0), 0xE710: ('add', 0), 0xE711: ('dismiss', 0),
    0xE713: ('settings', 0), 0xE714: ('video', 0), 0xE71A: ('stop', 1), 0xE71B: ('link', 0),
    0xE72C: ('arrow_clockwise', 0), 0xE72E: ('lock_closed', 0), 0xE734: ('star', 0), 0xE735: ('star', 1),
    0xE738: ('subtract', 0), 0xE73E: ('checkmark', 0), 0xE74D: ('delete', 0), 0xE74E: ('save', 0),
    0xE765: ('keyboard', 0), 0xE767: ('speaker_2', 0), 0xE768: ('play', 1), 0xE769: ('pause', 1),
    0xE76C: ('chevron_right', 0), 0xE785: ('lock_open', 0), 0xE790: ('color', 0), 0xE7A7: ('arrow_undo', 0),
    0xE7B3: ('eye', 0), 0xE7BA: ('warning', 0), 0xE7C8: ('circle', 1), 0xE7C9: ('tap_single', 0),
    0xE896: ('arrow_download', 0), 0xE8A5: ('document', 0), 0xE8AC: ('rename', 0), 0xE8D6: ('music_note_2', 0),
    0xE8E5: ('folder_open', 0), 0xE8EE: ('arrow_repeat_all', 0), 0xE8F1: ('library', 0), 0xE946: ('info', 0),
    0xE9D2: ('data_area', 0), 0xEA39: ('error_circle', 0), 0xECCA: ('circle', 0), 0xECCB: ('radio_button', 1),
}


def icons(source, target):
    size, rise = 2048, 0
    faces = []
    for kind in ('Regular', 'Filled'):
        font = TTFont(source / f'FluentSystemIcons-{kind}.ttf')
        faces.append((font, font.getGlyphSet(), font.getBestCmap(), json.loads((source / f'FluentSystemIcons-{kind}.json').read_text())))
    order, glyphs, widths, codes = ['.notdef'], {'.notdef': TTGlyphPen(None).glyph()}, {'.notdef': (size, 0)}, {}
    for code, (name, filled) in ICONS.items():
        font, shapes, cmap, names = faces[filled]
        key = next(k for s in (20, 24) for k in [f'ic_fluent_{name}_{s}_{"filled" if filled else "regular"}'] if k in names)
        glyph = f'uni{code:04X}'
        scale = size / font['head'].unitsPerEm
        pen = TTGlyphPen(None)
        shape = shapes[cmap[names[key]]]
        # Fluent sets its icons on the whole em from the baseline up. Segoe's sit a little lower, which the buttons expect.
        shape.draw(TransformPen(Cu2QuPen(pen, .5) if 'CFF ' in font else pen, (scale, 0, 0, scale, 0, rise - size * .1)))
        order.append(glyph)
        glyphs[glyph] = pen.glyph()
        widths[glyph] = (round(shape.width * scale), 0)
        codes[code] = glyph
    build = FontBuilder(size, isTTF=True)
    build.setupGlyphOrder(order)
    build.setupCharacterMap(codes)
    build.setupGlyf(glyphs)
    table = build.font['glyf']
    build.setupHorizontalMetrics({k: (w, table[k].xMin if table[k].numberOfContours else 0) for k, (w, _) in widths.items()})
    build.setupHorizontalHeader(ascent=round(size * .9), descent=-round(size * .1))
    build.setupNameTable({'familyName': 'Vision Icons', 'styleName': 'Regular', 'copyright': 'Copyright (c) 2020 Microsoft Corporation',
                          'licenseDescription': 'MIT. Made from Fluent UI System Icons. See VisionIcons-LICENSE.txt.'})
    build.setupOS2(sTypoAscender=round(size * .9), sTypoDescender=-round(size * .1), usWinAscent=size, usWinDescent=round(size * .2))
    build.setupPost()
    build.save(target / 'VisionIcons.ttf')
    shutil.copyfile(source / 'LICENSE', target / 'VisionIcons-LICENSE.txt')


def jost(source, target):
    for name, weight in (('Regular', 400), ('SemiBold', 600)):
        font = instantiateVariableFont(TTFont(source / 'Jost[wght].ttf'), {'wght': weight}, updateFontNames=True)
        # The lines of the original stand far apart for a button. These are close to the faces Vision was drawn with.
        for table, rise, fall in (('hhea', 'ascent', 'descent'), ('OS/2', 'sTypoAscender', 'sTypoDescender')):
            setattr(font[table], rise, round(.94 * font['head'].unitsPerEm))
            setattr(font[table], fall, -round(.26 * font['head'].unitsPerEm))
        font['hhea'].lineGap = font['OS/2'].sTypoLineGap = 0
        font['OS/2'].usWinAscent, font['OS/2'].usWinDescent = round(1.07 * font['head'].unitsPerEm), round(.375 * font['head'].unitsPerEm)
        font.save(target / f'Jost-{name}.ttf')
    shutil.copyfile(source / 'Jost-OFL.txt', target / 'Jost-OFL.txt')


def tinos(source, target):
    """The same widths as Times New Roman, which the page was spaced with."""
    options = subset.Options(layout_features=['kern', 'liga'], name_IDs=['*'], notdef_outline=True, hinting=False)
    for name in ('Regular', 'Italic', 'Bold'):
        font = TTFont(source / f'Tinos-{name}.ttf')
        part = subset.Subsetter(options)
        part.populate(unicodes=[*range(0x20, 0x250), *range(0x2010, 0x2040), 0x20AC, 0x2122, 0xFB01, 0xFB02])
        part.subset(font)
        font.save(target / f'Tinos-{name}.ttf')
    shutil.copyfile(source / 'Tinos-OFL.txt', target / 'Tinos-OFL.txt')


def hanken(source, target):
    """Static Hanken Grotesk faces for Slate; verify fixed-width digits."""
    for name, weight in (('Regular', 400), ('SemiBold', 600)):
        font = instantiateVariableFont(TTFont(source / 'HankenGrotesk[wght].ttf'), {'wght': weight}, updateFontNames=True)
        cmap = font.getBestCmap()
        widths = {font['hmtx'].metrics[cmap[ord(d)]][0] for d in '0123456789'}
        if len(widths) != 1:
            raise ValueError('Hanken Grotesk digits must have equal widths')
        font.save(target / f'HankenGrotesk-{name}.ttf')
    shutil.copyfile(source / 'HankenGrotesk-OFL.txt', target / 'HankenGrotesk-OFL.txt')

if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1])
    hanken(folder, FONTS)
    icons(folder, FONTS)
    jost(folder, FONTS)
    tinos(folder, FONTS)
    for file in ('SortsMillGoudy-Regular.ttf', 'SortsMillGoudy-Italic.ttf', 'SortsMillGoudy-OFL.txt'):
        shutil.copyfile(folder / file, FONTS / file)
