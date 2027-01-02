#!/usr/bin/env python3
"""Сборка шрифта Nordic Runes: glyphs/ + kerning.json → fonts/

    pip3 install fonttools brotli skia-pathops
    python3 build.py

glyphs/       Один файл — один знак, масштаб как в @misc/svg/v03.svg. Высота холста 250:
              верх букв на y=36, базовая линия на y=214. Ширина холста — ширина знака вместе
              с отступами, то есть поля слева и справа задают расстояние до соседних букв.
              Знак определяется по имени файла, папки нужны только для порядка.
              В letters-cyrillic лежат те русские буквы, которых нет в латинице:
              letters-latin/A.svg рисует и латинскую A, и русскую А.
              letters-latin/N.ss01.svg — второй вид буквы N, его включает стилистический
              набор ss01.
kerning.json  Поправки к расстоянию в парах букв, цифр и знаков, в тех же единицах:
              "A": {"V": -15.5} придвигает V к A. Общие буквы записаны латинскими.
              Второй вид берёт поправки основной буквы, Ё — поправки E, Й — поправки И.
              Где второму виду нужна своя, вместо буквы стоит имя файла: "L": {"O.ss02": -5.5}.
@misc/svg/    В v03.svg измеряются расстояния между буквами логотипа, они важнее kerning.json.
"""
import json
import re
from pathlib import Path
from unicodedata import normalize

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
FAMILY, STYLE, VERSION = 'Nordic Runes', 'Regular', '1.800'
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

LOGO, LOGO_SVG = "HIKE'N'RIDE", ROOT / '@misc' / 'svg' / 'v03.svg'

DIGITS = 'zero one two three four five six seven eight nine'.split()

# Русские буквы, которые рисует тот же знак, что и латинские
TWINS = dict(zip('ABCEHKMOPTX', 'АВСЕНКМОРТХ'))
# Точки и галочка над буквой соседям не мешают, поэтому поправки у этих букв общие
MARKED = {'Ё': 'E', 'Й': 'И'}

# Знаки препинания: имя файла → символы, которые он рисует. Апостроф в логотипе прямой,
# поэтому «умные» кавычки, которые подставляют редакторы, выглядят так же
SIGNS = {
    'period': '.', 'comma': ',', 'colon': ':', 'semicolon': ';', 'ellipsis': '…',
    'exclam': '!', 'question': '?', 'quotesingle': "'‘’", 'quotedbl': '"“”',
    'hyphen': '-\u2010\u2011', 'endash': '–\u2212', 'emdash': '—', 'periodcentered': '·', 'bullet': '•',
    'slash': '/', 'parenleft': '(', 'parenright': ')', 'plus': '+',
    'ampersand': '&', 'numbersign': '#', 'percent': '%', 'at': '@',
    'guillemotleft': '«', 'guillemotright': '»', 'numero': '№', 'ruble': '₽',
}

# Стилистические наборы: окончание имени файла → название набора в меню программ
SETS = {'ss01': 'Double diagonals', 'ss02': 'Othala O', 'ss03': 'Alternate T S 2 0 6'}


def read_glyph(file):
    """Контур знака в единицах шрифта и его ширина. Пересекающиеся фигуры сливаются"""
    width = float(re.search(r'viewBox="0 0 ([\d.]+) 250"', file.read_text(encoding='utf-8'))[1])
    outline = pathops.Path()
    SVGPath(str(file), transform=(SCALE, 0, 0, -SCALE, 0, BASELINE * SCALE)).draw(outline.getPen(glyphSet=None))
    outline.simplify(fix_winding=True)
    return outline, otRound(width * SCALE)


def stem(file):
    """Имя файла без расширения. Й и Ё бывают записаны в нём двумя символами: буква и значок над ней"""
    return normalize('NFC', file.stem)


def glyph_name(key):
    """Имя знака в шрифте по имени файла: A → A, Б → uni0411, 0 → zero, 0.ss03 → zero.ss03"""
    base, dot, style_set = key.partition('.')
    name = DIGITS[int(base)] if base.isdigit() else base if base.isascii() else f'uni{ord(base):04X}'
    return name + dot + style_set


def read_glyphs():
    """Знаки по именам и таблица «символ → знак». Строчные буквы рисуются как заглавные"""
    glyphs = {'.notdef': read_glyph(ROOT / 'glyphs' / 'symbols' / 'notdef.svg'), 'space': (pathops.Path(), SPACE)}
    cmap = {0x20: 'space', 0xA0: 'space'}
    for file in sorted((ROOT / 'glyphs').rglob('*.svg'), key=stem):
        if file.stem == 'notdef':
            continue
        base, _, style_set = stem(file).partition('.')
        name = glyph_name(stem(file))
        glyphs[name] = read_glyph(file)
        if style_set:
            # Своего символа у второго вида нет, его подставляет набор
            assert style_set in SETS, f'{file.name}: набора {style_set} нет в SETS'
            continue
        chars = SIGNS.get(base) or base + TWINS.get(base, '')
        for char in chars + chars.lower():
            cmap[ord(char)] = name
    return glyphs, cmap


def left_edge(outline):
    return otRound(outline.bounds[0]) if len(list(outline.segments)) else 0


def logo_kerning(glyphs, cmap):
    """Поправки, с которыми буквы набранного логотипа стоят на тех же местах, что в @misc/svg/v03.svg"""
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
    def name(key):
        return cmap[ord(key)] if len(key) == 1 else glyph_name(key)

    table = json.loads((ROOT / 'kerning.json').read_text(encoding='utf-8'))
    pairs = {}
    for a, row in table.items():
        for b, value in row.items():
            pair = name(a), name(b)
            assert pair not in pairs, f'kerning.json: пара {a}{b} записана дважды — латинской и русской буквой'
            pairs[pair] = otRound(value * SCALE)
    pairs.update(logo_kerning(glyphs, cmap))

    looks = {}  # буква → все её виды, второй вид → только он сам
    for glyph in glyphs:
        looks.setdefault(glyph.partition('.')[0], []).append(glyph)
        looks.setdefault(glyph, [glyph])
    for marked, plain in MARKED.items():
        looks[name(plain)] += looks[name(marked)]
    # Пары второго вида идут после общих и перекрывают их
    result = {}
    for (a, b), value in sorted(pairs.items(), key=lambda pair: sum('.' in glyph for glyph in pair[0])):
        result.update({(x, y): value for x in looks[a] for y in looks[b]})
    return {pair: value for pair, value in result.items() if value}


def features(glyphs, pairs):
    """Наборы и кернинг на языке OpenType"""
    def feature(tag, lines):
        return '\n'.join([f'feature {tag} {{', *lines, f'}} {tag};'])

    # aalt — общий список замен: из него программы узнают, какие ещё виды есть у выделенной буквы
    code = [feature('aalt', [f'feature {tag};' for tag in SETS])]
    for tag, title in SETS.items():
        swaps = [f'sub {name.partition(".")[0]} by {name};' for name in glyphs if name.endswith(f'.{tag}')]
        code.append(feature(tag, [f'featureNames {{ name "{title}"; }};', *swaps]))
    code.append(feature('kern', [f'pos {a} {b} {value};' for (a, b), value in sorted(pairs.items())]))
    return '\n'.join(code)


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
    fb.addOpenTypeFeatures(features(glyphs, pairs))
    fb.font['OS/2'].recalcAvgCharWidth(fb.font)
    fb.font['OS/2'].recalcUnicodeRanges(fb.font)
    fb.font['OS/2'].recalcCodePageRanges(fb.font)
    # Из-за кириллицы пересчёт не ставит отметку о латинице, а без неё Word может подменить шрифт
    fb.font['OS/2'].ulCodePageRange1 |= 1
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
