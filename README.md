# 千金股存活率燈號系統 (HighStock Survival Rate Signal)

台股高價股（千金股）存活率監控系統，透過追蹤高價股的整體平均位置來判斷市場溫度，產出紅／黃／綠燈號，作為倉位管理的參考依據。

## 系統概念

- **千金股（高價股）** 是市場資金最活躍的標的，其整體表現可反映大盤多空氛圍
- 系統計算高價股相對於均線的平均位置，量化為「存活率」
- 根據存活率高低產出燈號，燈號用於決定進場時的倉位大小（帶多少籌碼上桌）
- 搭配技術分析模組（布林通道、RSI 等）輔助判斷

## 功能模組

| 模組 | 說明 |
|------|------|
| `Main.py` | 主程式：每日執行，計算燈號、產出報告、推送 Telegram |
| `histock_history.py` | 歷史回測：下載歷史資料，計算各期間存活率統計 |
| `survival_ta.py` | 技術分析：布林通道、RSI、訊號組合判斷 |
| `config_example.json` | 設定檔範本：所有參數集中管理 |
| `Main.bat` | Windows 排程用啟動腳本 |

## 安裝

```bash
pip install requests pandas yfinance matplotlib numpy
```

## 設定

1. 複製設定檔範本：
```bash
cp config_example.json config.json
```

2. 編輯 `config.json`，填入：
   - Telegram Bot Token 與 Chat ID
   - 各項策略參數（標示 `HIDDEN` 的欄位需自行設定）

## 使用

```bash
python Main.py
```

執行後系統會：
1. 抓取當日千金股清單與價格資料
2. 計算各均線位置與存活率
3. 產出燈號判斷（紅／黃／綠）
4. 透過 Telegram Bot 推送報告與圖表

也可透過 Windows 工作排程器搭配 `Main.bat` 自動執行。

## 技術棧

- Python 3
- pandas / numpy — 資料處理
- yfinance — 歷史股價下載
- matplotlib — 圖表繪製
- requests — API 呼叫
- Telegram Bot API — 訊號推送

## 參數說明

所有策略參數集中於 `config.json` 管理，範本中標示 `HIDDEN` 的欄位為策略核心參數，需根據個人回測結果自行設定：

- `thresholds` — 高價股篩選條件
- `ma_periods` — 均線週期
- `signal_levels` — 燈號切換閾值
- `backtest` — 回測參數

## 注意事項

- `config.json` 包含敏感參數，已加入 `.gitignore`，不會上傳
- 執行時產生的 `.csv`、`.png` 等資料檔同樣不會上傳
- 本系統為個人研究用途，策略參數需自行調整

## License

MIT
