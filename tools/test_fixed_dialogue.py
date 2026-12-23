import csv
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import build_translation as build


def command(script, *args):
    subprocess.run([sys.executable, '-X', 'utf8', '-B', str(script), *map(str, args)], check=True)


def main():
    package = build.PACKAGE
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        standalone = temp / 'standalone'
        for directory in ('tools', 'fonts', 'flips'):
            shutil.copytree(package / directory, standalone / directory)
        (standalone / 'output').mkdir()
        for name in ('original-ammj-rev1.gba', 'dialogue-v55-index.json', build.CATALOG_SHEET, build.COVERAGE_REPORT,
                 f'output/{build.BASE_STEM}.gba'):
            shutil.copy2(package / name, standalone / name)
        assert {file.name for file in standalone.rglob('*.tsv')} == {build.CATALOG_SHEET}
        assert {file.name for file in standalone.rglob('*.gba')} == {'original-ammj-rev1.gba', f'{build.BASE_STEM}.gba'}
        script = standalone / 'tools/build_translation.py'
        sheet = temp / 'translation.tsv'
        command(script, 'export', sheet, '--full')
        for index, baseline in enumerate((sheet, standalone / build.CATALOG_SHEET)):
            output = temp / str(index)
            command(script, 'build', baseline, output, '--version', '55', '--full')
            for path in output.iterdir():
                assert path.read_bytes() == (package / 'output' / path.name).read_bytes()
        with sheet.open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream, dialect='excel-tab'))
        assert len(rows) == 2383 and all(row['category'] != 'reference-only' for row in rows)
        changed = set()
        for row in rows:
            if row['category'] in {build.FIXED_DIALOGUE_CATEGORY, 'race-name', build.MENU_LABEL_CATEGORY,
                                    build.vwf.DIRECTION_CATEGORY, build.vwf.MASK_PART_CATEGORY,
                                    build.vwf.CHARACTER_NAME_CATEGORY,
                                    *build.CURRENT_ADDITIONS, *build.OLDER_ADDITIONS}:
                text, count = re.subn(r'[\u4e00-\u9fff]', lambda match: '\u7532' if match[0] != '\u7532' else '\u4e59',
                                      row['zh_tw'], count=1)
                if count:
                    row['zh_tw'] = text
                    changed.add(row['id'])
        expected = (build.DYNAMIC_DIALOGUES.keys() | build.EXTRA_DIALOGUES | build.PLACE_TITLES.keys()
                | build.MENU_NOTICES | set(build.BATTLE_MENU_OFFSETS))
        assert {f'dialogue-{offset}' for offset in expected} <= changed
        assert len(changed) == (1221 + len(build.PLACE_TITLES) + len(build.MENU_NOTICES)
                    + len(build.race.RACERS) + len(build.BATTLE_MENU_OFFSETS) + build.GAME_NAME_COUNT + 2
                    + len(build.OPENING_CAPTIONS) + len(build.MENU_LABELS) + len(build.vwf.DIRECTIONS)
                    + len(build.vwf.MASK_PARTS) + len(build.vwf.CHARACTER_NAMES))
        card_changes = {'card-001': '測試祭典', 'card-001-region': '測試縣', 'card-001-date': '12月1日'}
        native_story = '桃太郎！<LINE>不先向村民說清楚嗎？<WAIT_PAGE>那個冒牌桃太郎的事，<LINE>你得親口告訴他們！'
        title_prompt = '請按 START 鍵！'
        for row in rows:
            if row['id'] in card_changes:
                row['zh_tw'] = card_changes[row['id']]
            if row['id'] == build.vwf.NATIVE_STORY_KEY:
                row['zh_tw'] = native_story
            if row['id'] == build.TITLE_PROMPT_ID:
                row['zh_tw'] = title_prompt
            if row['id'] == build.vwf.KAPPA_NAME_KEY:
                row['zh_tw'] = '黑河童'
        with sheet.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, build.FIELDS, dialect='excel-tab')
            writer.writeheader()
            writer.writerows(rows)
        output = temp / 'edited'
        edited_catalog = standalone / build.CATALOG_SHEET
        shutil.copy2(sheet, edited_catalog)
        command(script, 'build', edited_catalog, output, '--version', '56', '--full')
        rom = output / f'{build.STEM}56.gba'
        patched = temp / 'applied.gba'
        subprocess.run([str(package / 'flips/flips.exe'), '--apply', str(rom.with_suffix('.bps')),
                        str(package / 'original-ammj-rev1.gba'), str(patched)], check=True)
        assert rom.read_bytes() == patched.read_bytes()
        edited = rom.read_bytes()
        count, directory = struct.unpack_from('<II', edited, build.cards.RENDERER_COUNT)
        directory -= build.cards.ROM_BASE
        question = next(row['zh_tw'] for row in rows if row['id'] == 'dialogue-game-launch')
        base = build.read_base()
        prompt_pointer = build.TITLE_PROMPT_POINTER
        prompt_address = build.cards.read_word(edited, prompt_pointer) - build.cards.ROM_BASE
        assert prompt_address >= len(base)
        assert edited[prompt_address:prompt_address + 4] == b'\xf0\xc0\x05\0'
        assert any(edited[prompt_address + 36:prompt_address + 0x5C4])
        assert edited[prompt_pointer + 4:prompt_pointer + 12] == base[prompt_pointer + 4:prompt_pointer + 12]
        card = build.cards.CARD_TABLE
        assert edited[card:card + 24] == base[card:card + 24]
        assert edited[card + 32:card + build.cards.CARD_COUNT * 36] == (
            base[card + 32:card + build.cards.CARD_COUNT * 36])
        title, region, date = (f"001：{card_changes['card-001']}", card_changes['card-001-region'],
                               card_changes['card-001-date'])
        font = build.cards.glyphs(build.FONT12, title + region + date)
        patterns = {}
        for offset, pixels in ((24, [0, 0] + build.cards.line_pixels(title, font, 192) + [0, 0]),
                               (28, build.cards.line_pixels(region, font, 64) + build.cards.line_pixels(date, font, 64))):
            record = build.trade.read_record(edited, card + offset)
            assert record != build.trade.read_record(base, card + offset)
            assert record[4:] == build.cards.encode_band(pixels, patterns)
        assert build.dialogue_bank(edited, directory, count, record[:4])[-1] == build.cards.tile_bytes(patterns)
        expected, glyph_names, direction_font = build.vwf.load_font(build.FONT10, edited)
        mapping = build.cards.read_word(edited, build.vwf.NAME_TABLE_POINTER) - build.cards.ROM_BASE
        mapping_size = build.vwf.NAME_TABLE_END - build.vwf.NAME_TABLE
        assert edited[mapping:mapping + mapping_size] == edited[build.vwf.NAME_TABLE:build.vwf.NAME_TABLE_END]
        assert build.cards.read_word(edited, mapping + mapping_size) == build.cards.ROM_BASE + build.vwf.KAPPA_NAME_ADDRESS
        assert edited[mapping + mapping_size + 8:mapping + mapping_size + 16] == bytes(8)
        kappa = build.trade.read_record(edited, mapping + mapping_size + 4)
        for character, (high, low) in zip('黑河童', struct.iter_unpack('BB', kappa), strict=True):
            assert direction_font[95 + (high - 0x80) * 64 + low - 0x40] == expected[character]
        for key, (slot, _) in build.vwf.CHARACTER_NAMES.items():
            assert edited[slot - 4:slot] == base[slot - 4:slot]
            assert build.cards.read_word(edited, slot) != build.cards.read_word(base, slot)
            record = build.trade.read_record(edited, slot)
            text = next(row['zh_tw'] for row in rows if row['id'] == key)
            for character, (high, low) in zip(text, struct.iter_unpack('BB', record), strict=True):
                assert direction_font[95 + (high - 0x80) * 64 + low - 0x40] == expected[character]
        pointer = build.vwf.NATIVE_STORY_POINTER
        address = build.cards.read_word(edited, pointer) - build.cards.ROM_BASE
        assert address >= len(base)
        assert edited[pointer - 4:pointer] == base[pointer - 4:pointer]
        assert edited[pointer + 4:pointer + 16] == base[pointer + 4:pointer + 16]
        decoded, _ = build.vwf.decode_record(edited, address, glyph_names, direction_font)
        assert decoded.startswith('<09><06 00><VWF>桃太郎') and decoded.count('<VWF>') == 2
        original_address = build.vwf.NATIVE_STORY_ADDRESS
        original_end = base.index(0, original_address + 3)
        assert edited[original_address:original_end + 1] == base[original_address:original_end + 1]
        for key, (_, pointers) in build.vwf.DIRECTIONS.items():
            addresses = {build.cards.read_word(edited, pointer) for pointer in pointers}
            assert len(addresses) == 1
            address = addresses.pop() - build.cards.ROM_BASE
            assert address != build.cards.read_word(base, pointers[0]) - build.cards.ROM_BASE
            expected_text = next(row['zh_tw'] for row in rows if row['id'] == key)
            high, low, terminator = edited[address:address + 3]
            assert terminator == 0
            assert direction_font[95 + (high - 0x80) * 64 + low - 0x40] == expected[expected_text]
        for index, key in enumerate(build.vwf.MASK_PARTS):
            pointer = build.cards.read_word(edited, build.vwf.MASK_PART_POINTER) - build.cards.ROM_BASE + 4 * index
            assert build.cards.read_word(edited, pointer) != build.cards.read_word(base, pointer)
            record = build.trade.read_record(edited, pointer)
            text = next(row['zh_tw'] for row in rows if row['id'] == key)
            for character, (high, low) in zip(text, struct.iter_unpack('BB', record), strict=True):
                assert direction_font[95 + (high - 0x80) * 64 + low - 0x40] == expected[character]
        old_count, old_dir = struct.unpack_from('<II', base, build.cards.RENDERER_COUNT)
        for offset, (_, groups) in build.OPENING_CAPTIONS.items():
            row = next(row for row in rows if row['id'] == f'dialogue-{offset}')
            standalone = bytearray(base)
            build.write_opening_caption(standalone, offset, row['zh_tw'])
            tile_addresses = {build.OPENING_TILES + (tile - 1) * 32
                              for _, _, low, high, width in groups for first in (low, high)
                              for tile in range(first, first + width)}
            assert any(standalone[start:start + 32] != base[start:start + 32] for start in tile_addresses)
            for start in range(build.OPENING_TILES, build.OPENING_TILES + 0x59 * 32, 32):
                if start in tile_addresses:
                    assert edited[start:start + 32] == standalone[start:start + 32]
                else:
                    assert standalone[start:start + 32] == base[start:start + 32]
        build.opening_layout(edited)
        for index in range(build.GAME_NAME_COUNT):
            for table in build.GAME_NAME_TABLES[1:]:
                pointer = table + index * 4
                before, after = (build.trade.read_record(data, pointer) for data in (base, edited))
                assert build.dialogue_bank(base, old_dir - build.cards.ROM_BASE, old_count, before[:4])[-1] != (
                    build.dialogue_bank(edited, directory, count, after[:4])[-1])
        banks = [build.dialogue_bank(edited, directory, count,
                 build.trade.read_record(edited, build.GAME_NAME_TABLES[2] + index * 4)[:4])[-1]
                 for index in range(build.GAME_NAME_COUNT)]
        launch = build.trade.read_record(edited, build.GAME_LAUNCH_POINTER)
        codes, tiles = build.race.render_label(question, build.FONT8, 144)
        assert launch.startswith(b'\x09%s\x0a\x0a')
        for bank in banks:
            for code, expected_code in zip(launch[5:], codes, strict=True):
                start, expected_start = (code - 0x60) * 32, (expected_code - 0x60) * 32
                assert bank[start:start + 32] == tiles[expected_start:expected_start + 32]
        print(f'{len(changed)} dialogues edited; v55 and BPS roundtrips passed', flush=True)


if __name__ == '__main__':
    main()