import requests
import pandas as pd
import yfinance as yf
import warnings
import json
import os

warnings.filterwarnings("ignore")

# ==========================================
# 載入設定檔
# ==========================================
def load_config():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(script_dir, "config.json")
    if not os.path.exists(config_path):
        print(f"\n❌ 找不到設定檔: {config_path}")
        print("   請複製 config_example.json 為 config.json 並填入參數")
        return None
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


# ==========================================
# 全域開關
# ==========================================
SEND_CHART = True
CHART_DAYS = 252


# ==========================================
# 模組 1: TG
# ==========================================
def load_tg_config():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(script_dir, "config.json")
    if not os.path.exists(config_path):
        print(f"\n❌ 找不到設定檔: {config_path}")
        return None, None
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except json.JSONDecodeError as e:
        print(f"\n❌ config.json 格式錯誤: {e}")
        return None, None
    tg = config.get("telegram", {})
    token = tg.get("bot_token")
    chat_id = tg.get("chat_id")
    if not token:
        print(f"\n❌ 找不到 'telegram.bot_token'")
    if not chat_id:
        print(f"\n❌ 找不到 'telegram.chat_id'")
    return token, chat_id


def send_to_telegram(token, chat_id, text):
    if not token or not chat_id or token == "YOUR_BOT_TOKEN_HERE":
        print("\n⚠️ TG Token 未設定，略過發送。")
        return
    chat_id = str(chat_id).strip()
    token = str(token).strip()
    if len(text) > 4000:
        text = text[:4000] + "\n...(訊息過長已截斷)"
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}
    try:
        r = requests.post(url, json=payload, timeout=10)
        result = r.json()
        if result.get("ok"):
            print("✅ 成功發送戰情推播至 Telegram!")
            return
        desc = result.get("description", "未知錯誤")
        print(f"❌ Telegram 拒收: {desc}")
    except Exception as e:
        print(f"❌ TG 發送錯誤: {e}")


def send_photo_to_telegram(token, chat_id, photo_path, caption=""):
    if not token or not chat_id or token == "YOUR_BOT_TOKEN_HERE":
        return
    if not os.path.exists(photo_path):
        return
    url = f"https://api.telegram.org/bot{str(token).strip()}/sendPhoto"
    try:
        with open(photo_path, "rb") as f:
            r = requests.post(url, files={"photo": f},
                              data={"chat_id": str(chat_id).strip(), "caption": caption[:1000]},
                              timeout=30)
        if r.json().get("ok"):
            print("✅ 走勢圖已發送至 Telegram!")
        else:
            print(f"❌ 圖表發送失敗: {r.json().get('description')}")
    except Exception as e:
        print(f"❌ 圖表發送錯誤: {e}")


# ==========================================
# 模組 2: 圖表
# ==========================================
def draw_chart(s60, s240, save_path, days=252, idx_series=None):
    try:
        import logging
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
        plt.rcParams["font.sans-serif"] = [
            "Microsoft JhengHei", "Microsoft YaHei",
            "PingFang TC", "Heiti TC", "Noto Sans CJK TC", "sans-serif",
        ]
        plt.rcParams["axes.unicode_minus"] = False
        a = s60.tail(days).dropna()
        b = s240.tail(days).dropna()
        fig, ax = plt.subplots(figsize=(12, 6), dpi=130)

        # 背景色帶（閾值已抽出至 config）
        config = load_config() or {}
        levels = config.get("signal_levels", {})
        green = levels.get("green_above", 80)
        yellow = levels.get("yellow_above", 60)

        ax.axhspan(green, 100, color="#EAF3DE", alpha=0.6, zorder=0)
        ax.axhspan(yellow, green, color="#FDF3DE", alpha=0.6, zorder=0)
        ax.axhspan(0, yellow, color="#FCEBEB", alpha=0.6, zorder=0)

        ax.plot(a.index, a.values, color="#1D5FCC", linewidth=2, label="季線存活率")
        ax.plot(b.index, b.values, color="#D85A30", linewidth=2, linestyle="--", label="年線存活率")

        if len(a) > 0:
            ax.scatter([a.index[-1]], [a.values[-1]], color="#1D5FCC", s=45, zorder=5)
            ax.annotate(f"{a.values[-1]:.1f}%", (a.index[-1], a.values[-1]),
                        textcoords="offset points", xytext=(8, 6),
                        color="#1D5FCC", fontsize=10, fontweight="bold")
        if len(b) > 0:
            ax.scatter([b.index[-1]], [b.values[-1]], color="#D85A30", s=45, zorder=5)
            ax.annotate(f"{b.values[-1]:.1f}%", (b.index[-1], b.values[-1]),
                        textcoords="offset points", xytext=(8, -14),
                        color="#D85A30", fontsize=10, fontweight="bold")

        ax.set_ylim(0, 100)
        ax.set_ylabel("存活率 (%)")

        if idx_series is not None:
            idx_plot = idx_series.tail(days).dropna()
            if len(idx_plot) > 0:
                ax2 = ax.twinx()
                ax2.plot(idx_plot.index, idx_plot.values, color="#333333",
                         linewidth=1.2, alpha=0.7, label="加權指數 (右軸)")
                ax2.set_ylabel("大盤點位")
                ax2.legend(loc="upper left", fontsize=8, framealpha=0.7)

        ax.set_title(f"高價股存活率走勢（近 {days} 個交易日）", fontsize=13, pad=12)
        ax.legend(loc="lower left", fontsize=9, framealpha=0.9)
        ax.grid(alpha=0.25, linestyle=":")
        fig.autofmt_xdate()
        fig.tight_layout()
        fig.savefig(save_path)
        plt.close(fig)
        return True
    except ImportError:
        print("⚠️ 未安裝 matplotlib，略過圖表")
        return False
    except Exception as e:
        print(f"⚠️ 圖表繪製失敗: {e}")
        return False


# ==========================================
# 模組 3: 均線分析
# ==========================================
def analyze_ma(valid_data, ma_df, ticker_to_name):
    mask = ma_df.notna()
    is_up = (valid_data >= ma_df) & mask
    is_down = (valid_data < ma_df) & mask
    n_valid = mask.sum(axis=1)
    survival = (is_up.sum(axis=1) / n_valid.replace(0, pd.NA)) * 100
    bias_df = (valid_data - ma_df) / ma_df * 100
    broken_2days = is_down & is_down.shift(1).fillna(False)
    bias_expanding = bias_df < bias_df.shift(1)
    is_real_broken = broken_2days & bias_expanding
    is_confirmed_up = is_up & is_up.shift(1).fillna(False)
    new_breakdown = is_real_broken & (~is_real_broken.shift(1).fillna(False))
    new_breakout = is_confirmed_up & (~is_confirmed_up.shift(1).fillna(False))
    bd_list = new_breakdown.iloc[-1][new_breakdown.iloc[-1]].index.tolist()
    bo_list = new_breakout.iloc[-1][new_breakout.iloc[-1]].index.tolist()
    today = survival.iloc[-1]
    t3 = survival.iloc[-4] if len(survival) >= 4 else today
    t5 = survival.iloc[-6] if len(survival) >= 6 else today
    t20 = survival.iloc[-21] if len(survival) >= 21 else today
    t5_val = survival.iloc[-6] if len(survival) >= 6 else today
    return {
        "survival": survival, "today": today, "t3": t3, "t5": t5_val,
        "slope_5d": today - t5, "slope_20d": today - t20,
        "up_count": int(is_up.iloc[-1].sum()),
        "down_count": int(is_down.iloc[-1].sum()),
        "n_valid": int(n_valid.iloc[-1]),
        "breakdown": bd_list, "breakout": bo_list, "ma_df": ma_df,
    }


# ==========================================
# 模組 4: 大盤均線位階
# ==========================================
def calc_index_position(idx_series):
    """用已下載的大盤序列計算均線位階"""
    if idx_series is None or len(idx_series) < 240:
        return None
    result = {"close": float(idx_series.iloc[-1])}
    for period in [20, 60, 120, 240]:
        ma = idx_series.rolling(period).mean()
        if len(ma.dropna()) == 0:
            continue
        ma_val = float(ma.iloc[-1])
        bias = (float(idx_series.iloc[-1]) - ma_val) / ma_val * 100
        result[f"ma{period}"] = round(ma_val, 0)
        result[f"bias_{period}"] = round(bias, 2)
        result[f"near_{period}"] = abs(bias) <= 3
    return result


def build_index_report(idx_pos, q_today):
    """大盤位階判讀（精簡）— 歷史規律參數已隱藏"""
    if idx_pos is None:
        return []
    lines = []
    parts = []
    for period in [240, 120, 60, 20]:
        if not idx_pos.get(f"near_{period}", False):
            continue
        ma_names = {20: "月線", 60: "季線", 120: "半年線", 240: "年線"}
        ma_name = ma_names.get(period, f"MA{period}")
        bias = idx_pos[f"bias_{period}"]
        parts.append(f"靠近{ma_name}({bias:+.1f}%)")
    if parts:
        lines.append("📐" + "｜".join(parts))
    return lines


# ==========================================
# 模組 5: 動能區間
# ==========================================
def momentum_zone(q_today, q_slope_5d, y_today):
    """動能區間判讀 — 閾值從 config.json 載入"""
    config = load_config() or {}
    levels = config.get("signal_levels", {})
    green = levels.get("green_above", 80)
    yellow = levels.get("yellow_above", 60)
    red = levels.get("red_below", 40)

    slope_rising = q_slope_5d > 0
    if q_today > green and q_slope_5d < 0 and q_slope_5d >= -5:
        return "🔵回檔加碼區"
    if q_today > green:
        return "🟢動能全開區"
    if q_today > yellow and slope_rising:
        return "🟢動能啟動區"
    if q_today > yellow and not slope_rising:
        return "🟡動能收斂中"
    if q_today > red and slope_rising:
        return "⚪觀察試水區"
    if q_today > red:
        return "⚪觀望區"
    if q_today <= red:
        return "🔴動能禁區"
    return "⚪中性"


# ==========================================
# 模組 6: 結構判讀
# ==========================================
def structure_judge(s60, s240, s60_rising):
    """季線×年線結構判讀 — 閾值從 config.json 載入"""
    config = load_config() or {}
    levels = config.get("signal_levels", {})
    green = levels.get("green_above", 80)
    yellow = levels.get("yellow_above", 60)
    red = levels.get("red_below", 40)

    if s60 > green and s240 > green:
        return "🟢雙強｜派對正熱"
    elif (s60 > yellow and s60 <= green and s240 > yellow and s240 <= green) or \
         (s60 > green and s240 > yellow and s240 <= green):
        return "🔵強底｜修正後黃金位置"
    elif s60 > yellow and s60 <= green and s240 > green:
        return "⬜上攻｜長線穩固爬升中"
    elif s60 > red and s60 <= yellow and s240 > green:
        if s60_rising:
            return "🟡中修回升｜長線穩季線爬回來"
        else:
            return "🟡中修下探｜長線穩但季線還在找底"
    elif s60 <= red and s240 > green:
        if s60_rising:
            return "🟡急修回升｜季線崩後反彈"
        else:
            return "⚠️急修中｜季線崩壞，年線仍強"
    elif s60 <= red and s240 > yellow and s240 <= green:
        if s60_rising:
            return "🟠急修回升｜季線崩＋年線鬆動"
        else:
            return "⚠️急修中｜季線崩壞＋年線鬆動"
    elif s60 > red and s60 <= yellow and s240 > yellow and s240 <= green:
        if s60_rising:
            return "🟡中修回升｜雙線偏弱但回升中"
        else:
            return "🟡中修下探｜雙線偏弱持續探底"
    elif s60 > yellow and s240 <= yellow:
        return "🟠鬆動｜年線已破，反彈要小心"
    elif s60 <= red and s240 <= red:
        return "🔴雙破｜結構性空頭"
    elif s60 <= yellow and s240 <= yellow:
        return "🟤弱勢｜雙線低位"
    else:
        return "⚪過渡期"


# ==========================================
# 核心引擎
# ==========================================
def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))

    # 載入設定
    config = load_config()
    if config is None:
        return

    thresholds = config.get("thresholds", {})
    highstock_price = thresholds.get("highstock_price", 1000)
    fallback_price = thresholds.get("fallback_price", 500)

    # === [1/4] 獲取上市+上櫃候選股 ===
    print("⏳ [1/4] 獲取上市+上櫃資料...")
    tickers = []
    ticker_to_name = {}
    twse_count = 0
    tpex_count = 0

    # 上市
    try:
        res = requests.get("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL", timeout=10)
        df = pd.DataFrame(res.json())
        df = df[df['ClosingPrice'] != '']
        df['ClosingPrice'] = pd.to_numeric(df['ClosingPrice'], errors='coerce')
        df = df.dropna(subset=['ClosingPrice'])
        candidate = df[df['ClosingPrice'] >= fallback_price]
        for _, row in candidate.iterrows():
            t = f"{row['Code']}.TW"
            tickers.append(t)
            ticker_to_name[row['Code']] = row['Name']
        twse_count = len(candidate)
        print(f"  上市候選: {twse_count} 檔")
    except Exception as e:
        print(f"  ⚠️ 上市API錯誤: {e}")

    # 上櫃
    try:
        res2 = requests.get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes", timeout=10)
        df2 = pd.DataFrame(res2.json())
        price_col = None
        for col in ['Close', 'ClosingPrice', 'close', 'TradePrice', '收盤價', '成交價']:
            if col in df2.columns:
                price_col = col
                break
        name_col = None
        for col in ['Name', 'CompanyName', 'name', '公司簡稱', '名稱']:
            if col in df2.columns:
                name_col = col
                break
        code_col = None
        for col in ['SecuritiesCompanyCode', 'Code', 'code', '股票代號', '代號']:
            if col in df2.columns:
                code_col = col
                break
        if price_col and code_col:
            df2[price_col] = df2[price_col].astype(str).str.replace(',', '')
            df2[price_col] = pd.to_numeric(df2[price_col], errors='coerce')
            df2 = df2.dropna(subset=[price_col])
            candidate2 = df2[df2[price_col] >= fallback_price]
            for _, row in candidate2.iterrows():
                code = str(row[code_col]).strip()
                t = f"{code}.TWO"
                tickers.append(t)
                name = row[name_col] if name_col and pd.notna(row.get(name_col)) else code
                ticker_to_name[code] = name
            tpex_count = len(candidate2)
            print(f"  上櫃候選: {tpex_count} 檔")
        else:
            print(f"  ⚠️ 上櫃API欄位無法辨識: {list(df2.columns[:10])}")
    except Exception as e:
        print(f"  ⚠️ 上櫃API錯誤: {e}")

    if not tickers:
        print("❌ 無候選股票")
        return

    # === [2/4] 下載K線（含大盤）===
    print("⏳ [2/4] 下載歷史K線 (3年)...")
    all_tickers = tickers + ["^TWII"]
    all_data = yf.download(all_tickers, period="3y", progress=False, auto_adjust=True)['Close']
    all_data = all_data.ffill().dropna(how='all')

    idx_series = None
    if "^TWII" in all_data.columns:
        idx_series = all_data["^TWII"].dropna()
        data = all_data.drop(columns=["^TWII"])
    else:
        data = all_data

    # === [3/4] 運算 ===
    ma_periods = config.get("ma_periods", {})
    ma_short = ma_periods.get("short", 60)
    ma_long = ma_periods.get("long", 240)

    print(f"⏳ [3/4] 運算 MA{ma_short} 與 MA{ma_long}...")
    ma_short_df = data.rolling(window=ma_short).mean()
    ma_long_df = data.rolling(window=ma_long).mean()
    recent_max = data.tail(60).max()

    observe_price = highstock_price
    valid_tickers = recent_max[recent_max >= observe_price].index.tolist()
    if len(valid_tickers) < 10:
        observe_price = fallback_price
        valid_tickers = recent_max[recent_max >= observe_price].index.tolist()
        level_name = f"中高價股({fallback_price}元)"
    else:
        level_name = f"千金股({highstock_price}元)"

    twse_valid = [t for t in valid_tickers if t.endswith('.TW')]
    tpex_valid = [t for t in valid_tickers if t.endswith('.TWO')]

    valid_data = data[valid_tickers]
    total_valid = len(valid_tickers)

    q = analyze_ma(valid_data, ma_short_df[valid_tickers], ticker_to_name)
    y = analyze_ma(valid_data, ma_long_df[valid_tickers], ticker_to_name)

    # === [4/4] 大盤分析 + 組裝訊息 ===
    print("⏳ [4/4] 大盤分析 + 產生訊息...")
    idx_pos = calc_index_position(idx_series)

    def trend_icon(d):
        if d["today"] < d["t3"]: return "⚠️惡化"
        elif d["today"] > d["t3"]: return "✅好轉"
        return "➡️持平"

    def format_tickers(ticker_list, ma_df, max_show=5):
        if not ticker_list:
            return ""
        result_list = []
        for t in ticker_list:
            code = t.replace('.TW', '').replace('.TWO', '')
            name = ticker_to_name.get(code, code)
            current_price = valid_data[t].iloc[-1]
            current_ma = ma_df[t].iloc[-1]
            if pd.isna(current_ma) or current_ma == 0:
                continue
            bias_percent = ((current_price - current_ma) / current_ma) * 100
            result_list.append(f"{name}({bias_percent:+.1f}%)")
        if not result_list:
            return ""
        if len(result_list) > max_show:
            shown = "、".join(result_list[:max_show])
            return f"{shown}...等{len(result_list)}檔"
        return "、".join(result_list)

    structure = structure_judge(q["today"], y["today"], q["slope_5d"] > 0)
    zone_label = momentum_zone(q["today"], q["slope_5d"], y["today"])
    y_dir = "↓" if y["today"] < y["t5"] else ("↑" if y["today"] > y["t5"] else "→")

    # === 組裝 ===
    pool_desc = f"上市{len(twse_valid)}+上櫃{len(tpex_valid)}" if tpex_valid else f"上市{len(twse_valid)}"
    msg_lines = [
        "📊 千金股戰情室",
        f"追蹤:{total_valid}檔（{pool_desc}）{level_name}",
        f"季 {q['today']:.1f}%{trend_icon(q)} {q['up_count']}站/{q['down_count']}破 5D{q['slope_5d']:+.1f}/20D{q['slope_20d']:+.1f}",
        f"年 {y['today']:.1f}%{trend_icon(y)} {y['up_count']}站/{y['down_count']}破 5D{y['slope_5d']:+.1f}/20D{y['slope_20d']:+.1f}{y_dir}",
    ]

    bd_q = format_tickers(q['breakdown'], q['ma_df'])
    bo_q = format_tickers(q['breakout'], q['ma_df'])
    bd_y = format_tickers(y['breakdown'], y['ma_df'])
    bo_y = format_tickers(y['breakout'], y['ma_df'])

    if bd_q: msg_lines.append(f"💔季破：{bd_q}")
    if bo_q: msg_lines.append(f"🔥季站：{bo_q}")
    if bd_y: msg_lines.append(f"💔年破：{bd_y}")
    if bo_y: msg_lines.append(f"🔥年站：{bo_y}")

    idx_lines = build_index_report(idx_pos, q["today"])
    if idx_lines:
        msg_lines.extend(idx_lines)

    msg_lines.append(f"🏛️{structure}")
    msg_lines.append(f"⚡{zone_label}")

    final_message = "\n".join(msg_lines)
    print(final_message)

    # === 發送 ===
    token, chat_id = load_tg_config()
    send_to_telegram(token, chat_id, final_message)

    if SEND_CHART:
        chart_path = os.path.join(script_dir, "survival_chart.png")
        if draw_chart(q["survival"], y["survival"], chart_path, CHART_DAYS, idx_series):
            send_photo_to_telegram(
                token, chat_id, chart_path,
                caption=f"高價股存活率走勢｜季線 {q['today']:.1f}% ／ 年線 {y['today']:.1f}%"
            )


if __name__ == "__main__":
    main()
