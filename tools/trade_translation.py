import re
import struct

import festival_card_12px_patch as cards
import vwf_translation as vwf
from item_translation import HELP_TABLE, ORDINARY_LIST, SHARED_NAMES
from race_translation import render_label


CATEGORY = 'trade-name'
BUY_CATEGORY = 'shop-buy-name'
BUY_TABLE = 0x135BE0
INDEPENDENT_BUY = (*range(22, 25), *range(30, 47), *range(52, 65), 71, *range(74, 83))
SHARED_BUY = ((25, 26, 27, 28, 29, 47, 48, 49, 50, 51), (67, 68, 69, 70))
SHARED_BUY_CATEGORY = 'shop-buy-shared-name'
SPECIAL_CATEGORY = 'shop-special-name'
RICE_BUY_NAME = '\u9ec3\u7c73\u5718\u5b50'
SELL_TABLE = 0x135D2C
CONFIRM_LITERALS = (0x3E391C, 0x3E3944)
PRICE_ROW = re.compile(rb'([\x60-\xbe]+)( +)([0-9]+[\x60-\xbe])')
FIRST_CODE = 0x40 + cards.FIRST_SLOT


def entries(names):
    for index, name in enumerate(names, 1):
        if index not in SHARED_NAMES:
            yield f'trade-name-{index:02d}', index, name


def buy_entries(names):
    for index in INDEPENDENT_BUY:
        yield f'shop-buy-name-{index:02d}', index, names[index - 1]


def shared_buy_entries(names):
    for group in SHARED_BUY:
        for index in group:
            if index != 27:
                yield f'shop-buy-name-{index:02d}', index, names[index - 1]


def special_entries(names):
    yield 'shop-buy-name-27', 27, RICE_BUY_NAME
    yield 'shop-buy-name-72', 72, names[71]
    yield from synchronized_entries(names)


def synchronized_entries(names):
    for index in sorted(SHARED_NAMES):
        yield f'trade-name-{index:02d}', index, names[index - 1]


def read_record(source, pointer):
    address = cards.read_word(source, pointer) - cards.ROM_BASE
    if not 0 <= address < len(source):
        raise ValueError('invalid v55 trade record pointer')
    return source[address:source.index(0, address)]


def tile_at(tiles, code):
    offset = (code - FIRST_CODE) * 32
    if not 0 <= offset <= len(tiles) - 32:
        raise ValueError('invalid trade tile index')
    return tiles[offset:offset + 32]


def bank_data(source, directory, count, marker):
    if marker[:2] != b'\x05\x7f' or not all(64 <= value < 128 for value in marker[2:]):
        raise ValueError('unexpected v55 trade bank marker')
    bank = (marker[2] - 64) * 64 + marker[3] - 64
    if bank >= count:
        raise ValueError('invalid v55 trade bank index')
    entry = directory + bank * 8
    pointer, header = struct.unpack_from('<II', source, entry)
    start = pointer - cards.ROM_BASE
    size = (header & 0xFFFF) * 4
    if header & 0xFFFF0000 != 0x04000000 or size % 32 or not 0 <= start <= len(source) - size:
        raise ValueError('unexpected v55 trade bank layout')
    return entry, source[start:start + size]


def replace_sell(source, target, pointer, original, text, font, directory, count):
    record = read_record(source, pointer)
    marker = record[:4]
    if source.count(marker) != 1:
        raise ValueError('sell name bank is shared')
    entry, old_tiles = bank_data(source, directory, count, marker)
    fields = PRICE_ROW.fullmatch(record[4:])
    if fields is None:
        raise ValueError('unexpected v55 price row')
    old_label, padding, amount = fields.groups()
    width = len(old_label) + len(padding)
    old_codes, expected_tiles = render_label(original, font, width * 8)
    if (len(old_label) != len(old_codes)
            or any(tile_at(old_tiles, actual) != tile_at(expected_tiles, expected)
                   for actual, expected in zip(old_label, old_codes, strict=True))):
        raise ValueError('sell name baseline does not match v55 ROM')
    tile_at(old_tiles, amount[-1])
    label, tiles = render_label(text, font, min(8, width - 1) * 8)
    prefix_slots = min(old_label) - FIRST_CODE
    prefix = old_tiles[:prefix_slots * 32]
    if amount[-1] >= FIRST_CODE + prefix_slots:
        raise ValueError('price unit overlaps the item name slots')
    label = bytes(code + prefix_slots for code in label)
    tiles = prefix + tiles
    if len(tiles) > (cards.END_SLOT - cards.FIRST_SLOT) * 32:
        raise ValueError('sell name exceeds the trade font bank')
    struct.pack_into('<II', target, entry, cards.append_aligned(target, tiles), 0x04000000 | len(tiles) // 4)
    struct.pack_into('<I', target, pointer,
                     cards.append_aligned(target, marker + label.ljust(width) + amount + b'\0'))


def replace_buy(source, baseline, changes, font, names):
    entries = (*buy_entries(names), *synchronized_entries(names), ('shop-buy-name-72', 72, names[71]))
    selected = [(key, index, name) for key, index, name in entries if key in changes]
    if not selected:
        return source
    count, directory = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    directory -= cards.ROM_BASE
    target = bytearray(source)
    for key, index, original in selected:
        try:
            price_ptr, help_ptr = BUY_TABLE + index * 4, HELP_TABLE + index * 4
            price, help_record = (read_record(source, pointer) for pointer in (price_ptr, help_ptr))
            uses = 3 if index in SHARED_NAMES else 1
            for pointer, record, expected in ((price_ptr, price, uses), (help_ptr, help_record, 1)):
                marker = read_record(baseline, pointer)[:4]
                if record[:4] != marker or baseline.count(marker) != expected:
                    raise ValueError('buy name or help bank changed identity or is shared')
            if index == 72:
                lead, trail = help_record[2:4]
                help_index = (lead - 64) * 64 + trail - 64
                if not 0 <= help_index < count or not cards.read_word(source, directory + help_index * 8 + 4) & 0x80000000:
                    raise ValueError('ship ticket help must use a relocated bank')
                replace_sell(source, target, price_ptr, original, changes[key], font, directory, count)
                continue
            price_bank, price_tiles = bank_data(source, directory, count, price[:4])
            help_bank, help_tiles = bank_data(source, directory, count, help_record[:4])
            fields = PRICE_ROW.fullmatch(price[4:])
            if fields is None:
                raise ValueError('unexpected v55 buy price row')
            old_label, padding, amount = fields.groups()
            width = len(old_label) + len(padding)
            old_codes, expected = render_label(original, font, width * 8)
            label_start = min(old_label)
            slots = len(price_tiles) // 32
            if (sorted(old_label) != list(range(label_start, FIRST_CODE + slots))
                    or len(old_codes) != len(old_label)
                    or any(tile_at(price_tiles, actual) != tile_at(expected, code)
                           for actual, code in zip(old_label, old_codes, strict=True))):
                raise ValueError('buy name baseline does not match v55 ROM')
            if (not FIRST_CODE <= amount[-1] < label_start or not help_tiles.startswith(price_tiles)
                    or min((code for code in help_record[4:] if code >= FIRST_CODE), default=0)
                    != FIRST_CODE + slots):
                raise ValueError('buy name and help tiles do not share the expected prefix')
            text = changes[key]
            if not text.strip() or not text.isprintable() or any(char in text for char in '<>%'):
                raise ValueError('buy name requires plain text without control markers')
            encoded, tiles = render_label(text, font, min(8, width - 1) * 8)
            prefix_slots = label_start - FIRST_CODE
            new_price_tiles = price_tiles[:prefix_slots * 32] + tiles
            new_help_tiles = new_price_tiles + help_tiles[len(price_tiles):]
            if len(new_help_tiles) > max(0x800, len(help_tiles)):
                raise ValueError('buy name and help exceed the shared font bank capacity')
            shift = (len(new_price_tiles) - len(price_tiles)) // 32
            label = bytes(code + prefix_slots for code in encoded)
            detail = bytes(code + shift if code >= FIRST_CODE else code for code in help_record[4:])
            if uses == 3:
                sell_ptr = SELL_TABLE + index * 4
                list_ptr = cards.read_word(source, ORDINARY_LIST) - cards.ROM_BASE + index * 4
                sell, inventory = (read_record(source, pointer) for pointer in (sell_ptr, list_ptr))
                sell_fields = PRICE_ROW.fullmatch(sell[4:])
                if (sell[:4] != price[:4] or inventory != price[:4] + old_label or sell_fields is None
                        or sell_fields[1] != old_label or sell_fields[3][-1:] != amount[-1:]):
                    raise ValueError('buy, sell and inventory labels no longer share the expected tiles')
                sell_width = sell_fields.start(3)
                if len(label) >= sell_width:
                    raise ValueError('name exceeds the sell price column')
                for pointer, record in ((sell_ptr, sell[:4] + label.ljust(sell_width) + sell_fields[3]),
                                        (list_ptr, inventory[:4] + label)):
                    struct.pack_into('<I', target, pointer, cards.append_aligned(target, record + b'\0'))
            for pointer, bank, record, payload in (
                (price_ptr, price_bank, price[:4] + label.ljust(width) + amount, new_price_tiles),
                (help_ptr, help_bank, help_record[:4] + detail, new_help_tiles),
            ):
                struct.pack_into('<II', target, bank, cards.append_aligned(target, payload),
                                 0x04000000 | len(payload) // 4)
                struct.pack_into('<I', target, pointer, cards.append_aligned(target, record + b'\0'))
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def replace_shared_buy(source, baseline, changes, font, names):
    entries = (*shared_buy_entries(names), ('shop-buy-name-27', 27, RICE_BUY_NAME))
    edited = {index: (key, original, changes[key]) for key, index, original in entries
              if key in changes}
    if not edited:
        return source
    count, directory = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    directory -= cards.ROM_BASE
    target = bytearray(source)
    old_prefix = b''
    new_prefix = bytearray()
    slots = {}
    for group, marker_uses in zip(SHARED_BUY, (1, 4), strict=True):
        rows = []
        shared_tiles = None
        for index in group:
            price_ptr, help_ptr = BUY_TABLE + index * 4, HELP_TABLE + index * 4
            price, help_record = (read_record(source, pointer) for pointer in (price_ptr, help_ptr))
            for pointer, record, uses in ((price_ptr, price, marker_uses), (help_ptr, help_record, 1)):
                marker = read_record(baseline, pointer)[:4]
                if record[:4] != marker or baseline.count(marker) != uses:
                    raise ValueError(f'buy item {index}: unexpected shared bank marker')
            price_bank, price_tiles = bank_data(source, directory, count, price[:4])
            help_bank, help_tiles = bank_data(source, directory, count, help_record[:4])
            boundary = len(price_tiles) // 32
            if shared_tiles is None:
                shared_tiles = price_tiles
                if not old_prefix:
                    old_prefix = price_tiles[:7 * 32]
                    new_prefix.extend(old_prefix)
                    slots = {old_prefix[offset:offset + 32]: FIRST_CODE + offset // 32
                             for offset in range(0, len(old_prefix), 32)}
            if (price_tiles != shared_tiles or not price_tiles.startswith(old_prefix)
                    or not help_tiles.startswith(price_tiles)
                    or min((code for code in help_record[4:] if code >= FIRST_CODE), default=0)
                    != FIRST_CODE + boundary):
                raise ValueError(f'buy item {index}: unexpected shop bank layout')
            fields = PRICE_ROW.fullmatch(price[4:])
            if fields is None:
                raise ValueError(f'buy item {index}: unexpected price row')
            old_label, padding, amount = fields.groups()
            width = len(old_label) + len(padding)
            if not FIRST_CODE <= amount[-1] < FIRST_CODE + 7:
                raise ValueError(f'buy item {index}: unexpected currency tile')
            glyphs = [tile_at(price_tiles, code) for code in old_label]
            if index in edited:
                key, original, text = edited[index]
                try:
                    expected_codes, expected_tiles = render_label(original, font, width * 8)
                    if glyphs != [tile_at(expected_tiles, code) for code in expected_codes]:
                        raise ValueError('buy name baseline does not match v55 ROM')
                    if not text.strip() or not text.isprintable() or any(char in text for char in '<>%'):
                        raise ValueError('buy name requires plain text without control markers')
                    codes, tiles = render_label(text, font, min(8, width - 1) * 8)
                    glyphs = [tile_at(tiles, code) for code in codes]
                except ValueError as error:
                    raise ValueError(f'{key}: {error}') from error
            label = bytearray()
            for glyph in glyphs:
                if glyph not in slots:
                    slots[glyph] = FIRST_CODE + len(new_prefix) // 32
                    new_prefix.extend(glyph)
                label.append(slots[glyph])
            rows.append((price_ptr, price_bank, price[:4] + label.ljust(width) + amount,
                         help_ptr, help_bank, help_record, help_tiles))
        shift = (len(new_prefix) - len(shared_tiles)) // 32
        price_address = cards.append_aligned(target, new_prefix)
        for price_ptr, price_bank, price, help_ptr, help_bank, help_record, help_tiles in rows:
            new_help_tiles = new_prefix + help_tiles[len(shared_tiles):]
            if len(new_help_tiles) > max(0x800, len(help_tiles)):
                raise ValueError('shared shop names and help exceed the font bank capacity; shorten a name')
            detail = bytes(code + shift if code >= FIRST_CODE else code for code in help_record[4:])
            struct.pack_into('<II', target, price_bank, price_address, 0x04000000 | len(new_prefix) // 4)
            struct.pack_into('<I', target, price_ptr, cards.append_aligned(target, price + b'\0'))
            struct.pack_into('<II', target, help_bank, cards.append_aligned(target, new_help_tiles),
                             0x04000000 | len(new_help_tiles) // 4)
            struct.pack_into('<I', target, help_ptr,
                             cards.append_aligned(target, help_record[:4] + detail + b'\0'))
        old_prefix = shared_tiles
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def confirm_glyph_ids(record):
    index = 0
    while index < len(record):
        code = record[index]
        index += 1
        if 0x20 <= code <= 0x7E:
            yield code - 0x20
        elif 0x80 <= code <= 0xBF and index < len(record) and 0x40 <= record[index] <= 0x7F:
            yield 95 + (code - 0x80) * 64 + record[index] - 0x40
            index += 1
        else:
            raise ValueError('invalid VWF trade name')


def replace_confirmation(source, target, pointer, original, text, font, table, lookup):
    old_ids = list(confirm_glyph_ids(read_record(source, pointer)))
    if (len(old_ids) != len(original) or any(glyph_id >= len(table) or table[glyph_id] != font[char]
                                               for glyph_id, char in zip(old_ids, original, strict=True))):
        raise ValueError('confirmation name baseline does not match v55 ROM')
    if not text.strip() or not text.isprintable() or any(char in text for char in '<>%'):
        raise ValueError('confirmation requires a plain name without control markers')
    encoded = vwf.encode(text, original, font, table, lookup)
    pixels = sum(table[glyph_id][0] for glyph_id in confirm_glyph_ids(encoded))
    if pixels > 80:
        raise ValueError('confirmation name exceeds 80 px after reserving the price field')
    struct.pack_into('<I', target, pointer, cards.append_aligned(target, encoded + b'\0'))


def replace(source, changes, font8, font10, names):
    selected = [(key, index, name) for key, index, name in (*entries(names), *synchronized_entries(names))
                if key in changes]
    if not selected:
        return source
    count, directory = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    directory -= cards.ROM_BASE
    confirms = {cards.read_word(source, offset) - cards.ROM_BASE for offset in CONFIRM_LITERALS}
    if len(confirms) != 1:
        raise ValueError('buy and sell confirmations no longer share a v55 name table')
    confirm_table = confirms.pop()
    target = bytearray(source)
    font, _, original_glyphs = vwf.load_font(font10, source)
    table = list(original_glyphs)
    lookup = {glyph: index for index, glyph in reversed(list(enumerate(table))) if index >= 95}
    for key, index, original in selected:
        try:
            text = changes[key]
            if index not in SHARED_NAMES:
                replace_sell(source, target, SELL_TABLE + index * 4, original, text, font8, directory, count)
            replace_confirmation(source, target, confirm_table + (index - 1) * 4, original, text,
                                 font, table, lookup)
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    vwf.append_glyphs(target, original_glyphs, table)
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)