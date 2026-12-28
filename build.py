#!/usr/bin/env python3
"""Сборка шрифта Nordic Runes: glyphs/*.svg + kerning.json → fonts/

    pip3 install fonttools brotli skia-pathops
    python3 build.py

glyphs/       Один файл — один знак, масштаб как в svg/v03.svg. Высота холста 250: верх букв
              на y=36, базовая линия на y=214. Ширина холста — ширина знака вместе с отступами,
              то есть поля слева и справа задают расстояние до соседних букв.
kerning.json  Поправки к расстоянию в парах букв, цифр и знаков, в тех же единицах:
              "A": {"V": -15.5} придвигает V к A.
svg/v03.svg   Расстояния между буквами логотипа измеряются прямо здесь, они важнее kerning.json.
"""
import json
import re
from pathlib import Path

import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.misc.roundTools import otRound
from fontTools.misc.timeTools import timestampFromString
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.roundingPen import RoundingPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import SVGPath, parse_path
from fontTools.ttLib import TTFont, newTable

ROOT = Path(__file__).resolve().parent
FAMILY, STYLE, VERSION = 'Nordic Runes', 'Regular', '1.000'
PS_NAME = f'{FAMILY}-{STYLE}'.replace(' ', '')
# Дата постоянная, чтобы файлы шрифта менялись только вместе со знаками
DATE = timestampFromString('Tue Dec 29 00:00:00 2026')

EM = 1000
SCALE = 4        # одна единица svg — четыре единицы шрифта
BASELINE = 214   # базовая линия на холсте знака
CAP_HEIGHT = 178 * SCALE
SPACE = 62 * SCALE
# Над буквами и под базовой линией поровну места: строка стоит по центру кнопки или плашки
ASCENT = (EM + CAP_HEIGHT) // 2
DESCENT = EM - ASCENT

LOGO, LOGO_SVG = "HIKE'N'RIDE", ROOT / 'svg' / 'v03.svg'

DIGITS = 'zero one two three four five six seven eight nine'.split()

# Знаки препинания: имя файла → символы, которые он рисует. Апостроф в логотипе прямой,
# поэтому «умные» кавычки, которые подставляют редакторы, выглядят так же
SIGNS = {
    'period': '.', 'comma': ',', 'colon': ':', 'semicolon': ';', 'ellipsis': '…',
    'exclam': '!', 'question': '?', 'quotesingle': "'‘’", 'quotedbl': '"“”',
    'hyphen': '-\u2010\u2011', 'endash': '–\u2212', 'emdash': '—', 'periodcentered': '·', 'bullet': '•',
    'slash': '/', 'parenleft': '(', 'parenright': ')', 'plus': '+',
    'ampersand': '&', 'numbersign': '#', 'percent': '%', 'at': '@',
}


def read_glyph(file):
    """Контур знака в единицах шрифта и его ширина. Пересекающиеся фигуры сливаются"""
    width = float(re.search(r'viewBox="0 0 ([\d.]+) 250"', file.read_text(encoding='utf-8'))[1])
    outline = pathops.Path()
    SVGPath(str(file), transform=(SCALE, 0, 0, -SCALE, 0, BASELINE * SCALE)).draw(outline.getPen(glyphSet=None))
    outline.simplify(fix_winding=True)
    return outline, otRound(width * SCALE)


def read_glyphs():
    """Знаки по именам и таблица «символ → знак». Строчные буквы рисуются как заглавные"""
    glyphs = {'.notdef': read_glyph(ROOT / 'glyphs' / 'notdef.svg'), 'space': (pathops.Path(), SPACE)}
    cmap = {0x20: 'space', 0xA0: 'space'}
    for file in sorted((ROOT / 'glyphs').glob('*.svg')):
        if file.stem == 'notdef':
            continue
        name = DIGITS[int(file.stem)] if file.stem.isdigit() else file.stem
        glyphs[name] = read_glyph(file)
        for char in SIGNS.get(file.stem) or file.stem + file.stem.lower():
            cmap[ord(char)] = name
    return glyphs, cmap


def left_edge(outline):
    return otRound(outline.bounds[0]) if len(list(outline.segments)) else 0


def logo_kerning(glyphs, cmap):
    """Поправки, с которыми набранный логотип ложится буква в букву на svg/v03.svg"""
    names = [cmap[ord(char)] for char in LOGO]
    edges = []
    for d in re.findall(r'<path d="([^"]+)"', LOGO_SVG.read_text(encoding='utf-8')):
        pen = BoundsPen(None)
        parse_path(d, pen)
        edges.append(pen.bounds[0] * SCALE)
    assert len(edges) == len(names), f'В {LOGO_SVG.name} не {len(names)} контуров, а {len(edges)}'

    pairs = {}
    x = edges[0] - left_edge(glyphs[names[0]][0])
    for prev, name, edge in zip(names, names[1:], edges[1:]):
        x += glyphs[prev][1]
        pairs[prev, name] = otRound(edge - left_edge(glyphs[name][0]) - x)
        x += pairs[prev, name]
    return pairs


def kerning(glyphs, cmap):
    table = json.loads((ROOT / 'kerning.json').read_text(encoding='utf-8'))
    pairs = {(cmap[ord(a)], cmap[ord(b)]): otRound(value * SCALE) for a, row in table.items() for b, value in row.items()}
    return {**pairs, **logo_kerning(glyphs, cmap)}


def draw(outline, width, is_ttf):
    if is_ttf:
        pen = TTGlyphPen(None)
        outline.draw(RoundingPen(Cu2QuPen(pen, max_err=1, reverse_direction=True)))
        return pen.glyph()
    pen = T2CharStringPen(width, None)
    outline.draw(RoundingPen(pen))
    return pen.getCharString()


def build(glyphs, cmap, pairs, is_ttf):
    fb = FontBuilder(EM, isTTF=is_ttf)
    fb.setupGlyphOrder(list(glyphs))
    fb.setupCharacterMap(cmap)
    shapes = {name: draw(outline, width, is_ttf) for name, (outline, width) in glyphs.items()}
    if is_ttf:
        fb.setupGlyf(shapes)
        # хинтинга нет: сглаживать во всех размерах
        fb.font['gasp'] = newTable('gasp')
        fb.font['gasp'].gaspRange = {0xFFFF: 0x000A}
    else:
        fb.setupCFF(PS_NAME, {'FullName': f'{FAMILY} {STYLE}', 'FamilyName': FAMILY, 'Weight': STYLE}, shapes, {})
    fb.setupHorizontalMetrics({name: (width, left_edge(outline)) for name, (outline, width) in glyphs.items()})
    fb.setupHorizontalHeader(ascent=ASCENT, descent=-DESCENT, lineGap=0)
    fb.setupNameTable({
        'familyName': FAMILY, 'styleName': STYLE, 'fullName': f'{FAMILY} {STYLE}', 'psName': PS_NAME,
        'version': f'Version {VERSION}', 'uniqueFontIdentifier': f'{VERSION};{PS_NAME}',
    })
    fb.setupOS2(
        version=4,
        sTypoAscender=ASCENT, sTypoDescender=-DESCENT, sTypoLineGap=0, usWinAscent=ASCENT, usWinDescent=DESCENT,
        sCapHeight=CAP_HEIGHT, sxHeight=CAP_HEIGHT, usWeightClass=400,
        fsType=0,                # встраивать можно без ограничений
        fsSelection=0b11000000,  # начертание Regular, межстрочный интервал — из sTypo*
    )
    fb.setupPost(underlinePosition=-80, underlineThickness=60)
    fb.updateHead(fontRevision=float(VERSION), created=DATE, modified=DATE)
    fb.addOpenTypeFeatures('feature kern {\n%s\n} kern;' % '\n'.join(
        f'  pos {a} {b} {value};' for (a, b), value in sorted(pairs.items()) if value))
    fb.font['OS/2'].recalcAvgCharWidth(fb.font)
    fb.font['OS/2'].recalcUnicodeRanges(fb.font)
    fb.font['OS/2'].recalcCodePageRanges(fb.font)
    fb.font.recalcTimestamp = False
    return fb.font


def main():
    glyphs, cmap = read_glyphs()
    pairs = kerning(glyphs, cmap)
    out = ROOT / 'fonts'
    out.mkdir(exist_ok=True)
    build(glyphs, cmap, pairs, is_ttf=False).save(out / f'{PS_NAME}.otf')
    build(glyphs, cmap, pairs, is_ttf=True).save(out / f'{PS_NAME}.ttf')
    web = TTFont(out / f'{PS_NAME}.ttf', recalcTimestamp=False)
    web.flavor = 'woff2'
    web.save(out / f'{PS_NAME}.woff2')
    print(f'{FAMILY} {VERSION}: знаков {len(glyphs)}, символов {len(cmap)}, пар кернинга {len(pairs)}')
    for file in sorted(out.glob(f'{PS_NAME}.*')):
        print(f'  fonts/{file.name}  {file.stat().st_size / 1024:.1f} КБ')


if __name__ == '__main__':
    main()
