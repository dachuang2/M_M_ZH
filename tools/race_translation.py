import struct

import festival_card_12px_patch as cards


DESTINATIONS = (
    '桃太郎的家', '啟程村', '喀嚓喀嚓村', '飯糰村', '貧窮村', '花咲村', '金太郎村', '浦島村',
    '龍宮城', '睡太郎村', '冰之塔', '微笑村', '希望之都', '兔龜村', '竹取村', '鬼島',
    '疾行仙人庵', '卡片仙人庵', '六角仙人庵', '飛燕仙人庵', '兄弟洞窟',
)
FLIGHT_HELP = (
    '這是爺爺和奶奶<LINE>住的家喔！', '這裡會教你<LINE>各式各樣的規矩！',
    '兔子和狸貓<LINE>和睦相處的村莊！', '愛祭典的村長和甚八<LINE>就住在這個村子！',
    '貧窮神住在這裡，<LINE>是個不太一樣的村子！', '可靠的夥伴小狗<LINE>就住在這個村子！',
    '心地善良又力大無窮的<LINE>金太郎住在這個村子！', '心地善良的浦島<LINE>就住在這個村子！',
    '美麗的乙姬<LINE>住在這座海底宮殿！', '睡太郎整年都在睡，<LINE>就住在這個雪國村莊！',
    '夜叉姬住在<LINE>這座巨大的高塔！', '這個村子的居民<LINE>個個都愛講冷笑話！',
    '這座城裡總是<LINE>舉辦盛大的祭典！', '這個村子以<LINE>龜兔賽跑聞名！',
    '美麗的輝夜姬<LINE>靜靜地住在這個村子！', '從前令人害怕的閻魔王<LINE>就住在這座島上！',
)
RACE_OPTIONS = ('查看預測說明', '查看賽跑說明', '開始遊戲')
MENU_GROUPS = (
    ('flight-name', 0x130760, DESTINATIONS, 8, 72, 0),
    ('flight-help', 0x1307B4, FLIGHT_HELP, 10, 144, 0x80000000),
    ('race-option', 0x32170, RACE_OPTIONS, 10, 72, 0),
)
MENU_LIMIT = 0x800
RACERS = ('兔中王 爆進兔 月兔 可疑兔 巴特兔 麻煩兔 兔野健二 高飛兔 兔野大地 解悶兔 '
          '兔芭蕉 宗佐兔 兔之錦 織莉兔 小惠兔 成田龜 閃電龜 龜次郎 不會吧龜 龜隆 '
          '喀麥龜 龜帝山 鉤拳龜 夠了龜 梅之龜 劍山龜 約克龜 龜之姿 慢慢龜 龜崎').split()
NAME_LAYOUTS = ((0x3E3F50, 3), (0x3E3F54, 1), (0x3E3F58, 6), (0x3E3A4C, 8))
RACE_LABELS = (
    ('race-time', '時間', 0x3E3A44, 24, 8),
    ('race-exit', '退出', 0x3E3B6C, 40, 6),
    ('race-start', '開始', 0x3E3BAC, 40, 6),
)
CATEGORIES = {group[0] for group in MENU_GROUPS} | {'race-comment', 'race-name', 'race-label'}


def menu_entries():
    for category, start, texts, size, width, flag in MENU_GROUPS:
        for index, text in enumerate(texts):
            yield (f'{category}-{index + 1:02d}', category, start + index * 4, text, size, width, flag)


def comment_entries(original, worksheet):
    for index, pointer in enumerate(range(0x4D118, 0x4D1B8, 4), 1):
        address = cards.read_word(original, pointer) - cards.ROM_BASE
        text = worksheet[f'rom-{address:06x}']['zh_tw']
        for token, char in (('<05 80><05 81><05 82>', '桃太郎'), ('<1B>', '「'), ('<1D>', '」'),
                            ('<0D>', '…'), ('<0E>', '～'), ('<0A><0A>', '<LINE>')):
            text = text.replace(token, char)
        yield (f'race-comment-{index:02d}', 'race-comment', pointer, text, 10, 144, 0)


def graphic_entries():
    for index, name in enumerate(RACERS):
        yield f'race-name-{index + 1:02d}', 'race-name', name, 40, index, NAME_LAYOUTS
    for key, text, pointer, width, baseline in RACE_LABELS:
        yield key, 'race-label', text, width, 0, ((pointer, baseline),)


def name_text_entries():
    for index, name in enumerate(RACERS):
        yield f'race-name-{index + 1:02d}', 'race-name', 0x4CB00 + index * 28, name, 8, 40, 0


def render_label(text, font_path, width):
    if not text.strip() or not text.isprintable() or '<' in text or '>' in text or len(text) * 8 > width:
        raise ValueError(f'expected a plain 8 px label at most {width // 8} characters long')
    chars = list(dict.fromkeys(text))
    font = cards.glyphs(font_path, chars, 8)
    glyphs = []
    for char in chars:
        pixels = [0] * 8
        for column, row in font[char][1]:
            if not (0 <= column < 8 and 5 <= row < 13):
                raise ValueError('glyph exceeds the 8 px grid')
            pixels[row - 5] |= 0x80 >> column
        glyphs.append(tuple(pixels))
    return bytes(0x40 + cards.FIRST_SLOT + chars.index(char) for char in text), cards.tile_bytes(glyphs)


def replace_menus(source, changes, font8, font10, text_band, comments=()):
    entries = (*menu_entries(), *comments, *name_text_entries())
    if not any(key in changes for key, *_ in entries):
        return source
    target = bytearray(source)
    count, table = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    table -= cards.ROM_BASE
    for key, _, pointer, original, size, width, flag in entries:
        if key not in changes:
            continue
        try:
            def render(text):
                if size == 8:
                    return render_label(text, font8, width)
                if text.count('<LINE>') != original.count('<LINE>'):
                    raise ValueError('keep the v55 line count')
                patterns = {}
                encoded = text_band(text, font10, patterns, width)
                return encoded, cards.tile_bytes(patterns)

            address = cards.read_word(source, pointer) - cards.ROM_BASE
            previous = source[address:source.index(0, address)]
            marker = previous[:4]
            if marker[:2] != b'\x05\x7f' or not all(64 <= value < 128 for value in marker[2:]):
                raise ValueError('unexpected v55 menu record')
            bank = (marker[2] - 64) * 64 + marker[3] - 64
            if bank >= count:
                raise ValueError('unexpected v55 menu bank')
            entry = table + bank * 8
            tile_addr, header = struct.unpack_from('<II', source, entry)
            tile_addr -= cards.ROM_BASE
            old_encoded, old_tiles = render(original)
            if (previous[4:] != old_encoded or source[tile_addr:tile_addr + len(old_tiles)] != old_tiles
                    or header != flag | 0x04000000 | len(old_tiles) // 4):
                raise ValueError('menu baseline does not match v55 ROM')
            encoded, tiles = render(changes[key])
            if flag and len(tiles) > MENU_LIMIT:
                raise ValueError('font bank would extend into the existing tilemap')
            struct.pack_into('<II', target, entry, cards.append_aligned(target, tiles),
                             flag | 0x04000000 | len(tiles) // 4)
            struct.pack_into('<I', target, pointer,
                             cards.append_aligned(target, marker + encoded + b'\0'))
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def graphic_label(text, font_path, width, baseline):
    if not text.strip() or not text.isprintable() or '<' in text or '>' in text:
        raise ValueError('expected a plain one-line race label')
    glyphs = cards.glyphs(font_path, text, 10)
    pixels = set()
    cursor = 0
    for char in text:
        advance, dots = glyphs[char]
        for column, row in dots:
            x, y = cursor + column, row - 5 + baseline
            if not (0 <= x < width and 0 <= y < 16):
                raise ValueError(f'race label exceeds {width} x 16 pixels')
            pixels.add((x, y))
        cursor += advance
    return bytes(0x11 + ((tile_x + column, row) in pixels) + 16 * ((tile_x + column + 1, row) in pixels)
                 for tile_y in (0, 8) for tile_x in range(0, width, 8)
                 for row in range(tile_y, tile_y + 8) for column in range(0, 8, 2))


def replace_graphics(source, changes, font10):
    if not any(key in changes for key, *_ in graphic_entries()):
        return source
    target = bytearray(source)
    for key, _, original, width, index, layouts in graphic_entries():
        if key not in changes:
            continue
        try:
            stride = width * 8
            for pointer, baseline in layouts:
                address = cards.read_word(source, pointer) - cards.ROM_BASE + index * stride
                if source[address:address + stride] != graphic_label(original, font10, width, baseline):
                    raise ValueError(f'graphic baseline does not match v55 at {pointer:#x}')
                target[address:address + stride] = graphic_label(changes[key], font10, width, baseline)
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    return bytes(target)