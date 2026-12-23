import json
import re
import struct
import sys
from collections import Counter, defaultdict

import build_translation as build

PAGE_BREAK = b'\x09\x0a\x0a'
CHESTNUT_HELP = ('喀嚓喀嚓大賽跑的玩法<WAIT_PAGE>和對手比賽，<LINE>看誰先跑到喀嚓喀嚓山頂！'
                 '<WAIT_PAGE>按方向鍵左右移動，<LINE>按 A 鍵跳躍！<WAIT_PAGE>跑步時按住 B 鍵，<LINE>就能加速！'
                 '<WAIT_PAGE>長按 A 鍵，<LINE>就能跳得更高！<WAIT_PAGE>朝終點前進，<LINE>挑戰最快紀錄吧！')
GLYPHS = dict(zip(range(0x80, 0x98), '桃太郎免許皆傳上下左右兩枚姬名人十字村初段位の都'))
GLYPHS.update(zip((0x9A, 0x9D, 0x9E, 0x9F, *range(0xA0, 0xAA), 0xAC, 0xB0, 0xB1, *range(0xB3, 0xB9)),
                  '金仙回點長商店浦島說明小屋面月對技大王樣夜叉會'))


def reference_pointers(original, worksheet):
    keys = {int(key[4:], 16) + build.cards.ROM_BASE: key for key in worksheet
            if re.fullmatch(r'rom-[0-9a-f]+', key)}
    pointers = defaultdict(list)
    for index, (address,) in enumerate(struct.iter_unpack('<I', original)):
        if address in keys:
            pointers[keys[address]].append(index * 4)
    return pointers


def catalog_pointers(original, worksheet):
    entries = [*build.race.menu_entries(), *build.race.comment_entries(original, worksheet), *build.race.name_text_entries()]
    result = {pointer: (category, key) for key, category, pointer, *_ in entries}
    for category, group in (('minigame-prompt', build.PROMPTS), ('shop-help', build.SHOP_HELP)):
        result.update((pointer, (category, key)) for key, _, pointers, _ in group for pointer in pointers)
    for index in range(len(build.WISH_CHOICES)):
        result[0x136688 + index * 4] = (build.FIELD_CATEGORY, f'wish-choice-{index + 1}')
    return result


def story_page_references(original, vwf_records):
    matches = defaultdict(set)
    for catalog_id, (_, pointers, text, _) in vwf_records.items():
        if not catalog_id.startswith('vwf-'):
            continue
        for pointer in pointers:
            if pointer + 4 > len(original):
                continue
            start = build.cards.read_word(original, pointer) - build.cards.ROM_BASE
            if not 0x15220C <= start < 0x153400 or original[start] != 9:
                continue
            record = re.match(rb'(?:[\x05\x06][\s\S]|[^\0\x05\x06])*\x00', original[start:start + 0x280])
            if not record or not record[0].endswith(b'\x09\0'):
                continue
            pages = record[0][1:-1].split(PAGE_BREAK)
            if len(pages) != text.count('<VWF>'):
                continue
            address = start + 1
            for page in pages:
                if page.startswith(b'\x06\0\x1b'):
                    matches[f'rom-{address + 2:06x}'].add(catalog_id)
                address += len(page) + len(PAGE_BREAK)
    return {key: next(iter(targets)) for key, targets in matches.items() if len(targets) == 1}


def match_pages(record, text, source, directory, count, height=24, save_dialogue=False):
    suffix = b'\x09\x09' if record.endswith(b'\x09\x09') else b'\x09'
    old_pages = record[1:-len(suffix)].split(PAGE_BREAK)
    if not text.startswith('<09>') or not text.endswith('<09>' * len(suffix)):
        raise ValueError('worksheet framing')
    draft = text[4:-4 * len(suffix)].split('<09><0A><0A>')
    if len(draft) != len(old_pages):
        raise ValueError('worksheet page count')
    pages = []
    for raw, page in zip(old_pages, draft, strict=True):
        prefix = raw[:2] if raw.startswith(b'\x06') else b''
        if prefix:
            token = '<06>' + (f'<{prefix[1]:02X}>' if prefix[1] < 0x20 else '')
            if not page.startswith(token):
                raise ValueError('worksheet page parameter')
            page = page[len(token):]
        for token, name in build.STORY_NAMES:
            page = page.replace(token, name)
        page = re.sub(r'<05 ([0-9A-F]{2})>', lambda match: GLYPHS.get(int(match[1], 16), match[0]), page)
        for token, text in (('<1B>', '「'), ('<1D>', '」'), ('<0D>', '…'), ('<0E>', '～')):
            page = page.replace(token, text)
        page = re.sub(r'<03><15>((?:(?!<03>|<04>).)+)<04>', r'\1', page)
        lines = [line.strip() for line in page.split('<0A><0A>')]
        if not 1 <= len(lines) <= 2 or not lines[0] or any('<' in line or '>' in line for line in lines):
            raise ValueError('unsupported worksheet controls')
        font = build.cards.glyphs(build.FONT10, ''.join(lines), 10)
        if any(sum(font[char][0] for char in line) > 144 for line in lines):
            wrapped = ['']
            width = 0
            for char in ''.join(lines):
                if width + font[char][0] > 144:
                    wrapped.append('')
                    width = 0
                wrapped[-1] += char
                width += font[char][0]
            lines = wrapped
        text = '<LINE>'.join(lines if lines[-1] else lines[:-1])
        (encoded, tiles), = build.story_bands(text, height)
        marker = raw[len(prefix):len(prefix) + 4]
        entry, _, _, bank = build.dialogue_bank(source, directory, count, marker)
        if save_dialogue:
            encoded, tiles = build.decorate_save_dialogue(encoded, tiles, bank)
        if raw[len(prefix) + 4:] != encoded or bank != tiles:
            raise ValueError('different v55 rendering')
        pages.append((prefix, entry, text))
    return suffix, pages


def main():
    source = build.read_base()
    original = (build.PACKAGE / 'original-ammj-rev1.gba').read_bytes()
    worksheet = build.read_reference_rows(build.PACKAGE / build.COVERAGE_REPORT)
    known = {f'rom-{offset}' for offset, *_ in build.STORY_SCENES}
    count, directory = struct.unpack_from('<II', source, build.cards.RENDERER_COUNT)
    directory -= build.cards.ROM_BASE
    stats = Counter()
    entries = []
    status = {}
    pointers_by_key = reference_pointers(original, worksheet)
    existing = catalog_pointers(original, worksheet)
    vwf_records, _, _ = build.vwf.collect(source, build.FONT10)
    story_pages = story_page_references(original, vwf_records)
    for key in build.vwf.DIRECTIONS:
        _, pointers, _, _ = vwf_records[key]
        existing.update((pointer, (build.vwf.DIRECTION_CATEGORY, key)) for pointer in pointers)
    original_mask_table = build.cards.read_word(original, build.vwf.MASK_PART_POINTER) - build.cards.ROM_BASE
    for index, key in enumerate(build.vwf.MASK_PARTS):
        existing[original_mask_table + 4 * index] = (build.vwf.MASK_PART_CATEGORY, key)
    map_pointers = defaultdict(list)
    for pointer in build.PLACE_POINTERS:
        offset = build.cards.read_word(original, pointer) - build.cards.ROM_BASE
        map_pointers[f'{offset:06x}'].append(pointer)
    for offset, text in build.PLACE_TITLES.items():
        pointers = map_pointers[offset]
        try:
            build.place_title_baseline(source, pointers, text, directory, count)
            entries.append([offset, pointers, text])
            existing.update((pointer, (build.PLACE_CATEGORY, f'dialogue-{offset}')) for pointer in pointers)
            stats['place titles'] += 1
        except ValueError as error:
            print(f'place-{offset}', error)
    battle_entries = []
    for index, offset in enumerate(build.BATTLE_MENU_OFFSETS):
        row = worksheet.get(f'rom-{offset}')
        text = row['zh_tw'] if row else '技能'
        text = text.replace('<05 8F>', '人').replace('<05 B5>', '名').replace('<0A><0A>', '<LINE>')
        battle_entries.append([offset, [0x1686C8 + index * 4], text])
    try:
        tuple(build.battle_menu_data(source, battle_entries, {}, directory, count))
        entries.extend(battle_entries)
        stats['battle menu'] = len(battle_entries)
    except ValueError as error:
        print('battle menu', error)
        battle_entries = []
    verified_battle = {f'rom-{offset}' for offset, _, _ in battle_entries}
    game_names = {}
    menu_labels = {}
    for offsets, companions in build.MENU_LABEL_GROUPS:
        group = [(offset, pointers_by_key[f'rom-{offset}'],
                  '刪除記錄' if offset == '163efc' else worksheet[f'rom-{offset}']['zh_tw']) for offset in offsets]
        try:
            tuple(build.menu_label_group_data(source, group, {}, directory, count, companions))
            entries.extend(group)
            menu_labels.update((f'rom-{offset}', (build.MENU_LABEL_CATEGORY, f'dialogue-{offset}')) for offset in offsets)
        except ValueError as error:
            print('menu labels', error)
    opening = {}
    try:
        build.opening_layout(source)
        for key, (text, _) in build.OPENING_CAPTIONS.items():
            if worksheet[key]['zh_tw'] != text.replace('<SEG>', '').replace('<LINE>', ''):
                raise ValueError(f'{key}: changed opening caption reference')
            entries.append([key, [build.OPENING_TILES], text])
            opening[key] = (build.OPENING_CATEGORY, f'dialogue-{key}')
    except ValueError as error:
        print('opening captions', error)
    launch_banks = []
    for index in range(build.GAME_NAME_COUNT):
        old_pointer, *pointers = (table + index * 4 for table in build.GAME_NAME_TABLES)
        offset = build.cards.read_word(original, old_pointer) - build.cards.ROM_BASE
        key = f'rom-{offset:06x}'
        text = worksheet[key]['zh_tw']
        identifier = f'game-{offset:06x}'
        try:
            _, launch, _ = build.game_name_data(source, pointers, text, text, directory, count)
            launch_banks.append(launch[-1])
            entries.append([identifier, pointers, text])
            game_names[key] = (build.GAME_NAME_CATEGORY, f'dialogue-{identifier}')
            stats['minigame names'] += 1
        except ValueError as error:
            print(key, error)
    if len(launch_banks) == build.GAME_NAME_COUNT:
        try:
            build.game_launch_data(source, launch_banks, build.GAME_LAUNCH)
            if any(build.trade.read_record(source, pointer) != b'\x09%s\x09' for pointer in build.GAME_INTRO_FORMAT_POINTERS):
                raise ValueError('unexpected v55 minigame introduction format')
            entries.append(['game-intro', list(build.GAME_INTRO_FORMAT_POINTERS), build.GAME_INTRO])
            entries.append(['game-launch', [build.GAME_LAUNCH_POINTER], build.GAME_LAUNCH])
            game_names['rom-163d4f'] = (build.GAME_NAME_CATEGORY, 'dialogue-game-intro')
            game_names['rom-163d9a'] = (build.GAME_NAME_CATEGORY, 'dialogue-game-launch')
            stats['minigame templates'] = 2
        except ValueError as error:
            print('minigame templates', error)
    for key, row in worksheet.items():
        if not row['zh_tw']:
            continue
        offset = key[4:]
        character_name = f'character-name-{offset}'
        if key.startswith('rom-') and character_name in vwf_records:
            status[key] = (build.vwf.CHARACTER_NAME_CATEGORY, character_name)
            continue
        if key == build.TITLE_PROMPT_ID:
            build.title_prompt_layout(source)
            status[key] = (build.TITLE_PROMPT_CATEGORY, build.TITLE_PROMPT_ID)
            continue
        if key == 'rom-15bb9d' and build.vwf.NATIVE_STORY_KEY in vwf_records:
            status[key] = (build.vwf.NATIVE_STORY_CATEGORY, build.vwf.NATIVE_STORY_KEY)
            continue
        if key in story_pages and not pointers_by_key.get(key):
            status[key] = ('vwf-dialogue-fragment', story_pages[key])
            continue
        if key == 'rom-167808':
            parent = 'rom-1677f4'
            parent_address = int(parent[4:], 16)
            fragment_address = int(offset, 16)
            end = original.index(0, parent_address)
            if (parent_address < fragment_address < end and 0xD514 in pointers_by_key[parent]
                    and original[fragment_address - 1] == 0x25
                    and all(row[field] and worksheet[parent][field].endswith(row[field])
                            for field in ('source_ja', 'zh_tw'))):
                target = build.cards.read_word(source, 0xD514) - build.cards.ROM_BASE
                catalog_id = f'vwf-{target:06x}'
                record = vwf_records.get(catalog_id)
                if record and record[2].count('<VWF>') == 3 and '<%s>' in record[2]:
                    status[key] = ('vwf-dialogue-fragment', catalog_id)
                    continue
        if key == 'rom-16768c':
            try:
                result_format = build.trade.read_record(source, 0x3459C)
                if not re.fullmatch(rb'%d\x05\x95 %s +\x0d%02d:%02d', result_format):
                    raise ValueError('unexpected v55 race result format')
                build.race.replace_graphics(source, {'race-time': '時間'}, build.FONT10)
                status[key] = ('race-label', 'race-time')
            except ValueError as error:
                status[key] = ('needs-verification', str(error))
            continue
        if key in menu_labels:
            status[key] = menu_labels[key]
            continue
        if key in opening:
            status[key] = opening[key]
            continue
        if key in game_names:
            status[key] = game_names[key]
            continue
        if key in verified_battle:
            status[key] = (build.BATTLE_MENU_CATEGORY, f'dialogue-{offset}')
            continue
        if offset in build.DEDICATED_DIALOGUES:
            try:
                pointer, _, text, line_breaks = build.DEDICATED_DIALOGUES[offset]
                build.dedicated_dialogue_baseline(source, offset)
                entries.append([offset, [pointer], text])
                status[key] = (build.dialogue_category(offset), f'dialogue-{offset}')
                stats.update({'matched': 1, 'matched pages': len(line_breaks)})
            except ValueError as error:
                status[key] = ('needs-verification', str(error))
                print(key, error)
            continue
        pointers = pointers_by_key.get(key, ())
        if offset in build.MENU_NOTICES and pointers:
            text = row['zh_tw'].removeprefix('<09>').replace('<0A>', '<LINE>')
            try:
                build.menu_notice_data(source, pointers, text, text, directory, count)
                entries.append([offset, pointers, text])
                status[key] = (build.MENU_NOTICE_CATEGORY, f'dialogue-{offset}')
                stats['menu notices'] += 1
            except ValueError as error:
                status[key] = ('needs-verification', str(error))
                print(key, error)
            continue
        if (offset in build.ACTOR_DIALOGUES or offset in build.SHORT_DIALOGUES) and pointers:
            text = (build.DYNAMIC_DIALOGUES if offset in build.ACTOR_DIALOGUES else build.SHORT_DIALOGUES)[offset]
            entry = [offset, pointers, text]
            try:
                build.replace_fixed_dialogue(source, source, {f'dialogue-{offset}': text}, [entry])
                entries.append(entry)
                status[key] = (build.dialogue_category(offset), f'dialogue-{offset}')
                stats.update({'matched': 1, 'matched pages': len(build.DIALOGUE_ACTORS) if offset in build.ACTOR_DIALOGUES else 1})
            except ValueError as error:
                status[key] = ('needs-verification', str(error))
                print(key, error)
            continue
        status[key] = ('other-record-format' if pointers else 'no-aligned-source-pointer', '')
        for pointer in pointers:
            try:
                record = build.trade.read_record(source, pointer)
            except ValueError:
                continue
            if re.match(rb'\x09(?:\x06.)?\x05\x7e', record, re.DOTALL):
                stats['vwf'] += 1
                status[key] = ('vwf-dialogue', f"vwf-{build.cards.read_word(source, pointer) - build.cards.ROM_BASE:06x}")
                break
            if not re.match(rb'\x09(?:\x06.)?\x05\x7f', record, re.DOTALL) or not record.endswith(b'\x09'):
                continue
            stats['known' if key in known else 'fixed candidate'] += 1
            if key in known:
                status[key] = ('story-dialogue', f'story-{key[4:]}')
            else:
                try:
                    draft = row['zh_tw']
                    height = 24
                    if key == 'rom-16834c':
                        draft = f'<09>{draft}<09>'
                        height = 16
                    address = build.cards.read_word(source, pointer)
                    aliases = [ref for ref in pointers if build.cards.read_word(source, ref) == address]
                    offset = key[4:]
                    if offset in build.DYNAMIC_DIALOGUES or offset == '165ae7':
                        text = build.DYNAMIC_DIALOGUES.get(offset, CHESTNUT_HELP)
                        entry = [offset, aliases, text]
                        build.replace_fixed_dialogue(source, source, {f'dialogue-{offset}': text}, [entry])
                        category = build.dialogue_category(offset)
                    else:
                        _, pages = match_pages(record, draft, source, directory, count, height, key == 'rom-1304d1')
                        text = '<WAIT_PAGE>'.join(page[-1] for page in pages)
                        entry = [offset, aliases, text]
                        category = build.FIXED_DIALOGUE_CATEGORY
                    entries.append(entry)
                    status[key] = (category, f'dialogue-{offset}')
                    stats['matched'] += 1
                    stats['matched pages'] += text.count('<WAIT_PAGE>') + 1
                except (ValueError, KeyError) as error:
                    stats[str(error)] += 1
                    status[key] = ('needs-verification', str(error))
                    if '--details' in sys.argv:
                        print(key, hex(pointer), record[:12].hex(), error)
            break
        if status[key][0] == 'other-record-format' and all(pointer in existing for pointer in pointers):
            matches = {existing[pointer] for pointer in pointers}
            if len(matches) == 1:
                status[key], = matches
    print(dict(stats))
    print(dict(Counter(value[0] for value in status.values())))
    if '--export' in sys.argv:
        path = build.PACKAGE / 'dialogue-v55-index.json'
        with path.open('w', encoding='utf-8', newline='\n') as stream:
            json.dump(entries, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        with (build.PACKAGE / build.COVERAGE_REPORT).open('w', encoding='utf-8', newline='\n') as stream:
            report = {key: dict(status=result[0], catalog_id_or_reason=result[1], source_ja=worksheet[key]['source_ja'],
                                reference_zh_tw=worksheet[key]['zh_tw']) for key, result in status.items()}
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write('\n')


if __name__ == '__main__':
    main()