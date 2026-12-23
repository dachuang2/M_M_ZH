import re
import struct
from collections import defaultdict

import festival_card_12px_patch as cards


FONT_START = 0x800000
FONT_LIMIT = 0x810000
GLYPH_SIZE = 28
MARKER = b'\x05\x7e'
MAX_WIDTH = 144
TOKEN = re.compile(r'<(?:VWF|[0-9A-F]{2}(?: [0-9A-F]{2})?|G:[0-9A-F]{4}|%[ds])>|[^<>%\r\n]')
DIRECTION_CATEGORY = 'vwf-direction'
MASK_PART_CATEGORY = 'mask-part'
CHARACTER_NAME_CATEGORY = 'character-name'
KAPPA_NAME_KEY = 'character-name-163ead'
KAPPA_NAME_ADDRESS = 0x163EAD
KAPPA_NAME_POINTER = 0x4CA84
NAME_TABLE = 0x820DC8
NAME_TABLE_END = 0x821558
NAME_TABLE_POINTER = 0x8219C4
CHARACTER_NAMES = {
    'character-name-163e86': (0x821264, '貧窮神'),
    'character-name-163e8d': (0x82126C, '小貧乏神'),
    'character-name-163e94': (0x821274, '貧窮神王'),
    'character-name-163e9c': (0x82127C, '天邪鬼'),
    'character-name-163ea3': (0x821284, '福神'),
    'character-name-163ea9': (0x82128C, '笨拙龍'),
    'character-name-163eb3': (0x821294, '桃超人'),
    'character-name-163eba': (0x82129C, '佩佩佩人'),
    'character-name-163ed2': (0x8212B4, '飯糰村的村長'),
    'character-name-163ede': (0x8212BC, '迷路的吉吉'),
}
NATIVE_STORY_CATEGORY = 'native-story-dialogue'
NATIVE_STORY_KEY = 'story-15bb9d'
NATIVE_STORY_POINTER = 0x15C628
NATIVE_STORY_ADDRESS = 0x15BB9A
MASK_PART_POINTER = 0x9A54
MASK_PARTS = dict(zip((f'mask-part-{part}' for part in ('hair', 'mouth', 'nose', 'eyes', 'eyebrows', 'outline')),
                      ('頭髮', '嘴巴', '鼻子', '眼睛', '眉毛', '臉部輪廓'), strict=True))
DIRECTIONS = {
    'direction-north': ('北', (0x23AF4, 0x13AA04)),
    'direction-south': ('南', (0x23B60, 0x13AA08)),
}


def glyph_data(advance, pixels):
    rows = [0] * 12
    for column, row in pixels:
        if 2 <= row < 14 and 0 <= column < 16:
            rows[row - 2] |= 1 << column
    return struct.pack('<H12HH', advance, *rows, 0)


def load_font(path, source):
    text = path.read_text(encoding='ascii')
    characters = ''.join(chr(int(code)) for code in re.findall(r'^ENCODING (\d+)$', text, re.MULTILINE))
    font = {char: glyph_data(*values) for char, values in cards.glyphs(path, characters, 10, strict=False).items()}
    names = defaultdict(list)
    for char, glyph in font.items():
        if not (0x20 <= ord(char) <= 0x7E):
            names[glyph].append(char)
    table = []
    for offset in range(FONT_START, FONT_LIMIT - GLYPH_SIZE + 1, GLYPH_SIZE):
        glyph = source[offset:offset + GLYPH_SIZE]
        if glyph == b'\xff' * GLYPH_SIZE:
            break
        if not 0 < glyph[0] <= 16 or glyph[1] or glyph[-2:] != b'\0\0':
            raise ValueError(f'unexpected v55 VWF glyph at {offset:#x}')
        table.append(glyph)
    if len(table) <= 95:
        raise ValueError('missing v55 VWF font table')
    return font, names, table


def decode_record(source, address, names, table):
    index = address
    parts = []
    while index - address < 0x280:
        value = source[index]
        following = source[index + 1]
        if value == 0:
            if source[index - 1] != 9:
                raise ValueError('missing VWF frame end')
            return ''.join(parts), index
        if source[index:index + 2] == MARKER:
            parts.append('<VWF>')
            index += 2
        elif value == 6:
            parts.append(f'<06 {following:02X}>')
            index += 2
        elif value in (9, 10):
            parts.append(f'<{value:02X}>')
            index += 1
        elif value == 0x25 and following in b'ds':
            parts.append(f'<%{chr(following)}>')
            index += 2
        elif value in (0x25, 0x3C, 0x3E):
            parts.append(f'<{value:02X}>')
            index += 1
        elif 0x20 <= value <= 0x7E:
            parts.append(chr(value))
            index += 1
        elif 0x80 <= value <= 0xBF and 0x40 <= following <= 0x7F:
            glyph_id = 95 + (value - 0x80) * 64 + following - 0x40
            if glyph_id >= len(table):
                raise ValueError('unknown VWF glyph ID')
            candidates = names[table[glyph_id]]
            parts.append(candidates[0] if len(candidates) == 1 else f'<G:{glyph_id:04X}>')
            index += 2
        else:
            raise ValueError('unrecognized VWF control')
    raise ValueError('VWF record exceeds formatter limit')


def collect(source, font_path):
    font, names, table = load_font(font_path, source)
    pointers = defaultdict(list)
    for position, (word,) in enumerate(struct.iter_unpack('<I', source)):
        address = word - cards.ROM_BASE
        if not 0x400000 <= address < len(source) - 0x280 or source[address] != 9:
            continue
        if (source[address + 1:address + 3] == MARKER or
                (source[address + 1] == 6 and source[address + 3:address + 5] == MARKER)):
            pointers[address].append(position * 4)
    records = {}
    for address, refs in sorted(pointers.items()):
        try:
            text, end = decode_record(source, address, names, table)
        except ValueError:
            continue
        records[f'vwf-{address:06x}'] = (address, refs, text, end)
    if not records:
        raise ValueError('no v55 VWF records found')
    mask_table = cards.read_word(source, MASK_PART_POINTER) - cards.ROM_BASE
    if not 0x400000 <= mask_table <= len(source) - 4 * len(MASK_PARTS):
        raise ValueError('unexpected v55 mask parts table')
    fragments = {**DIRECTIONS, **{key: (text, (mask_table + index * 4,))
                 for index, (key, text) in enumerate(MASK_PARTS.items())}}
    if (source[0x3D670:0x3D678] != bytes.fromhex('0048004761198208')
            or struct.unpack_from('<III', source, 0x8219BC) != (0x08820000, 0x088208FF, 0x08820DC8)):
        raise ValueError('unexpected v55 character name formatter')
    for key, (pointer, text) in CHARACTER_NAMES.items():
        original_address = int(key.rsplit('-', 1)[1], 16)
        if cards.read_word(source, pointer - 4) != cards.ROM_BASE + original_address:
            raise ValueError(f'{key}: unexpected v55 character name reference')
        fragments[key] = (text, (pointer,))
    if (cards.read_word(source, KAPPA_NAME_POINTER) != cards.ROM_BASE + KAPPA_NAME_ADDRESS
            or cards.read_word(source, 0x4CA9C) != 0x08820889
            or not source[0x820889:].startswith(b'\x09\x05\x7e%s')
            or source[NAME_TABLE_END:NAME_TABLE_END + 8] != bytes(8)):
        raise ValueError('unexpected v55 black kappa name formatter')
    records[KAPPA_NAME_KEY] = (KAPPA_NAME_ADDRESS, (KAPPA_NAME_POINTER,), '', KAPPA_NAME_ADDRESS + 5)
    for key, (text, refs) in fragments.items():
        address = cards.read_word(source, refs[0]) - cards.ROM_BASE
        end = address + 2 * len(text)
        if not (0x400000 <= address <= end < len(source)
                and all(cards.read_word(source, pointer) == address + cards.ROM_BASE for pointer in refs)):
            raise ValueError(f'{key}: unexpected v55 fragment pointers')
        if source[end] != 0:
            raise ValueError(f'{key}: unexpected v55 fragment length')
        for character, (high, low) in zip(text, struct.iter_unpack('BB', source[address:end]), strict=True):
            glyph_id = 95 + (high - 0x80) * 64 + low - 0x40
            if not (0x80 <= high <= 0xBF and 0x40 <= low <= 0x7F and glyph_id < len(table)
                    and table[glyph_id] == font[character]):
                raise ValueError(f'{key}: unexpected v55 fragment glyph')
        records[key] = (address, refs, text, end)
    address = NATIVE_STORY_ADDRESS
    pointer = NATIVE_STORY_POINTER
    end = source.index(0, address + 3)
    if (struct.unpack_from('<III', source, pointer - 4) != (9, cards.ROM_BASE + address, 0x1A)
            or source[address:address + 4] != b'\x09\x06\0\x1b'
            or source[address + 3:end].count(b'\x09\x0a\x0a') != 1
            or source[end - 2:end] != b'\x1d\x09'):
        raise ValueError('unexpected v55 native story record')
    records[NATIVE_STORY_KEY] = (address, (pointer,), '', end)
    return records, font, table


def category(key):
    if key in CHARACTER_NAMES or key == KAPPA_NAME_KEY:
        return CHARACTER_NAME_CATEGORY
    if key == NATIVE_STORY_KEY:
        return NATIVE_STORY_CATEGORY
    if key in DIRECTIONS:
        return DIRECTION_CATEGORY
    if key in MASK_PARTS:
        return MASK_PART_CATEGORY
    return 'vwf-dialogue'


def parse(text):
    tokens = TOKEN.findall(text)
    if ''.join(tokens) != text:
        raise ValueError('unrecognized VWF token; keep the original controls')
    return tokens


def encode(text, original, font, table, lookup):
    tokens = parse(text)
    original_tokens = parse(original)
    if [token for token in tokens if token.startswith('<')] != [
            token for token in original_tokens if token.startswith('<')]:
        raise ValueError('order or count of VWF controls changed')
    output = bytearray()
    width = 0
    for token in tokens:
        if token == '<VWF>':
            output.extend(MARKER)
        elif token in ('<%d>', '<%s>'):
            output.extend(token[1:-1].encode('ascii'))
            width += (3 if token == '<%d>' else 8) * 10
        elif token.startswith('<') and not token.startswith('<G:'):
            raw = bytes.fromhex(token[1:-1])
            output.extend(raw)
            if raw in (b'\x09', b'\x0a'):
                width = 0
            elif raw[0] >= 0x20:
                width += table[raw[0] - 0x20][0]
        else:
            if token.startswith('<G:'):
                glyph_id = int(token[3:-1], 16)
            elif 0x20 <= ord(token) <= 0x7E:
                glyph_id = ord(token) - 0x20
            else:
                if token not in font:
                    raise ValueError(f'font does not contain {token!r}')
                glyph = font[token]
                glyph_id = lookup.get(glyph)
                if glyph_id is None:
                    glyph_id = len(table)
                    if FONT_START + (glyph_id + 1) * GLYPH_SIZE > FONT_LIMIT:
                        raise ValueError('not enough space for new glyphs')
                    lookup[glyph] = glyph_id
                    table.append(glyph)
            width += table[glyph_id][0]
            if glyph_id < 95:
                output.append(glyph_id + 0x20)
            else:
                high, low = divmod(glyph_id - 95, 64)
                output.extend((0x80 + high, 0x40 + low))
        if width > MAX_WIDTH:
            raise ValueError('VWF text exceeds 144 px on a line (including reserved formatter space)')
    if len(output) + 32 * output.count(b'%') > 0x280:
        raise ValueError('VWF dialogue exceeds formatter budget')
    return bytes(output)


def replace(source, changes, data):
    records, font, old_table = data
    name_changes = changes.keys() & (CHARACTER_NAMES.keys() | {KAPPA_NAME_KEY})
    if name_changes and any(key in changes and 0x820000 <= address < 0x8208FF and '<%s>' in text
                            for key, (address, _, text, _) in records.items() if key.startswith('vwf-')):
        raise ValueError('cannot edit character names together with the affected VWF %s dialogue templates')
    table = list(old_table)
    lookup = {glyph: index for index, glyph in reversed(list(enumerate(table))) if index >= 95}
    target = bytearray(source)
    kappa_name = None
    for key in records:
        if key not in changes:
            continue
        address, pointers, original, end = records[key]
        try:
            text = changes[key]
            if key in DIRECTIONS and (len(changes[key]) != 1 or not changes[key].isalpha()):
                raise ValueError('enter exactly one direction character')
            if key in MASK_PARTS or key in CHARACTER_NAMES or key == KAPPA_NAME_KEY:
                max_width = 50 if key == KAPPA_NAME_KEY else sum(font[char][0] for char in original)
                if (not text or not all(char.isalpha() and char in font for char in text)
                        or sum(font[char][0] for char in text) > max_width):
                    raise ValueError(f'enter a name no wider than {max_width} px')
            if key == NATIVE_STORY_KEY:
                pages = [page.split('<LINE>') for page in text.split('<WAIT_PAGE>')]
                if len(pages) != 2 or any(len(lines) != 2 or any(
                        not line.strip() or not line.isprintable() or any(char in line for char in '<>%')
                        for line in lines) for lines in pages):
                    raise ValueError('enter two pages separated by <WAIT_PAGE>, each with two lines separated by <LINE>')
                text = '<09><06 00><VWF>' + '<09><0A><0A><VWF>'.join('<0A><0A>'.join(lines) for lines in pages) + '<09>'
                original = text
            encoded = encode(text, original, font, table, lookup)
            if encoded == source[address:end]:
                continue
            replacement = cards.append_aligned(target, encoded + b'\0')
            if key == KAPPA_NAME_KEY:
                kappa_name = replacement
                continue
            for pointer in pointers:
                if cards.read_word(target, pointer) != cards.ROM_BASE + address:
                    raise ValueError('VWF pointer changed before replacement')
                struct.pack_into('<I', target, pointer, replacement)
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    if kappa_name is not None:
        mapping = bytes(target[NAME_TABLE:NAME_TABLE_END]) + struct.pack('<IIII', cards.ROM_BASE + KAPPA_NAME_ADDRESS, kappa_name, 0, 0)
        struct.pack_into('<I', target, NAME_TABLE_POINTER, cards.append_aligned(target, mapping))
    append_glyphs(target, old_table, table)
    target.extend(b'\xff' * (-len(target) % 0x10000))
    if len(target) > 0x2000000:
        raise ValueError('ROM exceeds GBA ROM space')
    return bytes(target)


def append_glyphs(target, original, table):
    start = FONT_START + len(original) * GLYPH_SIZE
    payload = b''.join(table[len(original):])
    if target[start:start + len(payload)] != b'\xff' * len(payload):
        raise ValueError('new VWF glyphs would overwrite existing ROM data')
    target[start:start + len(payload)] = payload