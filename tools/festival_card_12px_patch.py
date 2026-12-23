import argparse
import csv
import hashlib
import struct
from pathlib import Path

CONTEXT_FIELDS = ('card', 'ja', 'region', 'date')
FIELDS = (*CONTEXT_FIELDS, 'zh_tw', 'reference', 'status')
LEGACY_FIELDS = (*CONTEXT_FIELDS, 'v54_draft', *FIELDS[len(CONTEXT_FIELDS):])
SOURCE_SHA = '1505895473ea49796ba975c2956505afbf14936865e032cc3ae757f121aea753'
V54_SHA = '24d882befed7820832858188a4133c39f5fe5e83db9326ab147297c5a8b82355'
ROM_BASE = 0x08000000
CARD_TABLE = 0x131664
CARD_COUNT = 101
RENDERER_COUNT = 0x7AE050
FIRST_SLOT = 0x20
END_SLOT = 0x7F

CARD_REGIONS = dict(zip(
    ('ほっかいどう あおもりけん いわてけん みやぎけん あきたけん やまがたけん '
     'ふくしまけん いばらきけん とちぎけん ぐんまけん さいたまけん ちばけん '
     'とうきょうと かながわけん にいがたけん とやまけん いしかわけん '
     'ふくいけん やまなしけん ながのけん ぎふけん しずおかけん あいちけん '
     'みえけん しがけん きょうとふ おおさかふ ひょうごけん ならけん '
     'わかやまけん とっとりけん しまねけん おかやまけん ひろしまけん '
     'やまぐちけん とくしまけん かがわけん えひめけん こうちけん '
     'ふくおかけん さがけん ながさきけん くまもとけん おおいたけん '
     'みやざきけん かごしまけん おきなわけん したまち').split(),
    ('北海道 青森縣 岩手縣 宮城縣 秋田縣 山形縣 福島縣 茨城縣 栃木縣 群馬縣 '
     '埼玉縣 千葉縣 東京都 神奈川縣 新潟縣 富山縣 石川縣 福井縣 山梨縣 長野縣 '
     '岐阜縣 靜岡縣 愛知縣 三重縣 滋賀縣 京都府 大阪府 兵庫縣 奈良縣 和歌山縣 '
     '鳥取縣 島根縣 岡山縣 廣島縣 山口縣 德島縣 香川縣 愛媛縣 高知縣 福岡縣 '
     '佐賀縣 長崎縣 熊本縣 大分縣 宮崎縣 鹿兒島縣 沖繩縣 下町').split(), strict=True))
GLYPHS = {0x20: ' ', 0x21: '!', 0x2F: '/', 0x3A: ':', 0x3B: ';', 0x3F: '?', 0x40: '@'}
GLYPHS.update(enumerate('0123456789', 0x30))
GLYPHS.update(enumerate('ABCDEFGHIJKLMNOPQRSTUVWXYZ', 0x41))
GLYPHS.update(enumerate(
    '\u3092\u3042\u3044\u3046\u3048\u304a\u304b\u304d\u304f\u3051\u3053\u3055\u3057\u3059\u305b\u305d'
    '\u305f\u3061\u3064\u3066\u3068\u306a\u306b\u306c\u306d\u306e\u306f\u3072\u3075\u3078\u307b\u307e'
    '\u307f\u3080\u3081\u3082\u3084\u3086\u3088\u3089\u308a\u308b\u308c\u308d\u308f\u3093\u304c\u304e'
    '\u3050\u3052\u3054\u3056\u3058\u305a\u305c\u305e\u3060\u3062\u3065\u3067\u3069\u3070\u3073\u3076'
    '\u3079\u307c\u3071\u3074\u3077\u307a\u307d\u3041\u3043\u3045\u3047\u3049\u3083\u3085\u3087\u3063'
    '\u30f2\u30a2\u30a4\u30a6\u30a8\u30aa\u30ab\u30ad\u30af\u30b1\u30b3\u30b5\u30b7\u30b9\u30bb\u30bd'
    '\u30bf\u30c1\u30c4\u30c6\u30c8\u30ca\u30cb\u30cc\u30cd\u30ce\u30cf\u30d2\u30d5\u30d8\u30db\u30de'
    '\u30df\u30e0\u30e1\u30e2\u30e4\u30e6\u30e8\u30e9\u30ea\u30eb\u30ec\u30ed\u30ef\u30f3\u30ac\u30ae'
    '\u30b0\u30b2\u30b4\u30b6\u30b8\u30ba\u30bc\u30be\u30c0\u30c2\u30c5\u30c7\u30c9\u30d0\u30d3\u30d6'
    '\u30d9\u30dc\u30d1\u30d4\u30d7\u30da\u30dd\u30a1\u30a3\u30a5\u30a7\u30a9\u30e3\u30e5\u30e7\u30c3', 0x60))


def read_word(rom, offset):
    return struct.unpack_from('<I', rom, offset)[0]


def decode_card_text(rom, pointer):
    address = read_word(rom, pointer) - ROM_BASE
    raw = rom[address:rom.index(0, address)]
    parts = []
    index = 0
    while index < len(raw):
        value = raw[index]
        index += 1
        if value == 0x05 and index < len(raw) and raw[index] >= 0x80:
            parts.append(f'<05 {raw[index]:02X}>')
            index += 1
        else:
            parts.append(GLYPHS.get(value, f'<{value:02X}>'))
    return ''.join(parts)


def card_details(source, record):
    region, date = decode_card_text(source, record + 28).split('<0A>')
    date = date.strip().replace('<05 AE><05 AF><05 AC>', '舊曆正月')
    if date.startswith('<05 AE>れき'):
        date = '農曆' + date.removeprefix('<05 AE>れき').replace('<05 AC>', '/').replace('<05 AD>', '')
    for token, char in ((0xAC, '月'), (0xAD, '日'), (0x93, '初'), (0x87, '上'),
                        (0xAA, '中'), (0x88, '下'), (0xAB, '旬')):
        date = date.replace(f'<05 {token:02X}>', char)
    if '<' in date:
        raise ValueError(f'unknown festival date: {date}')
    return CARD_REGIONS[region], date


def glyphs(path, characters, size=12, *, strict=True):
    text = path.read_text(encoding='ascii')
    if f'FAMILY_NAME "Fusion Pixel {size}px Mono zh_TW"\n' not in text:
        raise ValueError(f'expected the Fusion Pixel {size} px monospaced zh-TW BDF')
    wanted = {ord(char) for char in characters} - {32}
    result = {' ': (size // 2, ())}
    for block in text.split('\nSTARTCHAR ')[1:]:
        header, _, bitmap = block.partition('\nBITMAP\n')
        fields = dict(line.split(' ', 1) for line in header.splitlines()[1:] if ' ' in line)
        code = int(fields.get('ENCODING', -1))
        if code not in wanted:
            continue
        width, height, left, bottom = map(int, fields['BBX'].split())
        advance, _ = map(int, fields['DWIDTH'].split())
        rows = bitmap.split('\nENDCHAR', 1)[0].splitlines()
        top = 12 - bottom - height
        if not (0 <= left <= advance - width and 0 <= top <= 16 - height and len(rows) == height):
            if strict:
                raise ValueError(f'unsupported glyph metrics for U+{code:04X}')
            continue
        pixels = []
        for row, bits in enumerate(rows):
            value = int(bits, 16)
            pixels.extend((left + col, top + row) for col in range(width)
                          if value & (1 << (len(bits) * 4 - 1 - col)))
        result[chr(code)] = (advance, pixels)
    if strict and wanted != {ord(char) for char in result if char != ' '}:
        raise ValueError('the BDF is missing a required festival glyph')
    return result


def encode_band(pixels, patterns):
    columns = (max(row.bit_length() for row in pixels) + 7) // 8
    rows = []
    for top in range(0, len(pixels), 8):
        row = []
        for column in range(columns):
            pattern = tuple(int(f'{(bits >> (column * 8)) & 255:08b}'[::-1], 2)
                            for bits in pixels[top:top + 8])
            if not any(pattern):
                row.append(b' ')
                continue
            slot = patterns.setdefault(pattern, FIRST_SLOT + len(patterns))
            if slot >= END_SLOT:
                raise ValueError('dialogue exceeds the available extended font slots')
            row.append(bytes((0x40 + slot,)))
        rows.append(b''.join(row))
    return b'\x0a'.join(rows)


def tile_bytes(rows):
    return bytes(0x11 + (row >> bit & 1) + ((row >> (bit - 1) & 1) << 4)
                 for glyph in rows for row in glyph for bit in (7, 5, 3, 1))


def append_aligned(target, payload):
    target.extend(b'\xff' * (-len(target) % 4))
    address = ROM_BASE + len(target)
    target.extend(payload)
    return address


def install_bank(target, bank, tiles):
    count, table = struct.unpack_from('<II', target, RENDERER_COUNT)
    if not 0 <= bank < count or len(tiles) > (END_SLOT - FIRST_SLOT) * 32:
        raise ValueError('invalid font bank assignment')
    struct.pack_into('<II', target, table - ROM_BASE + bank * 8,
                     append_aligned(target, tiles), 0x04000000 | len(tiles) // 4)


def reference_rows(original):
    if hashlib.sha256(original).hexdigest() != SOURCE_SHA:
        raise ValueError('expected the v53 ROM as the original art reference')
    yield from native_rows(original)


def native_rows(original):
    for number in range(1, CARD_COUNT + 1):
        record = CARD_TABLE + (number - 1) * 36
        japanese = decode_card_text(original, record + 24).replace('<2D>', 'ー')
        region, date = card_details(original, record)
        yield dict(zip(FIELDS, (f'{number:03}', japanese, region, date, '', '', 'pending')))


def read_review(sheet, original, preview):
    return validate_review(sheet, reference_rows(original), preview)


def validate_review(sheet, expected_rows, preview=False):
    with sheet.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, delimiter='\t')
        if tuple(reader.fieldnames or ()) not in (FIELDS, LEGACY_FIELDS):
            raise ValueError('unexpected festival review columns')
        rows = list(reader)
    for actual, expected in zip(rows, expected_rows, strict=True):
        card = expected['card']
        if None in actual or any(actual[field] is None for field in FIELDS):
            raise ValueError(f'card {card}: invalid festival review row')
        if any(actual[field] != expected[field] for field in CONTEXT_FIELDS):
            raise ValueError(f'card {card}: original context changed')
        name, status = actual['zh_tw'], actual['status']
        if not name or not name.isprintable() or name != name.strip():
            raise ValueError(f'card {card}: expected a plain Chinese name')
        if status not in ('pending', 'reviewed') or (status == 'reviewed' and not actual['reference'].strip()):
            raise ValueError(f'card {card}: invalid review status or missing reference')
        if not preview and status != 'reviewed':
            raise ValueError(f'card {card}: human review pending; use --preview only for layout testing')
    return rows


def line_pixels(text, font, width):
    rows = [0] * 16
    advance = 0
    for char in text:
        step, dots = font[char]
        for column, row in dots:
            rows[row] |= 1 << (advance + column)
        advance += step
    if not any(rows) or max(row.bit_length() for row in rows) > width:
        raise ValueError(f'12 px text does not fit {width} px: {text}')
    top = next(index for index, row in enumerate(rows) if row)
    bottom = max(index for index, row in enumerate(rows) if row)
    ink = rows[top:bottom + 1]
    if len(ink) > 12:
        raise ValueError(f'12 px text exceeds 12 active pixel rows: {text}')
    return [0] * (12 - len(ink)) + ink


def bank_marker(bank):
    return bytes((5, 0x7F, 0x40 + bank // 64, 0x40 + bank % 64))


def build_patch(source, original, font_path, rows):
    if hashlib.sha256(source).hexdigest() != V54_SHA:
        raise ValueError('expected the v54 ROM')
    if read_word(source, 0x168748) != read_word(original, 0x168748):
        raise ValueError('festival art base changed')
    if source[0x445C:0x4462] != bytes.fromhex('0a210a220523') or source[0x430E] != 0:
        raise ValueError('expected the v54 album layout')
    count, table = struct.unpack_from('<II', source, RENDERER_COUNT)
    table -= ROM_BASE
    target = bytearray(source)
    old_banks = set()
    for index in range(len(rows)):
        record = CARD_TABLE + index * 36
        target[record + 16:record + 24] = original[record + 16:record + 24]
        for field in (24, 28):
            point = read_word(source, record + field) - ROM_BASE
            marker = source[point:point + 4]
            if marker[:2] != b'\x05\x7f' or not all(0x40 <= value <= 0x7F for value in marker[2:]):
                raise ValueError('expected v54 festival font references')
            old_banks.add((marker[2] - 0x40) * 64 + marker[3] - 0x40)
    banks = iter(bank for bank in range(count) if (bank in old_banks and bank_marker(bank) not in original)
                 or (source[table + bank * 8:table + bank * 8 + 8] == bytes(8)
                     and bank_marker(bank) not in source))
    return render_cards(target, font_path, rows, banks)


def render_cards(target, font_path, rows, banks):
    lines = [(int(row['card']), f"{row['card']}：{row['zh_tw']}", row['region'], row['date']) for row in rows]
    font = glyphs(font_path, ''.join(title + region + date for _, title, region, date in lines))
    patterns = {}
    records = []

    def flush():
        bank = next(banks, None)
        if bank is None:
            raise ValueError('no free festival font banks')
        marker = bank_marker(bank)
        install_bank(target, bank, tile_bytes(patterns))
        for pointer, text in records:
            struct.pack_into('<I', target, pointer, append_aligned(target, marker + text + b'\0'))

    for number, title, region, date in lines:
        record = CARD_TABLE + (number - 1) * 36
        title = [0, 0] + line_pixels(title, font, 192) + [0, 0]
        info = line_pixels(region, font, 64) + line_pixels(date, font, 64)
        unique = {}
        encode_band(title, unique)
        encode_band(info, unique)
        if len(patterns.keys() | unique.keys()) > END_SLOT - FIRST_SLOT:
            flush()
            patterns, records = {}, []
        records.extend((record + field, encode_band(pixels, patterns))
                       for field, pixels in ((24, title), (28, info)))
    flush()
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def main():
    parser = argparse.ArgumentParser(description='Restore native festival title art and build a 12 px Chinese card viewer.')
    commands = parser.add_subparsers(dest='command', required=True)
    review = commands.add_parser('review')
    for path in ('original', 'sheet'):
        review.add_argument(path, type=Path)
    build = commands.add_parser('build')
    for path in ('source', 'original', 'font', 'sheet', 'output'):
        build.add_argument(path, type=Path)
    build.add_argument('--preview', action='store_true')
    args = parser.parse_args()
    original = args.original.read_bytes()
    if args.command == 'review':
        rows = list(reference_rows(original))
        with args.sheet.open('x', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, FIELDS, delimiter='\t')
            writer.writeheader()
            writer.writerows(rows)
    else:
        rows = read_review(args.sheet, original, args.preview)
        output = build_patch(args.source.read_bytes(), original, args.font, rows)
        with args.output.open('xb') as stream:
            stream.write(output)


if __name__ == '__main__':
    main()