# 桃太郎祭典 漢化

## 套用補丁

請先準備合法取得、未經修改的日文原版 ROM。

用 [Flips](https://github.com/Sir-Walrus/Flips/releases/tag/v198) 將 [v55 BPS](output/momotarou-zh-tw-v55%28wdc%29.bps) 套用到該 ROM，另存為 `momotarou-zh-tw-v55(wdc).gba`。只套用補丁不需要 Python，也不需要事先準備 v55 GBA。

## 修改譯文

開啟 UTF-8 的[譯文總表](translation-v55-mask-parts.tsv)，**只改 `zh_tw`**，保留其他欄位與原有的換行、翻頁及變數標記，例如 `<LINE>`、`<WAIT_PAGE>`、`<%s>`。祭典卡名稱、地點和顯示日期分別在 `card-001`、`card-001-region`、`card-001-date` 等列；改譯不會改變遊戲內日期。

[覆蓋盤點](dialogue-coverage-v55.json)可用來查稿對應的總表 ID。這可能不是全遊戲的對話覆蓋率；未支援的內容會保留日文原狀。不要手動修改盤點檔，建置時仍會讀取它。

## 建置與驗證

需要 Python 3.12 和套件內的 Flips，不需安裝 Python 套件。請保留完整套件，包括日文原版、譯文總表及盤點資料，並將套用補丁產生的 `momotarou-zh-tw-v55(wdc).gba` 放在 `output/` 作為底本。從本資料夾執行：

```powershell
python -B tools/build_translation.py build translation-v55-mask-parts.tsv release-v56 --version 56 --full
```

`release-v56` 必須尚不存在。建置會在其中產出 `.gba` 和 `.bps`，不覆蓋 v55。改過譯文請用 `56` 或更高的未使用版號；重建原 v55 請用未改譯的總表、`--version 55` 和新的輸出資料夾。

可執行 `python -B tools/test_fixed_dialogue.py` 驗證 v55 重建及 BPS 回套。發佈前，仍請用模擬器查看改過的畫面。

## 免責聲明

本補丁為非官方繁體中文翻譯，與原遊戲的開發商、發行商及權利人無關，亦未獲其背書。原遊戲、商標及素材的權利歸各權利人所有。請使用依法取得的原版 ROM；分享翻譯時只分享 BPS，不散布原版或已修改的 ROM。

本補丁與工具按現況提供，不保證與所有模擬器、硬體或存檔相容。使用前請備份原版 ROM、存檔與即時存檔。在法律允許的範圍內，作者與貢獻者不對使用本補丁或工具造成的資料遺失或其他損失負責。

