import struct

import festival_card_12px_patch as cards
from race_translation import render_label


HELP_TABLE = 0x135A94
HELP_CATEGORY = 'item-help'
NAME_CATEGORY = 'item-list-name'
IMPORTANT_LIST = 0x5B0
ORDINARY_LIST = 0x370
SHARED_NAMES = {65, 66, 73}
DESCRIPTIONS = (
    '村長送給飯糰村<LINE>大家的伴手禮。',
    '營養滿分！<LINE>吃了就不怕感冒！',
    '不管多沒精神，<LINE>有了它就能元氣百倍！',
    '交給飛燕仙人，<LINE>就能學到飛燕之術！',
    '敲響後，清脆的鐘聲<LINE>會讓人神清氣爽地醒來！',
    '上面寫著治肚子痛的<LINE>藥方和材料！',
    '無論肚子有多痛，<LINE>喝了馬上就好！',
    '上面寫著天下第一<LINE>冷笑話大賽的題目！',
    '柿太郎留下的信。<LINE>寫著冷笑話題目的藏處！',
    '一揮就能砍倒十棵樹……<LINE>感覺是這樣啦。',
    '一叉就能抓十條魚……<LINE>也許吧。',
    '穿上就會變漂亮……<LINE>真的嗎？',
    '躺下就能做個好夢……<LINE>但願如此。',
    '花開爺爺託付的東西。<LINE>送去給金太郎吧！',
    '方便的小道具，<LINE>能查看到目前為止的步數！',
    '可以查看至今收集到的<LINE>祭典卡片！',
    '穿上後，<LINE>不管怎麼看都像隻狗！',
    '映照真正的模樣，<LINE>也照出真實的內心！',
    '閃耀的勇氣證明，<LINE>能解除通往鬼島的封印！',
    '可以打開<LINE>飯糰村的門！',
    '被它搔癢時，<LINE>很少有人忍得住！',
    '有股令人懷念的味道。<LINE>（1次）',
    '脆脆的，吃了就停不下來！<LINE>（1次）',
    '喝茶就要配仙貝！<LINE>（1次）',
    '塞滿細紅豆沙，<LINE>好吃得不得了！（1次）',
    '包著滿滿的紅豆餒，<LINE>吃再多都不膩！（1次）',
    '說到桃太郎旅途的夥伴，<LINE>當然就是它！（1次）',
    '酸甜梅子飯糰，<LINE>讓人懷念的味道。（1次）',
    '冰涼的羊羹，<LINE>甜度剛剛好。（1次）',
    '南蠻傳來的長崎蛋糕，<LINE>帶著異國風味！（1次）',
    '熱呼呼的石烤地瓜！<LINE>（1次）',
    '花咲村做的名產櫻餅。<LINE>（1次）',
    '用小蘋果做的甜甜糖蘋果。<LINE>（1次）',
    '酸酸甜甜的杏子糖。<LINE>（1次）',
    '圓圓的，也叫太鼓燒。<LINE>（1次）',
    '紅豆餡多到魚尾巴！<LINE>（1次）',
    '蓬鬆香甜，入口即化！<LINE>（1次）',
    '巧克力加香蕉，<LINE>一根享受兩種美味！（1次）',
    '醬汁的香味真難抗拒！<LINE>（1次）',
    '裡頭包著大塊章魚！<LINE>（1次）',
    '整隻超大魷魚串烤！<LINE>（1次）',
    '北海道產的美味烤玉米！<LINE>（1次）',
    '分量十足的關西大阪燒！<LINE>（1次）',
    '手頭緊就來炒盤豆芽吧！<LINE>（1次）',
    '煮火鍋少不了大白菜！<LINE>（1次）',
    '金平牛蒡是奶奶的拿手菜。<LINE>（1次）',
    '秋天的茄子，<LINE>大家一起吃吧！（1次）',
    '醃漬蕪菁，<LINE>爽脆可口！（1次）',
    '連兔子都愛吃！<LINE>（1次）',
    '涼拌菠菜，<LINE>家常的小菜。（1次）',
    '鹽烤秋刀魚，<LINE>最搭蘿蔔泥！（1次）',
    '你是不是一邊剝皮一邊哭？<LINE>（1次）',
    '新鮮小黃瓜的口感就是不同！<LINE>（1次）',
    '花語：小小的幸福。<LINE>（1次）',
    '花語：自戀。<LINE>（1次）',
    '花語：愛吹牛。<LINE>（1次）',
    '花語：熱戀。<LINE>（1次）',
    '花語：謊言。<LINE>（1次）',
    '能在靠海的河裡捕到。<LINE>（1次）',
    '小心細刺卡喉嚨！<LINE>（1次）',
    '說到竹筴魚，就想到剖開曬乾。<LINE>（1次）',
    '這就是有名的目黑秋刀魚？<LINE>（1次）',
    '適合燉煮或味噌醃漬！<LINE>（1次）',
    '漫畫、贈品、遊戲資訊，<LINE>內容豐富！（1次）',
    '銷量第一的週刊！<LINE>突破千萬冊！（1次）',
    '收錄前兩部分的攻略，<LINE>有它就沒問題！（1次）',
    '貧窮神的最愛！<LINE>用了這個會……？',
    '按下會發出叮咚聲。<LINE>用了這個會……？',
    '滿滿都是算術題！<LINE>用了這個會……？',
    '一組有兩顆骰子。<LINE>用了這個會……？',
    '一段時間內，在村外<LINE>不會遇到鬼。（1次）',
    '往返兔龜村與竹取村<LINE>所使用的船票。',
    '賣掉就能換錢！<LINE>（店家用1次）',
    '請帶到點心兌換處。<LINE>（店家用1次）',
    '請帶到高級料亭。<LINE>（店家用1次）',
    '上面寫著猜謎的答案，<LINE>不必遇到猜謎鬼！（1次）',
    '算術鬼討厭漢字，<LINE>使用後暫不靠近。（1次）',
    '使用後一段時間內，<LINE>同點狸貓不會靠近。（1次）',
    '貧窮神愛烤味噌，<LINE>卻討厭焦味噌。（永久）',
    '本來應該會招來鬼，<LINE>但天邪鬼愛唱反調。（永久）',
    '光是帶在身上，<LINE>好像就會被逮捕！（永久）',
    '有了它，討厭的傢伙<LINE>也不敢現身。（永久）',
)


def help_entries():
    for index, text in enumerate(DESCRIPTIONS, 1):
        yield f'item-help-{index:02d}', HELP_TABLE + index * 4, text


def name_entries(names):
    for index, name in enumerate(names, 1):
        if index in SHARED_NAMES:
            continue
        tables = (IMPORTANT_LIST,) if index <= 21 else (ORDINARY_LIST,)
        if index == 72:
            tables = (ORDINARY_LIST, IMPORTANT_LIST)
        yield f'item-list-name-{index:02d}', name, index, tables


def replace_names(source, changes, font, names):
    entries = [(key, name, index, lists) for key, name, index, lists in name_entries(names) if key in changes]
    if not entries:
        return source
    target = bytearray(source)
    count, table = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    table -= cards.ROM_BASE
    for key, original, index, lists in entries:
        try:
            old_encoded, old_tiles = render_label(original, font, 64)
            encoded, tiles = render_label(changes[key], font, 64)
            for listing in lists:
                pointer = cards.read_word(source, listing) - cards.ROM_BASE + index * 4
                address = cards.read_word(source, pointer) - cards.ROM_BASE
                previous = source[address:source.index(0, address)]
                marker = previous[:4]
                if (marker[:2] != b'\x05\x7f' or not all(64 <= value < 128 for value in marker[2:])
                        or source.count(marker) != 1):
                    raise ValueError('unexpected or shared v55 item name bank')
                bank = (marker[2] - 64) * 64 + marker[3] - 64
                if bank >= count:
                    raise ValueError('unexpected v55 item name bank index')
                entry = table + bank * 8
                tile_addr, header = struct.unpack_from('<II', source, entry)
                tile_addr -= cards.ROM_BASE
                if header & 0xFFFF0000 != 0x04000000 or len(previous) - 4 != len(old_encoded):
                    raise ValueError('unexpected v55 item name format')
                for actual, expected in zip(previous[4:], old_encoded, strict=True):
                    old_slot, ref_slot = actual - 0x60, expected - 0x60
                    if (not 0 <= old_slot < (header & 0xFFFF) // 8 or
                            source[tile_addr + old_slot * 32:tile_addr + (old_slot + 1) * 32]
                            != old_tiles[ref_slot * 32:(ref_slot + 1) * 32]):
                        raise ValueError('item name baseline does not match v55 ROM')
                struct.pack_into('<II', target, entry, cards.append_aligned(target, tiles),
                                 0x04000000 | len(tiles) // 4)
                struct.pack_into('<I', target, pointer,
                                 cards.append_aligned(target, marker + encoded + b'\0'))
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)


def replace_help(source, changes, font, text_band):
    if not any(key in changes for key, *_ in help_entries()):
        return source
    target = bytearray(source)
    count, table = struct.unpack_from('<II', source, cards.RENDERER_COUNT)
    table -= cards.ROM_BASE
    for key, pointer, original in help_entries():
        if key not in changes:
            continue
        try:
            address = cards.read_word(source, pointer) - cards.ROM_BASE
            previous = source[address:source.index(0, address)]
            marker = previous[:4]
            if (marker[:2] != b'\x05\x7f' or not all(64 <= value < 128 for value in marker[2:])
                    or source.count(marker) != 1):
                raise ValueError('unexpected or shared v55 item description bank')
            bank = (marker[2] - 64) * 64 + marker[3] - 64
            if bank >= count:
                raise ValueError('unexpected v55 item bank index')
            entry = table + bank * 8
            tile_addr, header = struct.unpack_from('<II', source, entry)
            tile_addr -= cards.ROM_BASE
            tile_start = 0x40 + cards.FIRST_SLOT
            slots = min(code for code in previous[4:] if code >= tile_start) - tile_start
            prefix = source[tile_addr:tile_addr + 32 * slots]

            def render(text):
                if text.count('<LINE>') != 1:
                    raise ValueError('keep two lines separated by <LINE>')
                patterns = {}
                encoded = text_band(text, font, patterns, 144)
                if slots + len(patterns) > cards.END_SLOT - cards.FIRST_SLOT:
                    raise ValueError('item description exceeds the remaining font slots')
                return (bytes(code + slots if code >= tile_start else code for code in encoded),
                        prefix + cards.tile_bytes(patterns))

            old_encoded, old_tiles = render(original)
            flag = header & 0x80000000
            if (previous[4:] != old_encoded or source[tile_addr:tile_addr + len(old_tiles)] != old_tiles
                    or header != flag | 0x04000000 | len(old_tiles) // 4):
                raise ValueError('item description baseline does not match v55 ROM')
            encoded, tiles = render(changes[key])
            if len(tiles) > max(0x800, len(old_tiles)):
                raise ValueError('item description font bank exceeds its capacity')
            struct.pack_into('<II', target, entry, cards.append_aligned(target, tiles),
                             flag | 0x04000000 | len(tiles) // 4)
            struct.pack_into('<I', target, pointer,
                             cards.append_aligned(target, marker + encoded + b'\0'))
        except ValueError as error:
            raise ValueError(f'{key}: {error}') from error
    target.extend(b'\xff' * (-len(target) % 0x10000))
    return bytes(target)