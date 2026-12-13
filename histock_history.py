"""
============================================================
千金股騰落指標 — 歷史規律回測 v1.0
============================================================
回測多年歷史資料
計算每天的千金股存活率（短期MA + 長期MA）
交叉大盤位置（靠近哪條均線）
分析不同存活率水位下，大盤後續走勢

參數從 config.json 載入

輸出：
  1. 終端機完整統計表
  2. highstock_backtest.csv（每日明細）
  3. highstock_backtest.png（圖表）
============================================================
"""

import os
import json
import warnings
import time
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime

warnings.filterwarnings("ignore")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_config():
    config_path = os.path.join(SCRIPT_DIR, "config.json")
    if not os.path.exists(config_path):
        print(f"❌ 找不到設定檔: {config_path}")
        print("   請複製 config_example.json 為 config.json 並填入參數")
        return None
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


# ============================================================
# 步驟1：取得所有可能的千金股候選清單
# ============================================================
def get_candidates():
    """從證交所API取得目前收盤價 >= 200 的股票作為候選"""
    import requests
    print("⏳ 從證交所取得候選清單...")
    url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    try:
        res = requests.get(url, timeout=15)
        df = pd.DataFrame(res.json())
        df = df[df['ClosingPrice'] != '']
        df['ClosingPrice'] = pd.to_numeric(df['ClosingPrice'], errors='coerce')
        df = df.dropna(subset=['ClosingPrice'])
        candidate_df = df[df['ClosingPrice'] >= 200]
        tickers = [f"{code}.TW" for code in candidate_df['Code']]
        ticker_to_name = dict(zip(
            [f"{c}.TW" for c in candidate_df['Code']],
            candidate_df['Name']
        ))
        print(f"   候選清單：{len(tickers)} 檔（現價 >= 200 元）")
        return tickers, ticker_to_name
    except Exception as e:
        print(f"❌ API 錯誤：{e}")
        return [], {}


# ============================================================
# 步驟2：下載歷史股價
# ============================================================
def download_history(tickers, lookback_years):
    """批量下載歷史股價，回傳收盤價 DataFrame"""
    period = f"{lookback_years + 2}y"
    print(f"\n⏳ 下載 {len(tickers)} 檔歷史股價（{period}），這會花一段時間...")

    batch_size = 50
    all_data = []
    for i in range(0, len(tickers), batch_size):
        batch = tickers[i:i + batch_size]
        print(f"   批次 {i // batch_size + 1}/{(len(tickers) - 1) // batch_size + 1}  "
              f"({len(batch)} 檔)...", end=" ")
        try:
            data = yf.download(batch, period=period, progress=False, auto_adjust=True)
            if data is not None and not data.empty:
                close = data["Close"]
                if isinstance(close, pd.Series):
                    close = close.to_frame()
                all_data.append(close)
                print(f"✓")
            else:
                print("✗ 無資料")
        except Exception as e:
            print(f"✗ {e}")
        time.sleep(1)

    if not all_data:
        return None

    df = pd.concat(all_data, axis=1)
    df = df.ffill().dropna(how='all')
    df = df.loc[:, ~df.columns.duplicated()]
    print(f"   下載完成：{df.shape[1]} 檔 × {df.shape[0]} 天")
    return df


# ============================================================
# 步驟3：下載大盤指數
# ============================================================
def download_index(lookback_years):
    """下載加權指數歷史"""
    print("\n⏳ 下載加權指數...")
    period = f"{lookback_years + 2}y"
    df = yf.download("^TWII", period=period, progress=False, auto_adjust=True)
    if df is not None and not df.empty:
        close = df["Close"]
        if isinstance(close, pd.DataFrame):
            close = close.iloc[:, 0]
        print(f"   {len(close)} 天")
        return close
    print("❌ 無法下載大盤指數")
    return None


# ============================================================
# 步驟4：每天計算千金股存活率
# ============================================================
def calc_daily_survival(prices, config):
    """每天動態篩選千金股，計算短期MA/長期MA存活率"""
    print("\n⏳ 計算每日存活率...")

    thresholds = config.get("thresholds", {})
    highstock_price = thresholds.get("highstock_price", 1000)
    fallback_price = thresholds.get("fallback_price", 500)
    recent_days = thresholds.get("recent_days", 60)

    ma_periods = config.get("ma_periods", {})
    ma_short = ma_periods.get("short", 60)
    ma_long = ma_periods.get("long", 240)

    ma_short_df = prices.rolling(ma_short).mean()
    ma_long_df = prices.rolling(ma_long).mean()
    rolling_max = prices.rolling(recent_days).max()

    records = []
    dates = prices.index[ma_long:]

    for i, date in enumerate(dates):
        if i % 100 == 0:
            print(f"   {date.strftime('%Y-%m-%d')}  ({i}/{len(dates)})")

        rmax = rolling_max.loc[date]
        valid = rmax[rmax >= highstock_price].index.tolist()

        if len(valid) < 10:
            valid = rmax[rmax >= fallback_price].index.tolist()

        if len(valid) == 0:
            continue

        p = prices.loc[date, valid]
        m_short = ma_short_df.loc[date, valid]
        mask_short = m_short.notna()
        above_short = np.nan
        if mask_short.sum() > 0:
            above_short = ((p[mask_short] >= m_short[mask_short]).sum() / mask_short.sum()) * 100

        m_long = ma_long_df.loc[date, valid]
        mask_long = m_long.notna()
        above_long = np.nan
        if mask_long.sum() > 0:
            above_long = ((p[mask_long] >= m_long[mask_long]).sum() / mask_long.sum()) * 100

        records.append({
            "date": date,
            "survival_60ma": above_short,
            "survival_240ma": above_long,
            "n_stocks": len(valid),
        })

    df = pd.DataFrame(records).set_index("date")
    print(f"   完成：{len(df)} 個交易日")
    return df


# ============================================================
# 步驟5：計算大盤均線位置
# ============================================================
def calc_index_position(idx_close):
    """計算大盤相對各均線的乖離率"""
    print("\n⏳ 計算大盤均線位置...")
    idx_ma_periods = [20, 60, 120, 240]
    idx_near_pct = 3
    result = pd.DataFrame(index=idx_close.index)
    result["idx_close"] = idx_close
    for period in idx_ma_periods:
        ma = idx_close.rolling(period).mean()
        bias = (idx_close - ma) / ma * 100
        result[f"ma{period}"] = ma
        result[f"bias_{period}"] = bias
        result[f"near_ma{period}"] = bias.abs() <= idx_near_pct
    return result


# ============================================================
# 步驟6：合併 + 計算後續報酬
# ============================================================
def merge_and_calc_forward(survival_df, index_df, fwd_days):
    """合併存活率與大盤資料，計算後續報酬"""
    print("\n⏳ 合併資料並計算後續報酬...")
    df = survival_df.join(index_df, how="inner")

    for d in fwd_days:
        df[f"fwd_{d}d"] = df["idx_close"].shift(-d) / df["idx_close"] * 100 - 100

    survival_bins = [0, 20, 40, 60, 80, 100.01]
    survival_labels = ["0~20%", "20~40%", "40~60%", "60~80%", "80~100%"]

    df["survival_60_group"] = pd.cut(df["survival_60ma"], bins=survival_bins,
                                     labels=survival_labels, right=True)
    df["survival_240_group"] = pd.cut(df["survival_240ma"], bins=survival_bins,
                                      labels=survival_labels, right=True)

    idx_ma_periods = [20, 60, 120, 240]
    def nearest_ma(row):
        near = []
        for p in idx_ma_periods:
            if row.get(f"near_ma{p}", False):
                near.append(f"MA{p}")
        return "+".join(near) if near else "遠離均線"
    df["near_which"] = df.apply(nearest_ma, axis=1)

    print(f"   完成：{len(df)} 個交易日")
    return df


# ============================================================
# 步驟7：統計分析
# ============================================================
def analyze(df, fwd_days):
    """完整統計分析"""
    line = "=" * 80
    survival_labels = ["0~20%", "20~40%", "40~60%", "60~80%", "80~100%"]

    # 季線存活率 vs 後續走勢
    print(f"\n{line}")
    print("【一、季線存活率 vs 大盤後續走勢】")
    print(line)
    for d in fwd_days:
        col = f"fwd_{d}d"
        print(f"\n--- 大盤後續 +{d} 天 ---")
        print(f"{'存活率區間':<12}{'樣本':>6}{'平均':>9}{'中位':>9}{'勝率':>8}{'最佳':>9}{'最差':>9}")
        for g in survival_labels:
            s = df.loc[df["survival_60_group"] == g, col].dropna()
            if len(s) < 5: continue
            win = (s > 0).mean() * 100
            print(f"{g:<12}{len(s):>6}{s.mean():>+9.2f}{s.median():>+9.2f}"
                  f"{win:>7.0f}%{s.max():>+9.1f}{s.min():>+9.1f}")

    # 年線存活率 vs 後續走勢
    print(f"\n{line}")
    print("【二、年線存活率 vs 大盤後續走勢】")
    print(line)
    for d in fwd_days:
        col = f"fwd_{d}d"
        print(f"\n--- 大盤後續 +{d} 天 ---")
        print(f"{'存活率區間':<12}{'樣本':>6}{'平均':>9}{'中位':>9}{'勝率':>8}{'最佳':>9}{'最差':>9}")
        for g in survival_labels:
            s = df.loc[df["survival_240_group"] == g, col].dropna()
            if len(s) < 5: continue
            win = (s > 0).mean() * 100
            print(f"{g:<12}{len(s):>6}{s.mean():>+9.2f}{s.median():>+9.2f}"
                  f"{win:>7.0f}%{s.max():>+9.1f}{s.min():>+9.1f}")

    # 季線存活率 × 大盤靠近均線 交叉分析
    print(f"\n{line}")
    print("【三、季線存活率 × 大盤靠近均線 → +20天報酬】")
    print(line)
    col = "fwd_20d"
    near_groups = df["near_which"].value_counts().head(8).index.tolist()
    print(f"{'大盤位置':<16}{'存活率':<12}{'樣本':>6}{'平均':>9}{'中位':>9}{'勝率':>8}")
    for ng in near_groups:
        for sg in survival_labels:
            s = df.loc[(df["near_which"] == ng) & (df["survival_60_group"] == sg), col].dropna()
            if len(s) < 5: continue
            win = (s > 0).mean() * 100
            print(f"{ng:<16}{sg:<12}{len(s):>6}{s.mean():>+9.2f}{s.median():>+9.2f}{win:>7.0f}%")

    # 季線×年線 結構判讀
    print(f"\n{line}")
    print("【四、季線×年線 結構判讀 vs 大盤後續走勢】")
    print(line)

    def structure_label(row):
        s60 = row["survival_60ma"]
        s240 = row["survival_240ma"]
        if pd.isna(s60) or pd.isna(s240):
            return "N/A"
        if s60 > 80 and s240 > 80:
            return "雙多"
        elif s60 <= 60 and s240 > 80:
            return "中修長穩"
        elif s60 > 60 and s240 <= 60:
            return "長鬆反彈"
        elif s60 <= 60 and s240 <= 60:
            return "雙破"
        else:
            return "中性"

    df["structure"] = df.apply(structure_label, axis=1)

    for d in fwd_days:
        col = f"fwd_{d}d"
        print(f"\n--- 大盤後續 +{d} 天 ---")
        print(f"{'結構':<12}{'樣本':>6}{'平均':>9}{'中位':>9}{'勝率':>8}")
        for st in ["雙多", "中修長穩", "中性", "長鬆反彈", "雙破"]:
            s = df.loc[df["structure"] == st, col].dropna()
            if len(s) < 5: continue
            win = (s > 0).mean() * 100
            print(f"{st:<12}{len(s):>6}{s.mean():>+9.2f}{s.median():>+9.2f}{win:>7.0f}%")

    # 存活率歷史統計
    print(f"\n{line}")
    print("【五、存活率歷史統計】")
    print(line)
    for col_name, label in [("survival_60ma", "季線存活率"), ("survival_240ma", "年線存活率")]:
        s = df[col_name].dropna()
        print(f"\n{label}：")
        print(f"  平均：{s.mean():.1f}%  中位：{s.median():.1f}%")
        print(f"  最高：{s.max():.1f}%  最低：{s.min():.1f}%")
        print(f"  25分位：{s.quantile(0.25):.1f}%  75分位：{s.quantile(0.75):.1f}%")

    return df


# ============================================================
# 步驟8：圖表
# ============================================================
def draw_chart(df, path):
    try:
        import logging
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
        plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei",
                                           "PingFang TC", "Heiti TC", "sans-serif"]
        plt.rcParams["axes.unicode_minus"] = False

        fig, axes = plt.subplots(3, 1, figsize=(16, 14), dpi=130,
                                 gridspec_kw={"height_ratios": [2, 1, 1]})

        ax = axes[0]
        ax.plot(df.index, df["idx_close"], color="#333", linewidth=1.2, label="加權指數")
        for p, c in [(20, "#999"), (60, "#1D5FCC"), (120, "#D85A30"), (240, "#639922")]:
            if f"ma{p}" in df.columns:
                ax.plot(df.index, df[f"ma{p}"], color=c, linewidth=0.8,
                        alpha=0.7, label=f"MA{p}")
        ax.set_ylabel("加權指數")
        ax.set_title("千金股騰落指標 × 大盤走勢（歷史回測）", fontsize=14)
        ax.legend(fontsize=8, loc="upper left")
        ax.grid(alpha=0.2)

        ax = axes[1]
        ax.fill_between(df.index, df["survival_60ma"], alpha=0.4, color="#1D5FCC")
        ax.plot(df.index, df["survival_60ma"], color="#1D5FCC", linewidth=1, label="季線存活率")
        for lv, c in [(80, "#2a9d2a"), (60, "#d4a017"), (40, "#cc3333")]:
            ax.axhline(lv, color=c, linewidth=0.8, linestyle="--", alpha=0.5)
        ax.set_ylim(0, 100)
        ax.set_ylabel("存活率 (%)")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.2)

        ax = axes[2]
        ax.fill_between(df.index, df["survival_240ma"], alpha=0.4, color="#D85A30")
        ax.plot(df.index, df["survival_240ma"], color="#D85A30", linewidth=1, label="年線存活率")
        for lv, c in [(80, "#2a9d2a"), (60, "#d4a017"), (40, "#cc3333")]:
            ax.axhline(lv, color=c, linewidth=0.8, linestyle="--", alpha=0.5)
        ax.set_ylim(0, 100)
        ax.set_ylabel("存活率 (%)")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.2)

        fig.autofmt_xdate()
        fig.tight_layout()
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)
        print(f"\n📊 圖表已存：{path}")
    except ImportError:
        print("\n⚠️ 未安裝 matplotlib，略過圖表")
    except Exception as e:
        print(f"\n⚠️ 圖表繪製失敗：{e}")


# ============================================================
# 主程式
# ============================================================
def main():
    config = load_config()
    if config is None:
        return

    backtest = config.get("backtest", {})
    lookback_years = backtest.get("lookback_years", 7)
    fwd_days = backtest.get("forward_days", [10, 20, 60, 120])

    thresholds = config.get("thresholds", {})
    highstock_price = thresholds.get("highstock_price", 1000)
    fallback_price = thresholds.get("fallback_price", 500)

    ma_periods = config.get("ma_periods", {})
    ma_short = ma_periods.get("short", 60)
    ma_long = ma_periods.get("long", 240)

    print("=" * 80)
    print("千金股騰落指標 — 歷史規律回測")
    print(f"回測範圍：近 {lookback_years} 年")
    print(f"千金股門檻：{highstock_price} 元（不足10檔降級 {fallback_price}）")
    print(f"存活率：MA{ma_short} + MA{ma_long}")
    print(f"後續追蹤：{fwd_days} 天")
    print("=" * 80)

    tickers, ticker_to_name = get_candidates()
    if not tickers:
        return

    prices = download_history(tickers, lookback_years)
    if prices is None:
        return

    idx_close = download_index(lookback_years)
    if idx_close is None:
        return

    survival = calc_daily_survival(prices, config)
    index_pos = calc_index_position(idx_close)
    df = merge_and_calc_forward(survival, index_pos, fwd_days)
    df = analyze(df, fwd_days)

    csv_path = os.path.join(SCRIPT_DIR, "highstock_backtest.csv")
    df.to_csv(csv_path, encoding="utf-8-sig")
    print(f"\n💾 明細已存：{csv_path}")

    chart_path = os.path.join(SCRIPT_DIR, "highstock_backtest.png")
    draw_chart(df, chart_path)

    print(f"\n{'=' * 80}")
    print("完成！")


if __name__ == "__main__":
    main()
