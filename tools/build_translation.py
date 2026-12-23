import argparse
import csv
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path
from collections import Counter
from zlib import crc32

import festival_card_12px_patch as cards
import item_translation as items
import race_translation as race
import trade_translation as trade
import vwf_translation as vwf


PACKAGE = Path(__file__).resolve().parents[1]
STEM = 'momotarou-zh-tw-basho-dialogue-fixed-v'
BASE_STEM = 'momotarou-zh-tw-v55(wdc)'
BASE_SHA = 'f1fa90abef80b2b406525062f1a16c840013a1a1df87a267f71d5a15aa973df5'
SOURCE_CRC = 0xBF0523D1
FIELDS = ('id', 'category', 'context', 'v55', 'zh_tw')
FONT12 = PACKAGE / 'fonts/fusion-pixel-12px-monospaced-zh_tw.bdf'
FONT10 = PACKAGE / 'fonts/fusion-pixel-10px-monospaced-zh_tw.bdf'
FONT8 = PACKAGE / 'fonts/fusion-pixel-8px-monospaced-zh_tw.bdf'
ITEM_ADDITIONS = {items.HELP_CATEGORY, items.NAME_CATEGORY}
SPECIAL_ADDITIONS = {trade.SPECIAL_CATEGORY}
BUY_ADDITIONS = {trade.BUY_CATEGORY, trade.SHARED_BUY_CATEGORY} | SPECIAL_ADDITIONS
TRADE_ADDITIONS = {trade.CATEGORY} | BUY_ADDITIONS
FIELD_CATEGORY = 'field-text'
FIELD_EVENT_CATEGORY = 'field-event-text'
MASK_CATEGORY = 'mask-help'
MASK_ACTION_CATEGORY = 'mask-action'
MASK_ADDITIONS = {MASK_CATEGORY, MASK_ACTION_CATEGORY}
FIELD_ADDITIONS = {FIELD_CATEGORY, FIELD_EVENT_CATEGORY} | MASK_ADDITIONS
STORY_CATEGORY = 'story-dialogue'
FIXED_DIALOGUE_CATEGORY = 'fixed-dialogue'
DYNAMIC_DIALOGUE_CATEGORY = 'dynamic-dialogue'
EXTRA_DIALOGUE_CATEGORY = 'extra-dialogue'
PLACE_CATEGORY = 'place-title'
MENU_NOTICE_CATEGORY = 'menu-notice'
MENU_LABEL_CATEGORY = 'menu-label'
MENU_LABEL_GROUPS = (
    (('163ee7', '163eea', '163eee'), ()),
    (('163ef3', '163ef8', '163efc', '163f49', '163f4f', '163f57'), (0x45300, 0x4535C, 0x45364)),
)
MENU_LABELS = {offset for group, _ in MENU_LABEL_GROUPS for offset in group}
GAME_NAME_CATEGORY = 'minigame-name'
GAME_NAME_TABLES = (0x167D80, 0x3E5800, 0x3E5B00, 0x3E5C00)
GAME_NAME_COUNT = 37
GAME_INTRO = '這裡可以玩<GAME><LINE>歡迎來試試！'
GAME_LAUNCH = '要開始遊戲嗎？'
GAME_LAUNCH_POINTER = 0x03E0AC
GAME_INTRO_FORMAT_POINTERS = (0x03DFB4, 0x03E1A8)
OPENING_CATEGORY = 'opening-caption'
OPENING_TILES = 0x3E1020
TITLE_PROMPT_ID = 'title-start-prompt'
TITLE_PROMPT_CATEGORY = 'title-prompt'
TITLE_PROMPT_POINTER = 0x45588
TITLE_PROMPT_SOURCE = 0x2F8A6C
TITLE_PROMPT_ROWS = ((*range(0x21, 0x2E), *range(0x20, 0x17, -1)),
                     (*range(0x17, 0x09, -1), *range(0x08, 0, -1)))
OPENING_CAPTIONS = {
    'opening-card-1': ('地獄深處……', ((120, 7, 0x01, 0x21, 14),)),
    'opening-card-2': ('曾經<SEG>有過這樣<LINE>一場戰鬥……',
                       ((72, 6, 0x10, 0x30, 6), (137, 13, 0x16, 0x36, 10), (112, 8, 0x40, 0x4C, 12))),
}
MENU_NOTICES = {'163d82', '163f03', '163f1e', '163f3b', '1640f0', '1640fe', '16410d', '16718d'}
BATTLE_MENU_CATEGORY = 'battle-menu'
BATTLE_MENU_OFFSETS = ('1680ae 1680b3 1680b6 1680ba 1680bf 1680c6 1680cb 1680ea '
                       '168103 168120 1680d0 1680d9 1680e2 168135 16814e 16816b').split()
BATTLE_HELP_INDEXES = {7, 8, 9, 13, 14, 15}
PLACE_POINTERS = range(0x14097C, 0x140F45, 0x14)
PLACE_TITLES = dict(zip((
    '16388b 163890 163896 16389b 1638a0 1638a5 1638ab 1638b1 1638b6 1638bb 1638c1 1638c6 '
    '1638cb 1638d0 1638d5 1638dd 1638e7 1638f4 163901 16390d 16391a 163926 163931 16393c '
    '163947 16394e 16395c 163965 16396e 163973 16397b 163983 1639b4 1639bc 1639c4 1639cb '
    '1639d3 1639db 1639e5 1639ed 1639f6 1639fe 163a06 163a0e 163a16 163a1c 163a25 163a2d'
).split(), (
    '武器店 防具店 旅行用品店 神社 旅店 放款店 道具店 茶屋 蔬菜店 魚店 花店 民宅1 '
    '民宅2 民宅3 遊藝店 貧窮村民宅1 希望之都民宅1 疾行仙人庵 卡片仙人庵 六角仙人庵 飛燕仙人庵 獎盃店1 獎盃店2 獎盃店3 '
    '猴子的房間 冷笑話比賽會場 料亭石井 甜點店 澡堂 都長之家 五重塔 輝夜姬的房間 啟程村 喀嚓喀嚓村 飯糰村 貧窮村 '
    '花咲村 金太郎村 浦島村 寢太郎村 微笑村 希望之都 兔龜村 竹取村 鬼島 龍宮城 並列洞窟 兄弟洞窟'
).split(), strict=True))
SHORT_DIALOGUES = {'163d64': '要玩一場嗎？', '163d70': '要開始遊戲嗎？', '163db6': '要繼續玩嗎？'}
EXTRA_DIALOGUES = {'165ae7', '167fcc', *SHORT_DIALOGUES}
DYNAMIC_DIALOGUES = {
    '1663ba': '「現在我和桃太郎<LINE>在這裡遇上的時候<PAUSE>」<WAIT_PAGE>旅程時數：<%d><LINE>分鐘數：<%d>',
    '1682ea': '地獄王<LINE>傷害：<%d>',
    '168305': '<ACTOR><LINE>傷害：<%d>',
    '16831d': '<ACTOR><LINE>體力回復：<%d>',
    '168336': '<ACTOR><LINE>技力回復：<%d>',
}
ACTOR_DIALOGUES = {'168305', '16831d', '168336'}
DIALOGUE_ACTORS = ('桃太郎', '金太郎', '浦島', '夜叉姬')
METEOR_POINTER = 0x42AC8
METEOR_STUB = 0x3E3000
METEOR_TEXT = ('「夜空中閃耀的<LINE>千萬顆星啊!」<WAIT_PAGE>「請賜予我<LINE>力量吧!」'
               '<WAIT_PAGE>夜叉姬獲得了<LINE>流星的力量!')
DEDICATED_DIALOGUES = {
    '168286': (METEOR_POINTER, METEOR_STUB, METEOR_TEXT, (1, 1, 1)),
    '167fcc': (0x4227C, 0x3E4000, '「你想要什麼！」', (0,)),
}
PREVIOUS_CATALOG_ADDITIONS = ({MASK_ACTION_CATEGORY}, MASK_ADDITIONS, {FIELD_EVENT_CATEGORY} | MASK_ADDITIONS, FIELD_ADDITIONS,
                     *(FIELD_ADDITIONS | categories for categories in (
                     SPECIAL_ADDITIONS, {trade.SHARED_BUY_CATEGORY} | SPECIAL_ADDITIONS,
                     BUY_ADDITIONS, TRADE_ADDITIONS, ITEM_ADDITIONS | TRADE_ADDITIONS,
                     race.CATEGORIES | ITEM_ADDITIONS | TRADE_ADDITIONS)))
EXTRA_ADDITIONS = {DYNAMIC_DIALOGUE_CATEGORY, EXTRA_DIALOGUE_CATEGORY}
INTERFACE_ADDITIONS = {PLACE_CATEGORY, MENU_NOTICE_CATEGORY, BATTLE_MENU_CATEGORY}
OLDER_ADDITIONS = INTERFACE_ADDITIONS | EXTRA_ADDITIONS
CURRENT_ADDITIONS = {GAME_NAME_CATEGORY, OPENING_CATEGORY}
DIRECTION_ADDITIONS = ({vwf.DIRECTION_CATEGORY}, *({vwf.DIRECTION_CATEGORY} | missing for missing in (
    {MENU_LABEL_CATEGORY}, {MENU_LABEL_CATEGORY, OPENING_CATEGORY},
    *({MENU_LABEL_CATEGORY} | CURRENT_ADDITIONS | categories for categories in (set(),
    {BATTLE_MENU_CATEGORY}, INTERFACE_ADDITIONS, OLDER_ADDITIONS,
    OLDER_ADDITIONS | {FIXED_DIALOGUE_CATEGORY}, *(
    OLDER_ADDITIONS | {FIXED_DIALOGUE_CATEGORY, STORY_CATEGORY} | categories
    for categories in (set(), *PREVIOUS_CATALOG_ADDITIONS)))))))
CATALOG_ADDITIONS = tuple({vwf.MASK_PART_CATEGORY} | missing for missing in (set(), *DIRECTION_ADDITIONS))
STORY_SCENES = (
    ('167fdd', 0x42278, '地獄王：質問正義'), ('167fee', 0x42398, '地獄王：質問勇氣'),
    ('167fff', 0x42394, '地獄王：質問愛'), ('16800f', 0x168708, '夜叉姬：請父親明白'),
    ('168048', 0x16870C, '夜叉姬：請父親承認愛'), ('16807f', 0x168710, '夜叉姬：為人類辯護'),
    ('1683bf', 0x431BC, '地獄王：敗北'), ('1683cd', 0x431C0, '擊敗地獄王'),
    ('1683e2', 0x431C4, '地獄王：戰後劇情'),
)
STORY_NAMES = (
    ('<05 80><05 81><05 82>', '桃太郎'), ('<05 9A><05 81><05 82>', '金太郎'),
    ('<05 A3><05 A4>', '浦島'), ('<05 B4>', '王'), ('<05 B6><05 B7><05 8D>', '夜叉姬'),
    ('<05 B6><05 B7>', '夜叉'),
)
WISH_CHOICES = ('想回到那段日子', '想讓自己更輕盈', '想要一段熱烈的友情')
MASK_HELP = (
    ('mask-album-help', '面具圖鑑', '持有的面具！<LINE>「鬼畫符」表示空位！', (0x5064,)),
    ('mask-parts-help', '面具零件選擇', '請選擇面具零件！<LINE>R鍵可切換至操作選單！', (0x98F0, 0x9684)),
    ('mask-commands-help', '面具操作選單', '請選擇操作！<LINE>L鍵可返回零件選擇！', (0x961C,)),
)
MASK_SELL = ('mask-sell-prompt', '出售面具', '要賣哪一個面具？', (0x9C98, 0x9CCC))
MASK_BUTTONS = (('mask-button-redo', '重做', 0x780), ('mask-button-finish', '完成', 0x980))
MASK_BUTTON_POINTERS = (0x9588, 0x201B4)
RECRUIT_NAMES = ('飯糰村的村長', '貧窮神', '迷路的吉吉', '狗', '雉雞', '猴子')
RECRUIT_LITERALS = (0x3E2F78, 0x3E2F80, 0x3E2F88, 0x3E2F90, 0x3E2F98, 0x3E2FA0)
FIELD_EVENTS = (
    ('field-dog-bark', '共用狗叫台詞', '「汪汪！」', (0x1491EC, 0x148D24, 0x148D60, 0x148D9C, 0x148DD8),
     b'\x09\x06\x63', 0x04000000),
    ('field-use-pedometer', '使用計步器提示', '使用了計步器！', range(0x3E2FA8, 0x3E3000, 4), b'\x09', 0x84000000),
    ('field-use-dog-costume', '使用小狗布偶裝提示', '使用了小狗布偶裝！', range(0x3EF000, 0x3EF080, 4),
     b'\x09', 0x84000000),
)
REWARD_TABLE = 0x3EF900
REWARD_ITEMS = (
    '芭蕉樹 芭蕉果 元氣珠 飛燕種子 時之鐘 處方箋 治腹痛的藥 冷笑話題目 柿太郎的信 '
    '遊戲用斧頭 遊戲用魚叉 遊戲用羽衣 遊戲用枕頭 櫻桃 計步器 卡片收藏冊 小狗布偶裝 真實之鏡 '
    '勇氣印記 飯糰村的鑰匙 羽毛撢子 鹽昆布 米果 仙貝 最中餅 紅豆饅頭 黍米糰子 梅子飯糰 羊羹 '
    '長崎蛋糕 烤地瓜 櫻餅 糖蘋果 糖杏子 今川燒 鯛魚燒 棉花糖 巧克力香蕉 炒麵 章魚燒 烤魷魚 '
    '玉米 大阪燒 豆芽菜 大白菜 牛蒡 茄子 蕪菁 胡蘿蔔 菠菜 白蘿蔔 洋蔥 小黃瓜 紫羅蘭 水仙 '
    '繡球花 康乃馨 酸漿 蜆 沙丁魚 竹筴魚 秋刀魚 鯖魚 快樂快樂月刊 仙人週刊 桃太郎傳說攻略本 '
    '烤味噌 搶答按鈕 算術練習冊 骰子 鬼族旗幟 船票 金條 點心兌換券 餐券 解答符 漢字符 '
    '骰子符 焦味噌 招鬼符 面相圖鑑 護身符'
).split()

PROMPTS = (
    ('rps-choose', '猜拳：選擇手勢', (0x1B508, 0x1B58C), '選擇石頭、剪刀或布！'),
    ('rps-unselected', '猜拳：未選的格子', (0x1B6B8,), '還有沒選好的格子喔！'),
    ('rps-result', '猜拳：看結果', (0x1B6E0,), '接著來看看<LINE>這場對決的結果吧！'),
    ('face-remember', '記臉：確認', (0x15D48,), '怎麼樣？記住了嗎？'),
)
COSTUMES = ('便便', '伸長怪', '老鼠', '烏龜', '狸貓', '兔子', '紅鬼', '村姑')
MEAL_HELP = (
    '綜合天婦羅拼盤，<LINE>一次嚐到多種風味！',
    '刷上秘傳醬汁，<LINE>用炭火烤成的蒲燒鰻魚！',
    '純天然食材做成的<LINE>握壽司，絕無養殖魚！',
    '本店最引以為傲的<LINE>河豚套餐！',
)
SHOP_HELP = tuple((f'costume-help-{index + 1}', f'衣服店：{name}', (0x133EF8 + index * 4,),
                   f'可以變成{name}！') for index, name in enumerate(COSTUMES)) + tuple(
    (f'meal-help-{index + 1}', f'料亭石井：料理 {index + 1}', (0x133F50 + index * 4,), text)
    for index, text in enumerate(MEAL_HELP))


CATALOG_SHEET = 'translation-v55-mask-parts.tsv'
COVERAGE_REPORT = 'dialogue-coverage-v55.json'
CARD_BASE_FIELDS = (('zh_tw', ''), ('region', '-region'), ('date', '-date'))
CARD_BASE_SHA = 'aeca2604a0d2098ab5c11de40548182055f5ef2a3d98c4b6a5b273bd63b74faf'
REFERENCE_SHA = '733f32964743102cf8369bf2ee3eb1a76cd366305235cb77f987158bb813bd11'


def read_reference_rows(path):
    report = json.loads(path.read_text(encoding='utf-8'))
    refs = [(f'reference-{key}', row.get('source_ja'), row.get('reference_zh_tw')) for key, row in report.items()]
    values = [value for row in refs for value in row]
    if not all(isinstance(value, str) for value in values) or hashlib.sha256('\0'.join(values).encode('utf-8')).hexdigest() != REFERENCE_SHA:
        raise ValueError('v55 historical reference rows changed')
    return {key.removeprefix('reference-'): dict(id=key.removeprefix('reference-'), source_ja=context,
                                               ja_corrected='', zh_tw=text) for key, context, text in refs}


def read_card_baseline(path, original):
    rows = list(cards.native_rows(original))
    expected = {f"card-{row['card']}{suffix}": (row, field)
                for row in rows for field, suffix in CARD_BASE_FIELDS}
    baseline = {}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, dialect='excel-tab')
        if reader.fieldnames != list(FIELDS):
            raise ValueError('unexpected v55 catalog columns')
        for entry in reader:
            key = entry['id']
            if key not in expected:
                continue
            if key in baseline or not entry['v55'] or not entry['v55'].isprintable():
                raise ValueError(f'{key}: invalid v55 card baseline')
            baseline[key] = entry['v55']
    if baseline.keys() != expected.keys():
        raise ValueError('missing v55 card baseline rows')
    digest = hashlib.sha256('\n'.join(baseline[key] for key in expected).encode('utf-8')).hexdigest()
    if digest != CARD_BASE_SHA:
        raise ValueError('v55 card baseline changed; edit only zh_tw')
    for key, (row, field) in expected.items():
        row[field] = baseline[key]
    return rows


def catalog(card_rows):
    for row in card_rows:
        yield dict(id=f"card-{row['card']}", category='festival-card',
                   context=f"{row['ja']} / {row['region']} / {row['date']}",
                   v55=row['zh_tw'], zh_tw=row['zh_tw'])
    for category, entries in (('minigame-prompt', PROMPTS), ('shop-help', SHOP_HELP)):
        for key, context, pointers, text in entries:
            yield dict(id=key, category=category, context=context, v55=text, zh_tw=text)


def make_row(key, category, context, text, base=None):
    return dict(id=key, category=category, context=context, v55=text if base is None else base, zh_tw=text)


def field_entries():
    for index, text in enumerate(WISH_CHOICES, 1):
        yield f'wish-choice-{index}', '許願選項', text
    for index, name in enumerate(RECRUIT_NAMES, 1):
        yield f'recruit-notice-{index}', '夥伴加入提示', f'{name}加入了隊伍！'


def full_catalog(card_rows, records, comments, worksheet, fixed_dialogue):
    yield from catalog(card_rows)
    for row in card_rows:
        for field in ('region', 'date'):
            yield make_row(f"card-{row['card']}-{field}", f'festival-card-{field}', row['ja'], row[field])
    for index, item in enumerate(REWARD_ITEMS, 1):
        yield make_row(f'reward-{index:02d}', 'item-reward', item, f'獲得了{item}！')
    for name, (key, _, text) in zip(REWARD_ITEMS, items.help_entries(), strict=True):
        yield make_row(key, items.HELP_CATEGORY, name, text)
    for key, name, _, _ in items.name_entries(REWARD_ITEMS):
        yield make_row(key, items.NAME_CATEGORY, f'道具清單：{name}', name)
    for key, _, name in trade.entries(REWARD_ITEMS):
        yield make_row(key, trade.CATEGORY, f'出售列及買賣確認：{name}', name)
    for key, _, name in trade.buy_entries(REWARD_ITEMS):
        yield make_row(key, trade.BUY_CATEGORY, f'買入商品列：{name}', name)
    for key, _, name in trade.shared_buy_entries(REWARD_ITEMS):
        yield make_row(key, trade.SHARED_BUY_CATEGORY, f'買入商品列：{name}', name)
    for key, index, name in trade.special_entries(REWARD_ITEMS):
        where = '買入、出售、買賣確認及道具清單' if index in items.SHARED_NAMES else '買入商品列'
        yield make_row(key, trade.SPECIAL_CATEGORY, f'{where}：{name}', name)
    for key, context, text in field_entries():
        yield make_row(key, FIELD_CATEGORY, context, text)
    for key, context, text, *_ in FIELD_EVENTS:
        yield make_row(key, FIELD_EVENT_CATEGORY, context, text)
    for key, context, text, _ in MASK_HELP:
        yield make_row(key, MASK_CATEGORY, context, text)
    key, context, text, _ = MASK_SELL
    yield make_row(key, MASK_ACTION_CATEGORY, context, text)
    for key, text, _ in MASK_BUTTONS:
        yield make_row(key, MASK_ACTION_CATEGORY, f'面具編輯器按鈕：{text}', text)
    for key, context, _, text in story_entries(worksheet):
        yield make_row(key, STORY_CATEGORY, context, text)
    for offset, pointers, text in fixed_dialogue:
        refs = ', '.join(f'0x{pointer:06X}' for pointer in pointers)
        category = dialogue_category(offset)
        context = {'game-intro': '迷你遊戲開場介紹', 'game-launch': '迷你遊戲開始確認'}.get(
            offset, f'原版 0x{offset.removeprefix("game-").upper()} / {refs}')
        yield make_row(f'dialogue-{offset}', category, context, text)
    for key, (address, refs, text, end) in records.items():
        context = f"0x{address:06X} / {', '.join(f'0x{pointer:06X}' for pointer in refs)}"
        if key in vwf.CHARACTER_NAMES:
            context = f'動態台詞名稱 / {context}'
        if key == vwf.KAPPA_NAME_KEY:
            context = '黑河童：動態台詞名稱（留空保留原文）'
        if key == vwf.NATIVE_STORY_KEY:
            context += ' / 冒牌桃太郎：勸說向村民解釋（留空保留原文）'
        yield make_row(key, vwf.category(key), context, text)
    yield make_row(TITLE_PROMPT_ID, TITLE_PROMPT_CATEGORY, '標題畫面：START 提示（留空保留原文）', '',
                   base=worksheet[TITLE_PROMPT_ID]['source_ja'])
    for key, category, pointer, text, *_ in (*race.menu_entries(), *comments):
        yield make_row(key, category, f'0x{pointer:06X}', text)
    for key, category, text, *_ in race.graphic_entries():
        yield make_row(key, category, text, text)


def read_changes(path, baseline, worksheet=None):
    expected = {row['id']: row for row in baseline}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, dialect='excel-tab')
        if reader.fieldnames != list(FIELDS):
            raise ValueError('unexpected translation columns')
        changes = {}
        seen = set()
        for row in reader:
            key = row['id']
            if None in row or None in row.values() or key in seen:
                raise ValueError(f'invalid, unknown or duplicate translation ID: {key!r}')
            seen.add(key)
            if key not in expected:
                historical = worksheet.get(key.removeprefix('reference-')) if worksheet and key.startswith('reference-') else None
                if historical is None:
                    raise ValueError(f'invalid, unknown or duplicate translation ID: {key!r}')
                if row != make_row(key, 'reference-only', historical['source_ja'], historical['zh_tw'], base=''):
                    raise ValueError(f'{key}: historical worksheet reference is not writable to v55')
                continue
            reference = expected[key]
            if any(row[field] != reference[field] for field in FIELDS[:-1]):
                raise ValueError(f'{key}: only zh_tw can be edited')
            if row['zh_tw'] != reference['zh_tw']:
                changes[key] = row['zh_tw']
        missing = expected.keys() - seen - {vwf.NATIVE_STORY_KEY, TITLE_PROMPT_ID, vwf.KAPPA_NAME_KEY} - vwf.CHARACTER_NAMES.keys()
        if missing and all(missing != {key for key, row in expected.items() if row['category'] in categories}
                   for categories in CATALOG_ADDITIONS):
            raise ValueError(f'missing translation IDs: {", ".join(sorted(missing))}')
    return changes


def text_pixels(text, font_path, limit):
    lines = text.split('<LINE>')
    if len(lines) > 2 or any(not line.strip() or not line.isprintable() or '<' in line or '>' in line
                             for line in lines):
        raise ValueError('enter one or two plain lines separated by <LINE>')
    font = cards.glyphs(font_path, ''.join(lines), 10)
    pixels = [0] * (16 if len(lines) == 1 else 24)
    for index, line in enumerate(lines):
        cursor = 0
        for char in line:
            advance, dots = font[char]
            for column, row in dots:
                if not 2 <= row < 14:
                    raise ValueError('glyph exceeds the 12 px line band')
                pixels[index * 12 + row - 2] |= 1 << (cursor + column)
            cursor += advance
        if cursor > limit:
            raise ValueError(f'line exceeds the {limit} px window width')
    return pixels


def text_band(text, font_path, patterns, limit=160):
    return cards.encode_band(text_pixels(text, font_path, limit), patterns)


def story_entries(worksheet):
    for offset, pointer, context in STORY_SCENES:
        text = worksheet[f'rom-{offset}']['zh_tw']
        for token, name in STORY_NAMES:
            text = text.replace(token, name)
        text = text.replace('<1B>', '「').replace('<1D>', '」').replace('<0D>', '<PAUSE>')
        pages = text.split('<09>')[1:-2 if text.endswith('<09><09>') else -1]
        pages = ['<LINE>'.join(line.strip() for line in page.split('<0A><0A>') if line.strip()) for page in pages]
        yield f'story-{offset}', context, pointer, '<WAIT_PAGE>'.join(pages)


def story_bands(text, height=24):
    for page in text.split('<WAIT_PAGE>'):
        pause = page.endswith('<PAUSE>」')
        if pause:
            page = page.removesuffix('<PAUSE>」') + '」'
        if '%' in page:
            raise ValueError('story dialogue must not contain a formatter placeholder')
        pixels = text_pixels(page, FONT10, 144)
        pixels.extend([0] * (height - len(pixels)))
        patterns = {}
        band = cards.encode_band(pixels, patterns)
        yield band + (b'\x0d' if pause else b''), cards.tile_bytes(patterns)


def dialogue_category(offset):
    if offset in MENU_LABELS:
        return MENU_LABEL_CATEGORY
    if offset in OPENING_CAPTIONS:
        return OPENING_CATEGORY
    if offset.startswith('game-'):
        return GAME_NAME_CATEGORY
    if offset in BATTLE_MENU_OFFSETS:
        return BATTLE_MENU_CATEGORY
    if offset in PLACE_TITLES:
        return PLACE_CATEGORY
    if offset in MENU_NOTICES:
        return MENU_NOTICE_CATEGORY
    if offset in DYNAMIC_DIALOGUES:
        return DYNAMIC_DIALOGUE_CATEGORY
    return EXTRA_DIALOGUE_CATEGORY if offset in EXTRA_DIALOGUES else FIXED_DIALOGUE_CATEGORY


def fixed_dialogue_bands(offset, text, height):
    if offset not in DYNAMIC_DIALOGUES:
        yield from story_bands(text, height)
        return
    expected = ((False, False), (True, True)) if offset == '1663ba' else ((False, True),)
    for page, positions in zip(text.split('<WAIT_PAGE>'), expected, strict=True):
        lines = page.split('<LINE>')
        if (tuple(line.endswith('<%d>') for line in lines) != positions
                or page.count('<%d>') != sum(positions)):
            raise ValueError('keep the number at the end of its original line')
        plain = '<LINE>'.join(line.removesuffix('<%d>') for line in lines)
        (band, tiles), = story_bands(plain, height)
        if any(positions):
            rows = band.split(b'\x0a')
            for index in ((0, 2) if offset == '1663ba' else (1,)):
                if len(rows[index]) + 5 > 144 // 8:
                    raise ValueError('leave at least five tile columns for the number')
                rows[index] += b'%d'
            band = b'\x0a'.join(rows)
        yield band, tiles


def dialogue_variants(source, canonical, changes, entries):
    for offset, pointers, original in entries:
        key = f'dialogue-{offset}'
        if key not in changes:
            continue
        replacement = changes[key]
        if offset not in ACTOR_DIALOGUES:
            yield key, offset, pointers, original, replacement
            continue
        if not replacement.startswith('<ACTOR><LINE>') or replacement.count('<ACTOR>') != 1:
            raise ValueError(f'{key}: keep <ACTOR> on its own first line')
        address = cards.read_word(canonical, pointers[0])
        table = address - cards.ROM_BASE
        if (not 0 <= table <= len(canonical) - 20 or table % 4
                or cards.read_word(canonical, table + 16) != cards.ROM_BASE + int(offset, 16)
                or any(cards.read_word(source, pointer) != address for pointer in pointers)
                or source[table:table + 20] != canonical[table:table + 20]):
            raise ValueError(f'{key}: unexpected battle actor table')
        for index, actor in enumerate(DIALOGUE_ACTORS):
            yield (key, offset, (table + index * 4,), original.replace('<ACTOR>', actor),
                   replacement.replace('<ACTOR>', actor))


def dialogue_bank(source, directory, count, marker):
    if len(marker) != 4 or marker[:2] != b'\x05\x7f' or not all(64 <= value < 128 for value in marker[2:]):
        raise ValueError('invalid fixed dialogue bank marker')
    bank = (marker[2] - 64) * 64 + marker[3] - 64
    if bank >= count:
        raise ValueError('invalid fixed dialogue bank index')
    pointer, header = struct.unpack_from('<II', source, directory + bank * 8)
    start = pointer - cards.ROM_BASE
    size = (header & 0xFFFF) * 4
    flags = header & 0xFFFF0000
    limit = {0x00000000: 0xBE0, 0x40000000: 0x100, 0x80000000: 0x800, 0xC0000000: 0xBE0}[flags & 0xC0000000]
    if flags & 0x1FFF0000 != 0x04000000 or not 0 < size <= limit or size % 32 or not 0 <= start <= len(source) - size:
        raise ValueError('unexpected fixed dialogue bank layout')
    return bank, flags, limit, source[start:start + size]


def decorate_dialogue_bank(band, tiles, baseline, reserved):
    if reserved + len(tiles) // 32 > cards.END_SLOT - cards.FIRST_SLOT:
        raise ValueError('dialogue exceeds its shared font bank')
    return bytes(code + reserved if code >= 0x60 else code for code in band), baseline[:reserved * 32] + tiles


def decorate_save_dialogue(band, tiles, baseline):
    return decorate_dialogue_bank(band, tiles, baseline, 11)


def place_title_data(text):
    if '<' in text or '>' in text or '%' in text:
        raise ValueError('place title must have one plain line')
    patterns = {}
    band = cards.encode_band(text_pixels(text, FONT10, 72), patterns)
    return band, cards.tile_bytes(patterns)


def place_title_baseline(source, pointers, text, directory, count):
    records = {trade.read_record(source, pointer) for pointer in pointers}
    if len(records) != 1:
        raise ValueError('map pointers disagree on the scene title')
    record, = records
    band, tiles = place_title_data(text)
    marker = record[:4]
    bank, flags, limit, current = dialogue_bank(source, directory, count, marker)
    if record[4:] != band or current != tiles:
        raise ValueError('place title does not match v55')
    return record, bank, flags, limit


def menu_notice_data(source, pointers, original, replacement, directory, count):
    records = {trade.read_record(source, pointer) for pointer in pointers}
    if len(records) != 1:
        raise ValueError('menu notice pointers disagree')
    record, = records
    prefix = b'\x09' if record.startswith(b'\x09') else b''
    _, flags, limit, baseline = dialogue_bank(source, directory, count, record[len(prefix):len(prefix) + 4])
    body = record[len(prefix) + 4:]
    old_lines = original.split('<LINE>')
    new_lines = replacement.split('<LINE>')
    raw_lines = body.split(b'\x0a')
    if (len(new_lines) != len(old_lines) or [bool(line) for line in new_lines] != [bool(line) for line in old_lines]
            or any(len(line) > 18 or (line and not line.isprintable()) or '<' in line or '>' in line
                   for line in new_lines)):
        raise ValueError('keep the menu line layout and use at most 18 characters per line')
    characters = ''.join(dict.fromkeys(''.join(old_lines + new_lines).replace(' ', '')))
    _, bitmaps = race.render_label(characters, FONT8, len(characters) * 8)
    glyphs = dict(zip(characters, (bitmaps[start:start + 32] for start in range(0, len(bitmaps), 32)), strict=True))
    tiles = [baseline[start:start + 32] for start in range(0, len(baseline), 32)]
    mapped = {' ': 0x20}
    for line, raw in zip(old_lines, raw_lines, strict=True):
        for char, code in zip(line, raw, strict=True):
            if (char == ' ' and code != 0x20 or char != ' ' and
                    (not 0 <= code - 0x60 < len(tiles) or tiles[code - 0x60] != glyphs[char])):
                raise ValueError('menu notice does not match v55 glyphs')
            mapped[char] = code
    for char in characters:
        if char in mapped:
            continue
        glyph = glyphs[char]
        if glyph not in tiles:
            tiles.append(glyph)
        mapped[char] = 0x60 + tiles.index(glyph)
    if len(tiles) * 32 > limit or len(tiles) > cards.END_SLOT - cards.FIRST_SLOT:
        raise ValueError('menu notice exceeds its shared font bank capacity')
    encoded = b'\x0a'.join(bytes(mapped[char] for char in line) for line in new_lines)
    return record, prefix, encoded, b''.join(tiles), flags


def game_name_data(source, pointers, original, replacement, directory, count, template=GAME_INTRO):
    if (len(pointers) != 3 or not replacement.strip() or '%' in replacement or '<' in replacement or '>' in replacement):
        raise ValueError('expected a plain minigame name and three display pointers')
    for index, pointer in enumerate(pointers):
        record = trade.read_record(source, pointer)
        marker, old_band = record[:4], record[4:]
        bank, flags, limit, baseline = dialogue_bank(source, directory, count, marker)
        if index < 2:
            expected_flag = 0x84000000 if index == 0 else 0x04000000
            if flags != expected_flag:
                raise ValueError('unexpected minigame name bank flag')
            _, _, band, tiles, _ = menu_notice_data(source, (pointer,), original, replacement, directory, count)
        else:
            def intro(pattern, name):
                if pattern.count('<GAME>') != 1 or pattern.count('<LINE>') != 1 or '<GAME>' not in pattern.split('<LINE>')[0]:
                    raise ValueError('keep <GAME> on the first of two introduction lines')
                (band, tiles), = story_bands(pattern.replace('<GAME>', name))
                return band, tiles

            if flags != 0x04000000 or (old_band, baseline) != intro(GAME_INTRO, original):
                raise ValueError('minigame introduction does not match v55')
            band, tiles = intro(template, replacement)
        if len(tiles) > limit:
            raise ValueError('minigame name exceeds its font bank capacity')
        yield pointer, record, bank, flags, band, tiles


def menu_label_group_data(source, entries, changes, directory, count, companion_pointers):
    group = []
    shared = None
    for offset, pointers, original in entries:
        record, prefix, _, baseline, flags = menu_notice_data(source, pointers, original, original, directory, count)
        if prefix or (shared is not None and shared != baseline):
            raise ValueError('menu label group no longer shares a common font bank layout')
        shared = baseline
        text = changes.get(f'dialogue-{offset}', original)
        if len(text) != len(original) or '%' in text:
            raise ValueError(f'dialogue-{offset}: keep the original label width')
        band, glyphs = race.render_label(text, FONT8, len(original) * 8)
        group.append((pointers, record, baseline, flags, band, glyphs))
    companion = []
    for pointer in companion_pointers:
        record = trade.read_record(source, pointer)
        _, flags, _, baseline = dialogue_bank(source, directory, count, record[:4])
        if not baseline.startswith(shared):
            raise ValueError('companion menu notice no longer uses the shared label glyphs')
        companion.append(((pointer,), record, baseline, flags))
    start = max([len(shared), *(len(baseline) for _, _, baseline, _ in companion)]) // 32
    slots = [shared[index:index + 32] for index in range(0, len(shared), 32)]
    added = []
    encoded = []
    for pointers, record, baseline, flags, band, glyphs in group:
        codes = []
        for code in band:
            index = (code - 0x60) * 32
            tile = glyphs[index:index + 32]
            if tile in slots:
                codes.append(0x60 + slots.index(tile))
            else:
                if tile not in added:
                    added.append(tile)
                codes.append(0x60 + start + added.index(tile))
        encoded.append((pointers, record, baseline, flags, bytes(codes)))
    encoded.extend((pointers, record, baseline, flags, record[4:]) for pointers, record, baseline, flags in companion)
    if start + len(added) > cards.END_SLOT - cards.FIRST_SLOT:
        raise ValueError('menu label group exceeds the available font slots')
    for pointers, record, baseline, flags, band in encoded:
        bank, _, limit, _ = dialogue_bank(source, directory, count, record[:4])
        tiles = baseline.ljust(start * 32, b'\0') + b''.join(added) if added else baseline
        if len(tiles) > limit:
            raise ValueError('menu labels exceed the companion bank capacity')
        yield pointers, record, bank, flags, band, tiles


def game_launch_data(source, launch_banks, text):
    prefix = b'\x09%s\x0a\x0a'
    record = trade.read_record(source, GAME_LAUNCH_POINTER)
    old_codes, old_tiles = race.render_label(GAME_LAUNCH, FONT8, 144)
    if not record.startswith(prefix) or len(record) != len(prefix) + len(old_codes):
        raise ValueError('unexpected v55 minigame launch format')
    for tiles in launch_banks:
        for code, old_code in zip(record[len(prefix):], old_codes, strict=True):
            start = (code - 0x60) * 32
            previous = (old_code - 0x60) * 32
            if start < 0 or tiles[start:start + 32] != old_tiles[previous:previous + 32]:
                raise ValueError('minigame launch question does not match v55')
    if '%' in text:
        raise ValueError('minigame launch question must not contain format parameters')
    codes, tiles = race.render_label(text, FONT8, 144)
    start = max(map(len, launch_banks)) // 32
    if start + len(tiles) // 32 > cards.END_SLOT - cards.FIRST_SLOT:
        raise ValueError('minigame launch question exceeds the shared banks')
    return prefix + bytes(code + start for code in codes), start * 32, tiles


def opening_layout(source):
    if (source[0x4190A:0x4190E] != bytes.fromhex('9f f3 79 fb')
            or struct.unpack_from('<III', source, OPENING_TILES - 12) != (0x083E1020, 0x06000020, 0x040002C8)):
        raise ValueError('unexpected v55 opening caption loader')


def write_opening_caption(target, offset, text):
    _, groups = OPENING_CAPTIONS[offset]
    lines = text.split('<LINE>')
    parts = lines[0].split('<SEG>') + lines[1:]
    if (len(parts) != len(groups) or len(lines) != (1 if len(groups) == 1 else 2)
            or any(not part.strip() or not part.isprintable() or '<' in part or '>' in part for part in parts)):
        raise ValueError('keep the opening caption segment and line layout')
    font = cards.glyphs(FONT12, ''.join(parts))
    for (center, column, low, high, width), part in zip(groups, parts, strict=True):
        cursor = center - sum(font[char][0] for char in part) // 2
        pixels = set()
        for char in part:
            advance, dots = font[char]
            pixels.update((cursor + x, y + 1) for x, y in dots)
            cursor += advance
        if any(not (column * 8 <= x < (column + width) * 8 and 0 <= y < 16) for x, y in pixels):
            raise ValueError('opening caption exceeds its available tile area')
        for top, first in ((0, low), (8, high)):
            for index in range(width):
                left = (column + index) * 8
                tile = bytes(0xEE + ((x, y) in pixels) + 16 * ((x + 1, y) in pixels)
                             for y in range(top, top + 8) for x in range(left, left + 8, 2))
                address = OPENING_TILES + (first + index - 1) * 32
                target[address:address + 32] = tile


def title_prompt_layout(source):
    if (struct.unpack_from('<III', source, TITLE_PROMPT_POINTER) != (0x082F8A6C, 0x06008000, 0x0600B000)
            or source[TITLE_PROMPT_SOURCE:TITLE_PROMPT_SOURCE + 4] != b'\x90\xc0\x05\0'):
        raise ValueError('unexpected v55 title prompt graphics')


def replace_title_prompt(source, text):
    title_prompt_layout(source)
    if not text.strip() or not text.isprintable() or '<' in text or '>' in text:
        raise ValueError('enter a single line of plain title prompt text')
    font = cards.glyphs(FONT12, text)
    width = 8 * len(TITLE_PROMPT_ROWS[0])
    advance = sum(font[char][0] for char in text)
    cursor = (width - advance) // 2
    ink = set()
    for char in text:
        step, pixels = font[char]
        ink.update((cursor + x, y + 1) for x, y in pixels)
        cursor += step
    outline = {(x + dx, y + dy) for x, y in ink for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    if not ink or any(not (0 <= x < width and 0 <= y < 16) for x, y in outline):
        raise ValueError('title prompt exceeds its available tile area')
    pixels = dict.fromkeys(outline, 7)
    pixels.update(dict.fromkeys(ink, 8))
    tiles = bytearray(0x5C0)
    for row, tile_ids in enumerate(TITLE_PROMPT_ROWS):
        for column, tile_id in enumerate(tile_ids):
            start = tile_id * 32
            tiles[start:start + 32] = bytes(
                pixels.get((x, y), 0) | pixels.get((x + 1, y), 0) << 4
                for y in range(row * 8, row * 8 + 8) for x in range(column * 8, column * 8 + 8, 2))
    target = bytearray(source)
    address = cards.append_aligned(target, b'\xf0\xc0\x05\0' + tiles)
    struct.pack_into('<I', target, TITLE_PROMPT_POINTER, address)
    target.extend(b'\xff' * (-len(target) % 0x10000))
    if len(target) > 0x2000000:
        raise ValueError('ROM exceeds GBA ROM space')
    return bytes(target)


def battle_help_data(text, reserved):
    if text.count('<LINE>') != 1 or '%' in text:
        raise ValueError('battle help requires two plain lines')
    (band, tiles), = story_bands(text)
    encoded = b''.join(bytes((5, code - 0x40 + reserved)) if code >= 0x60 else bytes((code,)) for code in band)
    return encoded, tiles


def battle_menu_data(source, entries, changes, directory, count):
    by_offset = {offset: (pointers, text) for offset, pointers, text in entries if offset in BATTLE_MENU_OFFSETS}
    if set(by_offset) != set(BATTLE_MENU_OFFSETS):
        raise ValueError('incomplete battle menu group')
    reserved = 41
    indexed = [by_offset[offset] for offset in BATTLE_MENU_OFFSETS]
    texts = [changes.get(f'dialogue-{offset}', text) for offset, (_, text) in zip(BATTLE_MENU_OFFSETS, indexed, strict=True)]
    shared = None
    banks = []
    label_tiles = []
    for index, ((pointers, original), text) in enumerate(zip(indexed, texts, strict=True)):
        pointer, = pointers
        record = trade.read_record(source, pointer)
        bank, flags, limit, tiles = dialogue_bank(source, directory, count, record[:4])
        prefix = tiles[:reserved * 32]
        shared = prefix if shared is None else shared
        if prefix != shared or flags != 0xC4000000 or source.count(record[:4]) != 1:
            raise ValueError('unexpected shared battle menu bank')
        if index in BATTLE_HELP_INDEXES:
            expected, extra = battle_help_data(original, reserved)
            if record[4:] != expected or tiles != shared + extra:
                raise ValueError(f'battle help baseline does not match v55 at {pointer:#x}')
        else:
            old_codes, originals = race.render_label(original, FONT8, len(original) * 8)
            new_codes, replacement = race.render_label(text, FONT8, len(original) * 8)
            old_tiles = [originals[(code - 0x60) * 32:(code - 0x60 + 1) * 32]
                         for code in old_codes]
            if (tiles != shared or len(record[4:]) != len(old_tiles) or any(
                    not 0 <= code - 0x60 < reserved or shared[(code - 0x60) * 32:(code - 0x60 + 1) * 32] != tile
                    for code, tile in zip(record[4:], old_tiles, strict=True))):
                raise ValueError(f'battle label baseline does not match v55 at {pointer:#x}')
            label_tiles.append((index, new_codes, replacement))
        banks.append((pointer, record[:4], bank, flags, limit))
    slots = [shared[start:start + 32] for start in range(0, len(shared), 32)]
    labels = {}
    for index, codes, tiles in label_tiles:
        positions = []
        for code in codes:
            tile = tiles[(code - 0x60) * 32:(code - 0x60 + 1) * 32]
            if tile not in slots:
                slots.append(tile)
            positions.append(slots.index(tile))
        labels[index] = positions
    for index, (pointer, marker, bank, flags, limit) in enumerate(banks):
        tiles = b''.join(slots)
        if index in BATTLE_HELP_INDEXES:
            band, extra = battle_help_data(texts[index], len(slots))
            tiles += extra
        else:
            band = bytes(0x60 + position for position in labels[index])
        if len(tiles) > limit or len(tiles) > (cards.END_SLOT - cards.FIRST_SLOT) * 32:
            raise ValueError('battle menu glyphs exceed the shared bank capacity')
        yield pointer, marker + band, bank, flags, tiles


def dedicated_dialogue_data(text, line_breaks):
    if '%' in text or tuple(page.count('<LINE>') for page in text.split('<WAIT_PAGE>')) != line_breaks:
        raise ValueError('keep the original page and line breaks')
    patterns = {}
    pages = []
    for page in text.split('<WAIT_PAGE>'):
        pixels = text_pixels(page, FONT10, 144)
        pixels.extend([0] * (24 - len(pixels)))
        band = cards.encode_band(pixels, patterns)
        if len(patterns) > cards.END_SLOT - 0x26:
            raise ValueError('dialogue exceeds its dedicated font bank')
        pages.append(b''.join(bytes((5, code - 0x60 + 0x26)) if code >= 0x60 else bytes((code,)) for code in band))
    return b'\x09' + b'\x09\x0a\x0a'.join(pages) + b'\x09', cards.tile_bytes(patterns)


def dedicated_dialogue_baseline(source, offset):
    record_pointer, stub, text, line_breaks = DEDICATED_DIALOGUES[offset]
    record, tiles = dedicated_dialogue_data(text, line_breaks)
    pointer, vram, length = struct.unpack_from('<III', source, stub + 20)
    start = pointer - cards.ROM_BASE
    if ((start, vram, length) != (stub + 36, 0x0600E4C0, 0x04000000 | len(tiles) // 4)
            or source[start:start + len(tiles)] != tiles or trade.read_record(source, record_pointer) != record):
        raise ValueError('dedicated dialogue does not match v55')


def replace_fixed_dialogue(source, canonical, changes, entries):
    selected = list(dialogue_variants(source, canonical, changes, entries))
    if not selected:
        return source
    target = bytearray(source)
    count, directory = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    directory -= cards.ROM_BASE
    free = free_banks(source, directory, count)
    markers = Counter(match.group(1) for match in re.finditer(rb'(?=(\x05\x7f[\x40-\x7f]{2}))', source))
    separator = b'\x09\x0a\x0a'
    game_intro = changes.get('dialogue-game-intro', GAME_INTRO)
    game_launch = changes.get('dialogue-game-launch')
    game_records = {}
    if game_launch is not None or game_intro != GAME_INTRO:
        for offset, pointers, original in entries:
            if offset.startswith('game-') and offset not in ('game-intro', 'game-launch'):
                game_records[offset] = list(game_name_data(source, pointers, original,
                    changes.get(f'dialogue-{offset}', original), directory, count, game_intro))
        if len(game_records) != GAME_NAME_COUNT:
            raise ValueError('minigame templates require all name records')
    if game_launch is not None:
        question, start, tiles = game_launch_data(source, [records[1][-1] for records in game_records.values()], game_launch)
        for records in game_records.values():
            pointer, record, bank, flags, band, baseline = records[1]
            records[1] = (pointer, record, bank, flags, band, baseline.ljust(start, b'\0') + tiles)
        struct.pack_into('<I', target, GAME_LAUNCH_POINTER, cards.append_aligned(target, question + b'\0'))
    game_selected = {offset for _, offset, *_ in selected if offset.startswith('game-')}
    for offset, pointers, original in entries:
        if offset in game_records and offset not in game_selected:
            selected.append((f'dialogue-{offset}', offset, pointers, original, original))
    if any(offset in BATTLE_MENU_OFFSETS for _, offset, *_ in selected):
        for pointer, record, bank, flags, tiles in battle_menu_data(source, entries, changes, directory, count):
            struct.pack_into('<II', target, directory + bank * 8,
                             cards.append_aligned(target, tiles), flags | len(tiles) // 4)
            struct.pack_into('<I', target, pointer, cards.append_aligned(target, record + b'\0'))
    for key, offset, pointers, original, replacement in selected:
        try:
            if offset in OPENING_CAPTIONS:
                opening_layout(source)
                write_opening_caption(target, offset, replacement)
                continue
            if offset in MENU_LABELS:
                continue
            if offset in BATTLE_MENU_OFFSETS:
                continue
            if offset in ('game-intro', 'game-launch'):
                continue
            if offset.startswith('game-'):
                records = game_records.get(offset)
                if records is None:
                    records = game_name_data(source, pointers, original, replacement, directory, count)
                for pointer, record, bank, flags, band, tiles in records:
                    marker = record[:4]
                    if markers[marker] != 1 or source.count(source[pointer:pointer + 4]) != 1:
                        bank = next(free, None)
                    if bank is None:
                        raise ValueError('no unused font bank for a shared minigame name')
                    struct.pack_into('<II', target, directory + bank * 8,
                                     cards.append_aligned(target, tiles), flags | len(tiles) // 4)
                    address = cards.append_aligned(target, cards.bank_marker(bank) + band + b'\0')
                    struct.pack_into('<I', target, pointer, address)
                continue
            if offset in MENU_NOTICES:
                record, prefix, band, tiles, flags = menu_notice_data(source, pointers, original, replacement, directory, count)
                marker = record[len(prefix):len(prefix) + 4]
                bank, _, _, _ = dialogue_bank(source, directory, count, marker)
                if markers[marker] != 1 or source.count(source[pointers[0]:pointers[0] + 4]) > len(pointers):
                    bank = next(free, None)
                if bank is None:
                    raise ValueError('no unused font bank for a shared menu notice')
                struct.pack_into('<II', target, directory + bank * 8,
                                 cards.append_aligned(target, tiles), flags | len(tiles) // 4)
                address = cards.append_aligned(target, prefix + cards.bank_marker(bank) + band + b'\0')
                for pointer in pointers:
                    struct.pack_into('<I', target, pointer, address)
                continue
            if offset in PLACE_TITLES:
                record, bank, flags, limit = place_title_baseline(source, pointers, original, directory, count)
                band, tiles = place_title_data(replacement)
                if markers[record[:4]] != 1 or source.count(source[pointers[0]:pointers[0] + 4]) > len(pointers):
                    bank = next(free, None)
                if bank is None or len(tiles) > limit:
                    raise ValueError('place title exceeds its font bank capacity')
                struct.pack_into('<II', target, directory + bank * 8,
                                 cards.append_aligned(target, tiles), flags | len(tiles) // 4)
                address = cards.append_aligned(target, cards.bank_marker(bank) + band + b'\0')
                for pointer in pointers:
                    struct.pack_into('<I', target, pointer, address)
                continue
            if offset in DEDICATED_DIALOGUES:
                record_pointer, stub, _, line_breaks = DEDICATED_DIALOGUES[offset]
                dedicated_dialogue_baseline(source, offset)
                band, tiles = dedicated_dialogue_data(replacement, line_breaks)
                struct.pack_into('<I', target, stub + 20, cards.append_aligned(target, tiles))
                struct.pack_into('<I', target, stub + 28, 0x04000000 | len(tiles) // 4)
                struct.pack_into('<I', target, record_pointer, cards.append_aligned(target, band + b'\0'))
                continue
            record = trade.read_record(canonical, pointers[0])
            if any(trade.read_record(source, pointer) != record for pointer in pointers):
                raise ValueError('dialogue overlaps another changed entry')
            address_bytes = source[pointers[0]:pointers[0] + 4]
            exclusive = source.count(address_bytes) <= len(pointers)
            suffix = (b'' if offset in SHORT_DIALOGUES else b'\x09\x09' if record.endswith(b'\x09\x09') else b'\x09')
            if not record.startswith(b'\x09') or not record.endswith(suffix):
                raise ValueError('unexpected v55 dialogue framing')
            old_pages = record[1:len(record) - len(suffix)].split(separator)
            if [page.count('<LINE>') for page in original.split('<WAIT_PAGE>')] != [
                    page.count('<LINE>') for page in replacement.split('<WAIT_PAGE>')]:
                raise ValueError('keep the original page and line breaks')
            if ([page.count('<PAUSE>') for page in original.split('<WAIT_PAGE>')] !=
                    [page.count('<PAUSE>') for page in replacement.split('<WAIT_PAGE>')]):
                raise ValueError('keep pauses on their original page')
            new_pages = []
            height = 16 if offset in SHORT_DIALOGUES or offset == '16834c' else 24
            for raw, (old_band, old_tiles), (band, tiles) in zip(
                    old_pages, fixed_dialogue_bands(offset, original, height),
                    fixed_dialogue_bands(offset, replacement, height), strict=True):
                prefix = raw[:2] if raw.startswith(b'\x06') else b''
                marker = raw[len(prefix):len(prefix) + 4]
                bank, flags, limit, baseline = dialogue_bank(canonical, directory, count, marker)
                if offset == '1304d1':
                    old_band, old_tiles = decorate_save_dialogue(old_band, old_tiles, baseline)
                    band, tiles = decorate_save_dialogue(band, tiles, baseline)
                elif offset == '163d64' and len(raw) > 4:
                    reserved = raw[4] - 0x60
                    if not 0 <= reserved < len(baseline) // 32:
                        raise ValueError('unexpected invitation bank layout')
                    old_band, old_tiles = decorate_dialogue_bank(old_band, old_tiles, baseline, reserved)
                    band, tiles = decorate_dialogue_bank(band, tiles, baseline, reserved)
                if (raw[len(prefix) + 4:] != old_band or baseline != old_tiles
                        or dialogue_bank(source, directory, count, marker) != (bank, flags, limit, baseline)):
                    raise ValueError('dialogue font bank does not match v55')
                if tiles != old_tiles:
                    if len(tiles) > limit:
                        raise ValueError('dialogue glyphs overlap the tilemap')
                    if not exclusive or markers[marker] != 1:
                        bank = next(free, None)
                    if bank is None:
                        raise ValueError('no unused font bank for a shared dialogue page')
                    struct.pack_into('<II', target, directory + bank * 8,
                                     cards.append_aligned(target, tiles), flags | len(tiles) // 4)
                    marker = cards.bank_marker(bank)
                new_pages.append(prefix + marker + band)
            payload = b'\x09' + separator.join(new_pages) + suffix
            if len(payload) + 32 * payload.count(b'%d') > 0x280:
                raise ValueError('dialogue exceeds the formatter limit')
            address = cards.append_aligned(target, payload + b'\0')
            for pointer in pointers:
                struct.pack_into('<I', target, pointer, address)
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    for offsets, companion in MENU_LABEL_GROUPS:
        if not any(f'dialogue-{offset}' in changes for offset in offsets):
            continue
        current = bytes(target)
        group = [entry for entry in entries if entry[0] in offsets]
        if len(group) != len(offsets):
            raise ValueError('incomplete shared menu label group')
        for pointers, record, bank, flags, band, tiles in menu_label_group_data(
                current, group, changes, directory, count, companion):
            marker = record[:4]
            if current.count(current[pointers[0]:pointers[0] + 4]) > len(pointers):
                raise ValueError('unexpected shared menu label record')
            if current.count(marker) != 1:
                bank = next(free, None)
                if bank is None:
                    raise ValueError('no unused font bank for a shared menu label')
                marker = cards.bank_marker(bank)
            struct.pack_into('<II', target, directory + bank * 8,
                             cards.append_aligned(target, tiles), flags | len(tiles) // 4)
            address = cards.append_aligned(target, marker + band + b'\0')
            for pointer in pointers:
                struct.pack_into('<I', target, pointer, address)
    target.extend(b'\xff' * (-len(target) % 0x10000))
    if len(target) > 0x2000000:
        raise ValueError('translation exceeds the GBA ROM size limit')
    return bytes(target)


def replace_story(source, changes, worksheet):
    entries = [entry for entry in story_entries(worksheet) if entry[0] in changes]
    if not entries:
        return source
    target = bytearray(source)
    count, directory = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    directory -= cards.ROM_BASE
    free = free_banks(source, directory, count)
    page_break = b'\x09\x0a\x0a'
    for key, _, pointer, original in entries:
        try:
            record = trade.read_record(source, pointer)
            ending = b'\x09\x09' if key == 'story-1683bf' else b'\x09'
            if not record.startswith(b'\x09') or not record.endswith(ending):
                raise ValueError('unexpected v55 story framing')
            old_pages = record[1:-len(ending)].split(page_break)
            replacement = changes[key]
            if ([(page.count('<LINE>'), page.count('<PAUSE>')) for page in original.split('<WAIT_PAGE>')]
                    != [(page.count('<LINE>'), page.count('<PAUSE>')) for page in replacement.split('<WAIT_PAGE>')]):
                raise ValueError('keep the original page breaks, line breaks and pauses')
            for page, (encoded, tiles) in zip(old_pages, story_bands(original), strict=True):
                _, old_tiles = trade.bank_data(source, directory, count, page[:4])
                if page[4:] != encoded or old_tiles != tiles:
                    raise ValueError('story dialogue baseline does not match v55 ROM')
            bands = list(story_bands(replacement))
            if 1 + len(ending) + len(page_break) * (len(bands) - 1) + sum(4 + len(band) for band, _ in bands) > 0x280:
                raise ValueError('story dialogue exceeds the formatter limit')
            pages = []
            for band, tiles in bands:
                bank = next(free, None)
                if bank is None:
                    raise ValueError('no unused story font banks')
                cards.install_bank(target, bank, tiles)
                pages.append(cards.bank_marker(bank) + band)
            address = cards.append_aligned(target, b'\x09' + page_break.join(pages) + ending + b'\0')
            struct.pack_into('<I', target, pointer, address)
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def replace_mask_help(source, changes):
    entries = (*MASK_HELP, MASK_SELL)
    if not any(key in changes for key, *_ in entries):
        return source
    target = bytearray(source)
    count, directory = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    directory -= cards.ROM_BASE
    free = free_banks(source, directory, count)
    for key, _, original, pointers in entries:
        if key not in changes:
            continue
        record = trade.read_record(source, pointers[0])
        prefix = bytes.fromhex('05 80 05 81 05 82') if key == 'mask-album-help' else b''
        marker = record[len(prefix):len(prefix) + 4]
        entry, bank_tiles = trade.bank_data(source, directory, count, marker)
        body = record[len(prefix) + 4:]
        first_code = trade.FIRST_CODE
        slots = min((code - first_code for code in body if code >= first_code), default=0) if prefix else 0
        if not record.startswith(prefix) or (prefix and not 0 < slots < len(bank_tiles) // 32):
            raise ValueError(f'{key}: unexpected mask help prefix')
        if len({cards.read_word(source, pointer) for pointer in pointers}) != 1:
            raise ValueError(f'{key}: editor screen pointers no longer agree')

        def render(text):
            if text.count('<LINE>') != original.count('<LINE>') or '%' in text:
                raise ValueError(f'{key}: keep the original line count and use plain text')
            pixels = text_pixels(text, FONT10, 144)
            if prefix:
                pixels[:12] = [row << 24 for row in pixels[:12]]
                if max(map(int.bit_length, pixels)) > 144:
                    raise ValueError(f'{key}: leave room for the player name on the first line')
            patterns = {}
            band = cards.encode_band(pixels, patterns)
            if prefix:
                band = band.removeprefix(b'   ')
            if slots + len(patterns) > cards.END_SLOT - cards.FIRST_SLOT:
                raise ValueError(f'{key}: mask help exceeds the available font slots')
            return bytes(code + slots if code >= first_code else code for code in band), cards.tile_bytes(patterns)

        old_band, old_tiles = render(original)
        if body != old_band or bank_tiles[slots * 32:] != old_tiles:
            raise ValueError(f'{key}: mask help baseline does not match v55 ROM')
        band, tiles = render(changes[key])
        if prefix:
            payload = bank_tiles[:slots * 32] + tiles
            struct.pack_into('<II', target, entry, cards.append_aligned(target, payload), 0x04000000 | len(payload) // 4)
        else:
            bank = next(free, None)
            if bank is None:
                raise ValueError(f'{key}: no unused font banks')
            cards.install_bank(target, bank, tiles)
            marker = cards.bank_marker(bank)
        address = cards.append_aligned(target, prefix + marker + band + b'\0')
        for pointer in pointers:
            struct.pack_into('<I', target, pointer, address)
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def mask_button_pixels(text):
    if not 1 <= len(text) <= 2 or not text.isprintable() or any(char.isspace() or char in '<>%' for char in text):
        raise ValueError('enter one or two plain button characters')
    font = cards.glyphs(FONT10, text, 10)
    top = 4 if len(text) == 2 else 10
    pixels = set()
    for index, char in enumerate(text):
        advance, dots = font[char]
        ink = set(dots)
        pixels.update((x, y + top + 13 * index) for x in range(9, 23) for y in range(11)
                      if ((x - 9) * advance // 14, 3 + y * 10 // 11) in ink)
    if not pixels:
        raise ValueError('button label has no visible glyphs')
    return pixels


def replace_mask_buttons(source, changes):
    if not any(key in changes for key, *_ in MASK_BUTTONS):
        return source
    pointers = {cards.read_word(source, offset) for offset in MASK_BUTTON_POINTERS}
    if len(pointers) != 1:
        raise ValueError('mask button screens do not share their graphics')
    address = pointers.pop() - cards.ROM_BASE
    size = 0xE00
    header = (size << 8 | 0xF0).to_bytes(4, 'little')
    if not 0 <= address <= len(source) - 4 - size or source[address:address + 4] != header:
        raise ValueError('unexpected v55 mask button graphics format')
    payload = bytearray(source[address + 4:address + 4 + size])
    for key, original, offset in MASK_BUTTONS:
        if key not in changes:
            continue
        try:
            old_pixels = mask_button_pixels(original)
            new_pixels = mask_button_pixels(changes[key])
            for y in range(4, 28):
                for x in range(4, 28):
                    pos = offset + (y // 8 * 4 + x // 8) * 32 + y % 8 * 4 + x % 8 // 2
                    shift = 4 * (x % 2)
                    fill = 8 if y < 16 else 7
                    if (payload[pos] >> shift) & 15 != (13 if (x, y) in old_pixels else fill):
                        raise ValueError('button baseline does not match v55 ROM')
                    color = 13 if (x, y) in new_pixels else fill
                    payload[pos] = payload[pos] & ~(15 << shift) | color << shift
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    target = bytearray(source)
    new_address = cards.append_aligned(target, header + payload)
    for pointer in MASK_BUTTON_POINTERS:
        struct.pack_into('<I', target, pointer, new_address)
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def replace_field(source, baseline, changes):
    entries = tuple(field_entries())
    if not any(key in changes for key, *_ in (*entries, *FIELD_EVENTS)):
        return source
    target = bytearray(source)
    count, directory = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    directory -= cards.ROM_BASE
    if any(key in changes for key, _, _ in entries[:3]):
        rows = []
        markers = set()
        for index, (key, _, original) in enumerate(entries[:3]):
            pointer = 0x136688 + index * 4
            previous = trade.read_record(baseline, pointer)
            marker = previous[:4]
            markers.add(marker)
            bank, tiles = trade.bank_data(source, directory, count, marker)
            suffix = b'\x0d' if previous.endswith(b'\x0d') else b''
            old_label = previous[4:len(previous) - len(suffix)]
            old_codes, old_tiles = race.render_label(original, FONT8, 128)
            if ([trade.tile_at(tiles, code) for code in old_label]
                    != [trade.tile_at(old_tiles, code) for code in old_codes]):
                raise ValueError(f'{key}: wish label baseline does not match v55 ROM')
            text = changes.get(key, original)
            if text != text.strip() or '%' in text:
                raise ValueError(f'{key}: expected a plain wish label')
            rows.append((pointer, marker, suffix, text))
        if len(markers) != 1 or baseline.count(marker) != len(rows):
            raise ValueError('wish choices no longer share an exclusive bank')
        patterns = {}
        for pointer, marker, suffix, text in rows:
            codes, tiles = race.render_label(text, FONT8, 8 * (16 - len(suffix)))
            label = bytearray()
            for code in codes:
                tile = trade.tile_at(tiles, code)
                label.append(patterns.setdefault(tile, trade.FIRST_CODE + len(patterns)))
            struct.pack_into('<I', target, pointer,
                             cards.append_aligned(target, marker + label + suffix + b'\0'))
        payload = b''.join(patterns)
        struct.pack_into('<II', target, bank, cards.append_aligned(target, payload), 0x04000000 | len(payload) // 4)

    free = free_banks(source, directory, count)
    recruit = ((key, context, original, (pointer,), b'\x09\x06\x63', 0x04000000)
               for (key, context, original), pointer in zip(entries[3:], RECRUIT_LITERALS, strict=True))
    for key, _, original, locations, prefix, flags in (*recruit, *FIELD_EVENTS):
        if key not in changes:
            continue
        patterns = {}
        expected = text_band(original, FONT10, patterns, 144)
        suffix = expected + b'\x09\0'
        tiles = cards.tile_bytes(patterns)
        matches = []
        for pointer in locations:
            address = cards.read_word(baseline, pointer) - cards.ROM_BASE
            if not 0 <= address < len(baseline) - len(prefix) - 4:
                continue
            start = address + len(prefix)
            marker = baseline[start:start + 4]
            if (baseline[address:start] != prefix or marker[:2] != b'\x05\x7f'
                    or not all(64 <= value < 128 for value in marker[2:])
                    or baseline[start + 4:start + 4 + len(suffix)] != suffix):
                continue
            old_bank = (marker[2] - 64) * 64 + marker[3] - 64
            if old_bank >= count:
                continue
            tile_addr, header = struct.unpack_from('<II', baseline, directory + old_bank * 8)
            tile_addr -= cards.ROM_BASE
            if header == flags | len(tiles) // 4 and baseline[tile_addr:tile_addr + len(tiles)] == tiles:
                matches.append(pointer)
        expected_count = 1 if isinstance(locations, range) else len(locations)
        if len(matches) != expected_count or len({cards.read_word(source, pointer) for pointer in matches}) != 1:
            raise ValueError(f'{key}: field notice baseline does not match v55 ROM')
        if '<LINE>' in changes[key] or '%' in changes[key]:
            raise ValueError(f'{key}: enter one plain line')
        patterns = {}
        encoded = text_band(changes[key], FONT10, patterns, 144)
        bank = next(free, None)
        if bank is None:
            raise ValueError(f'{key}: no unused font banks')
        payload = cards.tile_bytes(patterns)
        cards.install_bank(target, bank, payload)
        struct.pack_into('<I', target, directory + bank * 8 + 4, flags | len(payload) // 4)
        address = cards.append_aligned(target, prefix + cards.bank_marker(bank) + encoded + b'\x09\0')
        for pointer in matches:
            struct.pack_into('<I', target, pointer, address)
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def free_banks(source, table, count):
    return (bank for bank in range(count) if source[table + bank * 8:table + bank * 8 + 8] == bytes(8)
            and cards.bank_marker(bank) not in source)


def replace_cards(source, changes, card_rows):
    edited = []
    for original in card_rows:
        row = dict(original)
        for field, suffix in CARD_BASE_FIELDS:
            key = f"card-{row['card']}{suffix}"
            if key in changes:
                text = changes[key]
                if not text or not text.isprintable() or text != text.strip() or '<' in text or '>' in text:
                    raise ValueError(f'{key}: enter a plain festival label')
                row[field] = text
        if row != original:
            edited.append(row)
    if not edited:
        return source
    count, table = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    return cards.render_cards(bytearray(source), FONT12, edited,
                              free_banks(source, table - cards.ROM_BASE, count))


def replace_prompts(source, changes, font_path):
    if not any(key in changes for key, *_ in PROMPTS + SHOP_HELP):
        return source
    count, table = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    table -= cards.ROM_BASE
    free = free_banks(source, table, count)
    target = bytearray(source)
    for key, _, pointers, original in PROMPTS + SHOP_HELP:
        if key not in changes:
            continue
        try:
            if changes[key].count('<LINE>') != original.count('<LINE>'):
                raise ValueError('keep the same number of lines as v55')
            offset = cards.read_word(source, pointers[0]) - cards.ROM_BASE
            previous = source[offset:source.index(0, offset)]
            marker_offset = previous.index(b'\x05\x7f')
            baseline_band = text_band(original, font_path, {})
            payload = previous[marker_offset + 4:]
            prefix_size = len(payload) - len(baseline_band)
            if prefix_size < 0 or (prefix_size and (key not in ('rps-choose', 'rps-unselected')
                                                   or payload[prefix_size - 1] != 10)):
                raise ValueError('unexpected v55 text record')
            patterns = {}
            encoded = text_band(changes[key], font_path, patterns)
            bank = next(free, None)
            if bank is None:
                raise ValueError('no unused font banks')
            cards.install_bank(target, bank, cards.tile_bytes(patterns))
            replacement = (previous[:marker_offset] + cards.bank_marker(bank) + payload[:prefix_size]
                           + encoded + b'\0')
            address = cards.append_aligned(target, replacement)
            for pointer in pointers:
                if cards.read_word(source, pointer) != cards.ROM_BASE + offset:
                    raise ValueError('unexpected v55 text pointer')
                struct.pack_into('<I', target, pointer, address)
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    target.extend(b'\xff' * (-len(target) % 0x10000))
    if len(target) > 0x2000000:
        raise ValueError('ROM exceeds GBA ROM space')
    return bytes(target)


def replace_rewards(source, changes):
    if not any(key.startswith('reward-') for key in changes):
        return source
    target = bytearray(source)
    _, table = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    for index, name in enumerate(REWARD_ITEMS):
        key = f'reward-{index + 1:02d}'
        if key not in changes:
            continue
        try:
            pointer = REWARD_TABLE + index * 4
            offset = cards.read_word(source, pointer) - cards.ROM_BASE
            previous = source[offset:source.index(0, offset)]
            marker = previous[3:7]
            if (previous[:5] != b'\x09\x06\x63\x05\x7f' or previous[-1:] != b'\x09'
                    or not all(64 <= value < 128 for value in marker[2:]) or source.count(marker) != 1):
                raise ValueError('unexpected or shared v55 reward bank')
            bank = (marker[2] - 64) * 64 + marker[3] - 64
            patterns = {}
            baseline = text_band(f'獲得了{name}！', FONT10, patterns, 144)
            baseline_tiles = cards.tile_bytes(patterns)
            tile_addr = cards.read_word(source, table - cards.ROM_BASE + bank * 8) - cards.ROM_BASE
            if (baseline != previous[7:-1] or
                    baseline_tiles != source[tile_addr:tile_addr + len(baseline_tiles)]):
                raise ValueError('reward wording does not match v55 ROM')
            if '<LINE>' in changes[key]:
                raise ValueError('item reward must stay on one line')
            patterns = {}
            encoded = text_band(changes[key], FONT10, patterns, 144)
            cards.install_bank(target, bank, cards.tile_bytes(patterns))
            struct.pack_into('<I', target, pointer,
                             cards.append_aligned(target, previous[:7] + encoded + b'\x09\0'))
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def read_base():
    base = (PACKAGE / 'output' / f'{BASE_STEM}.gba').read_bytes()
    if hashlib.sha256(base).hexdigest() != BASE_SHA:
        raise ValueError('expected the released v55 ROM')
    return base


def main():
    parser = argparse.ArgumentParser(description='Build AMMJ translations from a TSV on top of v55.')
    commands = parser.add_subparsers(dest='command', required=True)
    export = commands.add_parser('export')
    export.add_argument('sheet', type=Path)
    build = commands.add_parser('build')
    build.add_argument('sheet', type=Path)
    build.add_argument('output', type=Path)
    build.add_argument('--version', type=int, required=True)
    for command in (export, build):
        command.add_argument('--full', action='store_true', help='use the expanded v55 catalog')
    args = parser.parse_args()
    try:
        original = PACKAGE / 'original-ammj-rev1.gba'
        original_bytes = original.read_bytes()
        if len(original_bytes) != 0x400000 or crc32(original_bytes) != SOURCE_CRC:
            raise ValueError('expected the clean AMMJ revision 1 ROM')
        card_rows = read_card_baseline(PACKAGE / CATALOG_SHEET, original_bytes)
        canonical = base = read_base()
        comments = ()
        vwf_data = None
        worksheet = None
        if args.full:
            vwf_data = vwf.collect(base, FONT10)
            with (PACKAGE / 'dialogue-v55-index.json').open(encoding='utf-8') as stream:
                fixed_dialogue = json.load(stream)
            worksheet = read_reference_rows(PACKAGE / COVERAGE_REPORT)
            comments = tuple(race.comment_entries(original_bytes, worksheet))
            baseline = list(full_catalog(card_rows, vwf_data[0], comments, worksheet, fixed_dialogue))
        else:
            baseline = list(catalog(card_rows))
        if args.command == 'export':
            with args.sheet.open('x', encoding='utf-8-sig', newline='') as stream:
                writer = csv.DictWriter(stream, FIELDS, dialect='excel-tab')
                writer.writeheader()
                writer.writerows(baseline)
            return

        changes = read_changes(args.sheet, baseline, worksheet)
        if args.version < 55 or (changes and args.version == 55):
            raise ValueError('use version 56 or higher for modified translations')
        base = replace_prompts(base, changes, FONT10)
        base = replace_rewards(base, changes)
        base = items.replace_help(base, changes, FONT10, text_band)
        base = items.replace_names(base, changes, FONT8, REWARD_ITEMS)
        base = race.replace_menus(base, changes, FONT8, FONT10, text_band, comments)
        base = race.replace_graphics(base, changes, FONT10)
        if vwf_data and any(key in vwf_data[0] for key in changes):
            base = vwf.replace(base, changes, vwf_data)
        base = trade.replace(base, changes, FONT8, FONT10, REWARD_ITEMS)
        base = trade.replace_buy(base, canonical, changes, FONT8, REWARD_ITEMS)
        base = trade.replace_shared_buy(base, canonical, changes, FONT8, REWARD_ITEMS)
        base = replace_field(base, canonical, changes)
        base = replace_mask_help(base, changes)
        base = replace_mask_buttons(base, changes)
        if args.full:
            base = replace_story(base, changes, worksheet)
            base = replace_fixed_dialogue(base, canonical, changes, fixed_dialogue)
        base = replace_cards(base, changes, card_rows)
        if TITLE_PROMPT_ID in changes:
            base = replace_title_prompt(base, changes[TITLE_PROMPT_ID])
        args.output.mkdir()
        stem = BASE_STEM if args.version == 55 else f'{STEM}{args.version}'
        rom = args.output / f'{stem}.gba'
        bps = rom.with_suffix('.bps')
        with rom.open('xb') as stream:
            stream.write(base)
        subprocess.run([str(PACKAGE / 'flips/flips.exe'), '--create', '--bps', str(original),
                        str(rom.resolve()), str(bps.resolve())], check=True)
        if not bps.is_file():
            raise ValueError('Flips did not produce a BPS file')
        print(f'{len(changes)} updated rows: {rom}, {bps}')
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()