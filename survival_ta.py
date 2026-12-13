"""
============================================================
千金股存活率技術分析 v1.0
============================================================
步驟一：用回測CSV的每日存活率Close
       套用均線、布林通道、RSI，交叉大盤後續走勢

用法：
  把 highstock_backtest.csv 放在同目錄
  python survival_ta.py
============================================================
"""

import os
import pandas as pd
import numpy as np
import warnings
warnings.filterwarnings("ignore")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(SCRIPT_DIR, "highstock_backtest.csv")


# ============================================================
# 技術指標計算
# ============================================================
def calc_bollinger(series, period=20, std_mult=2):
    ma = series.rolling(period).mean()
    std = series.rolling(period).std()
    upper = ma + std_mult * std
    lower = ma - std_mult * std
    return ma, upper, lower


def calc_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi


# ============================================================
# 主程式
# ============================================================
def main():
    print("=" * 80)
    print("千金股存活率技術分析")
    print("=" * 80)

    if not os.path.exists(CSV_PATH):
        print(f"❌ 找不到 {CSV_PATH}")
        return

    df = pd.read_csv(CSV_PATH, encoding="utf-8-sig", index_col=0, parse_dates=True)
    print(f"資料範圍：{df.index[0].date()} ~ {df.index[-1].date()}")
    print(f"交易日數：{len(df)}")

    s60 = df["survival_60ma"]
    s240 = df["survival_240ma"]
    idx = df["idx_close"] if "idx_close" in df.columns else None

    # 後續報酬
    if idx is not None:
        for d in [10, 20, 60]:
            col = f"fwd_{d}d"
            if col not in df.columns:
                df[col] = (idx.shift(-d) / idx - 1) * 100

    # ── 季線存活率的技術指標 ──
    s60_ma5 = s60.rolling(5).mean()
    s60_ma20 = s60.rolling(20).mean()
    s60_ma60 = s60.rolling(60).mean()
    bb_ma, bb_upper, bb_lower = calc_bollinger(s60, 20, 2)
    s60_rsi = calc_rsi(s60, 14)

    # 訊號定義
    df["s60_cross_up_20ma"] = (s60 > s60_ma20) & (s60.shift(1) <= s60_ma20.shift(1))
    df["s60_cross_dn_20ma"] = (s60 < s60_ma20) & (s60.shift(1) >= s60_ma20.shift(1))
    df["s60_cross_up_60ma"] = (s60 > s60_ma60) & (s60.shift(1) <= s60_ma60.shift(1))
    df["s60_touch_bb_lower"] = s60 <= bb_lower
    df["s60_touch_bb_upper"] = s60 >= bb_upper
    df["s60_rsi_oversold"] = s60_rsi < 30
    df["s60_rsi_overbought"] = s60_rsi > 70
    df["s60_rsi"] = s60_rsi
    df["s60_bb_lower"] = bb_lower
    df["s60_bb_upper"] = bb_upper

    # 組合訊號
    df["s60_bb_lower_bounce"] = df["s60_touch_bb_lower"] & (s60 > s60.shift(1))
    df["s60_rsi_bounce"] = (s60_rsi > 30) & (s60_rsi.shift(1) <= 30)
    df["s60_golden_cross"] = (s60_ma5 > s60_ma20) & (s60_ma5.shift(1) <= s60_ma20.shift(1))

    # ============================================================
    # 統計分析
    # ============================================================
    line = "=" * 80

    signals = [
        ("存活率突破20MA", "s60_cross_up_20ma"),
        ("存活率跌破20MA", "s60_cross_dn_20ma"),
        ("存活率突破60MA", "s60_cross_up_60ma"),
        ("碰布林下軌", "s60_touch_bb_lower"),
        ("碰布林下軌且反彈", "s60_bb_lower_bounce"),
        ("碰布林上軌", "s60_touch_bb_upper"),
        ("RSI跌破30（超賣）", "s60_rsi_oversold"),
        ("RSI從30以下回升", "s60_rsi_bounce"),
        ("RSI超過70（過熱）", "s60_rsi_overbought"),
        ("5MA上穿20MA（黃金交叉）", "s60_golden_cross"),
    ]

    print(f"\n{line}")
    print("【存活率技術訊號 → 大盤後續走勢】")
    print(line)

    for label, col in signals:
        mask = df[col].fillna(False)
        n = mask.sum()
        if n < 5:
            continue

        print(f"\n--- {label}（{n}次）---")
        print(f"  {'後續':>8}{'平均':>9}{'中位':>9}{'勝率':>8}{'最佳':>9}{'最差':>9}")

        for d in [10, 20, 60]:
            fwd_col = f"fwd_{d}d"
            if fwd_col not in df.columns:
                continue
            s = df.loc[mask, fwd_col].dropna()
            if len(s) < 3:
                continue
            win = (s > 0).mean() * 100
            print(f"  +{d}天{s.mean():>+9.2f}%{s.median():>+9.2f}%{win:>7.0f}%{s.max():>+9.1f}%{s.min():>+9.1f}%")

    # ── 訊號排行 ──
    print(f"\n\n{line}")
    print("【最有用的訊號排行（按+20天勝率排序）】")
    print(line)

    ranking = []
    for label, col in signals:
        mask = df[col].fillna(False)
        s = df.loc[mask, "fwd_20d"].dropna()
        if len(s) < 5:
            continue
        win = (s > 0).mean() * 100
        ranking.append({
            "訊號": label,
            "次數": len(s),
            "平均": round(s.mean(), 2),
            "勝率": round(win, 0),
        })

    ranking.sort(key=lambda x: -x["勝率"])
    print(f"\n  {'訊號':<24}{'次數':>6}{'平均':>9}{'勝率':>8}")
    for r in ranking:
        icon = "🟢" if r["勝率"] >= 65 else "🔴" if r["勝率"] <= 45 else "⚪"
        print(f"  {icon} {r['訊號']:<22}{r['次數']:>6}{r['平均']:>+8.02f}%{r['勝率']:>7.0f}%")

    # ── 組合訊號 ──
    print(f"\n\n{line}")
    print("【組合訊號（多條件同時成立）】")
    print(line)

    combos = [
        ("碰布林下軌 + RSI<30", df["s60_touch_bb_lower"] & df["s60_rsi_oversold"]),
        ("碰布林下軌 + 年線>80%", df["s60_touch_bb_lower"] & (s240 > 80)),
        ("碰布林下軌 + 年線<60%", df["s60_touch_bb_lower"] & (s240 < 60)),
        ("突破20MA + RSI從30回升", df["s60_cross_up_20ma"] & df["s60_rsi_bounce"]),
        ("黃金交叉 + 年線>80%", df["s60_golden_cross"] & (s240 > 80)),
        ("黃金交叉 + 年線<60%", df["s60_golden_cross"] & (s240 < 60)),
        ("RSI>70 + 碰布林上軌", df["s60_rsi_overbought"] & df["s60_touch_bb_upper"]),
    ]

    print(f"\n  {'組合訊號':<30}{'次數':>6}{'平均+20天':>10}{'勝率':>8}")
    for label, mask in combos:
        mask = mask.fillna(False)
        s = df.loc[mask, "fwd_20d"].dropna()
        if len(s) < 3:
            continue
        win = (s > 0).mean() * 100
        icon = "🟢" if win >= 65 else "🔴" if win <= 45 else "⚪"
        print(f"  {icon} {label:<28}{len(s):>6}{s.mean():>+9.2f}%{win:>7.0f}%")

    # ── RSI分區統計 ──
    print(f"\n\n{line}")
    print("【存活率RSI分區 → 大盤後續走勢】")
    print(line)

    rsi_bins = [(0, 20), (20, 30), (30, 50), (50, 70), (70, 80), (80, 100)]
    print(f"\n  {'RSI區間':<12}{'天數':>6}{'+10天':>10}{'+20天':>10}{'+60天':>10}{'+20勝率':>8}")
    for lo, hi in rsi_bins:
        mask = (s60_rsi >= lo) & (s60_rsi < hi)
        n = mask.sum()
        if n < 10:
            continue
        row = f"  {lo}~{hi}{'':4s}{n:>6}"
        for d in [10, 20, 60]:
            s = df.loc[mask, f"fwd_{d}d"].dropna()
            row += f"{s.mean():>+9.2f}%"
        s20 = df.loc[mask, "fwd_20d"].dropna()
        win = (s20 > 0).mean() * 100
        row += f"{win:>7.0f}%"
        print(row)

    # ── 布林帶位置統計 ──
    print(f"\n\n{line}")
    print("【存活率在布林帶的位置 → 大盤後續走勢】")
    print(line)

    bb_pct = (s60 - bb_lower) / (bb_upper - bb_lower)
    bb_bins = [(None, 0), (0, 0.2), (0.2, 0.5), (0.5, 0.8), (0.8, 1.0), (1.0, None)]
    bb_labels = ["跌破下軌", "下軌附近", "中間偏低", "中間偏高", "上軌附近", "突破上軌"]

    print(f"\n  {'位置':<12}{'天數':>6}{'+10天':>10}{'+20天':>10}{'+60天':>10}{'+20勝率':>8}")
    for (lo, hi), label in zip(bb_bins, bb_labels):
        if lo is None:
            mask = bb_pct < hi
        elif hi is None:
            mask = bb_pct >= lo
        else:
            mask = (bb_pct >= lo) & (bb_pct < hi)
        n = mask.sum()
        if n < 10:
            continue
        row = f"  {label:<10}{n:>6}"
        for d in [10, 20, 60]:
            s = df.loc[mask, f"fwd_{d}d"].dropna()
            row += f"{s.mean():>+9.2f}%"
        s20 = df.loc[mask, "fwd_20d"].dropna()
        win = (s20 > 0).mean() * 100
        row += f"{win:>7.0f}%"
        print(row)

    print(f"\n{'=' * 80}")
    print("完成！")


if __name__ == "__main__":
    main()
