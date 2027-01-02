#!/usr/bin/env python3
"""熱門股票、ETF 個股頁：股價線圖＋成交量、三大法人、融資融券、配息紀錄。

用法：python3 tools/build_stocks.py [--offline]
產生：stocks/index.html（一覽）、stocks/<代號>/index.html、stocks/data/<代號>.json
只用收盤後資料。抓不到就用上次存的，不放錯的數字。
資料來源：臺灣證券交易所（政府資料開放授權條款第 1 版）。
"""
import datetime as dt
import json
import pathlib
import re
import sys
import time
import email.utils
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_exdiv import TZ, WEEK, esc, get, log, roc_date  # noqa: E402
from build_news import CSS, DL, NAV_CSS, PZ_ICON, PZ_IOS, PZ_PLAY, PZ_SITE, SITE, nav_html, site_header  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "stocks"
DATA = OUT / "data"
URL = SITE + "stocks/"
TW = "https://www.twse.com.tw/rwd/zh"
PAUSE = 3.5  # 證交所有流量限制，每次之間停一下

# 代號, 名稱, 類型, 一句話介紹（自己寫的，不放投資建議）
STOCKS = [
    ("2330", "台積電", "股票", "全球最大的晶圓代工廠，台股市值第一，也是台灣50 裡比重最高的成分股。"),
    ("2317", "鴻海", "股票", "全球最大的電子代工廠，長期幫蘋果組裝 iPhone，近年也做 AI 伺服器和電動車。"),
    ("2454", "聯發科", "股票", "台灣最大的 IC 設計公司，手機晶片出貨量全球名列前茅。"),
    ("2303", "聯電", "股票", "台灣第二大的晶圓代工廠，主要做成熟製程。"),
    ("2308", "台達電", "股票", "電源供應器大廠，也做散熱、工業自動化和電動車零組件。"),
    ("3481", "群創", "股票", "面板大廠，生產液晶面板，近年也跨足半導體封裝。"),
    ("2409", "友達", "股票", "面板大廠，生產各種尺寸的顯示器面板。"),
    ("2327", "國巨", "股票", "全球主要的被動元件廠，做電阻、電容等電子零件。"),
    ("6770", "力積電", "股票", "力晶集團旗下的記憶體和晶圓代工廠。"),
    ("2344", "華邦電", "股票", "記憶體廠，生產 DRAM 和快閃記憶體。"),
    ("2408", "南亞科", "股票", "台塑集團旗下的 DRAM 記憶體廠。"),
    ("1303", "南亞", "股票", "台塑集團旗下的公司，做塑膠加工和電子材料。"),
    ("2603", "長榮", "股票", "台灣最大的貨櫃航運公司。"),
    ("2881", "富邦金", "股票", "大型金控，旗下有富邦人壽、台北富邦銀行等公司。"),
    ("2891", "中信金", "股票", "大型金控，旗下有中國信託銀行、台灣人壽等公司。"),
    ("0050", "元大台灣50", "ETF", "追蹤台灣市值前 50 大公司的 ETF，買一張等於一次買進台股的大公司。"),
    ("0056", "元大高股息", "ETF", "挑選預測殖利率較高的股票組成的 ETF，每季配息，是存股族常見的選擇之一。"),
    ("00878", "國泰永續高股息", "ETF", "挑選 ESG 評分較好、殖利率較高的股票組成的 ETF，每季配息，受益人數很多。"),
    ("00919", "群益台灣精選高息", "ETF", "挑選殖利率較高的股票組成的 ETF，每季配息。"),
    ("00929", "復華台灣科技優息", "ETF", "從科技股裡挑殖利率較高的公司組成的 ETF，每月配息。"),
    ("00406A", "主動中信台灣收益", "ETF", "主動式 ETF，由基金經理人挑選台股，目標是穩定配息。"),
]

GROUP = {"2330": "半導體", "2454": "半導體", "2303": "半導體", "6770": "記憶體", "2344": "記憶體", "2408": "記憶體",
         "3481": "面板", "2409": "面板", "2317": "電子", "2308": "電子", "2327": "電子",
         "2881": "金融", "2891": "金融", "1303": "傳產", "2603": "傳產"}
FILTERS = ["全部", "ETF", "半導體", "記憶體", "面板", "電子", "金融", "傳產"]


def spark(closes):
    closes = closes[-20:]
    lo, hi = min(closes), max(closes)
    rng = (hi - lo) or 1
    pts = " ".join(f"{i * 64 / (len(closes) - 1):.1f},{22 - (v - lo) / rng * 20:.1f}" for i, v in enumerate(closes))
    col = RED if closes[-1] >= closes[0] else DOWN
    return f'<svg viewBox="0 0 64 24" class="sp" aria-hidden="true"><polyline points="{pts}" fill="none" stroke="{col}" stroke-width="1.8"/></svg>'


def num(s):
    s = re.sub(r"<[^>]+>", "", str(s or "")).replace(",", "").replace("+", "").strip()
    if s in ("", "--", "---", "X"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def load(code):
    p = DATA / f"{code}.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"daily": {}, "inst": {}, "margin": {}, "divs": {}, "upcoming": None, "ratio": None}


def save(code, d):
    DATA.mkdir(parents=True, exist_ok=True)
    for k in ("daily", "inst", "margin", "divs"):
        d[k] = dict(sorted(d[k].items()))
    (DATA / f"{code}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def tget(url):
    time.sleep(PAUSE)
    js = get(url)
    if isinstance(js, dict) and js.get("stat") not in (None, "OK"):
        raise RuntimeError(js.get("stat"))
    return js


# ---------- 抓資料 ----------

def fetch_month(code, ym):
    js = tget(f"{TW}/afterTrading/STOCK_DAY?date={ym.replace('-', '')}01&stockNo={code}&response=json")
    out = {}
    for r in js.get("data") or []:
        d = roc_date(r[0])
        o, h, lo, c, v = num(r[3]), num(r[4]), num(r[5]), num(r[6]), num(r[1])
        if d and c:
            out[d.isoformat()] = [o, h, lo, c, int(v or 0)]
    return out


def months_back(today, n):
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


def update(stocks, today):
    DATA.mkdir(parents=True, exist_ok=True)
    data = {c: load(c) for c, *_ in stocks}

    # 1. 每日股價：第一次補 13 個月，之後只抓這個月和上個月
    for code, *_ in stocks:
        d = data[code]
        old = (today - dt.timedelta(days=380)).isoformat()
        need = months_back(today, 14) if not any(k <= old for k in d["daily"]) else months_back(today, 2)
        need = [m for m in need if f"{code}:{m}" not in d.setdefault("nodata", [])]
        for ym in need:
            try:
                got = fetch_month(code, ym)
                d["daily"].update(got)
                # 還沒上市的月份記下來，之後不再重抓
                if not got and ym < today.strftime("%Y-%m"):
                    d["nodata"].append(f"{code}:{ym}")
            except Exception as e:  # noqa: BLE001
                log(f"{code} {ym} 股價失敗 {e!r}")
        log(f"{code} 股價 {len(d['daily'])} 天")

    # 交易日清單（用台積電或第一檔）
    days = sorted(set().union(*[set(data[c]["daily"]) for c, *_ in stocks]))
    recent = days[-20:]
    codes = [c for c, *_ in stocks]

    # 2. 三大法人、融資融券：最近 20 個交易日，缺哪天補哪天（一次抓全部股票）
    def per_day(kind, url_fn, parse_fn):
        have = set.intersection(*[set(data[c][kind]) for c in codes]) if codes else set()
        for day in recent:
            if day in have:
                continue
            try:
                rows = parse_fn(tget(url_fn(day.replace("-", ""))))
            except Exception as e:  # noqa: BLE001
                log(f"{kind} {day} 失敗 {e!r}")
                continue
            for c in codes:
                if c in rows:
                    data[c][kind][day] = rows[c]

    def parse_t86(js):
        f = js["fields"]
        fi = next(i for i, n in enumerate(f) if n.startswith("外陸資買賣超"))
        fd = next((i for i, n in enumerate(f) if n.startswith("外資自營商買賣超")), None)
        ti = next(i for i, n in enumerate(f) if n.startswith("投信買賣超"))
        di = next(i for i, n in enumerate(f) if n == "自營商買賣超股數")
        out = {}
        for r in js.get("data") or []:
            fo = (num(r[fi]) or 0) + ((num(r[fd]) or 0) if fd is not None else 0)
            out[r[0].strip()] = [int(fo), int(num(r[ti]) or 0), int(num(r[di]) or 0)]
        return out

    def parse_margin(js):
        tab = next(t for t in js["tables"] if "彙總" in (t.get("title") or ""))
        out = {}
        for r in tab.get("data") or []:
            out[r[0].strip()] = [int(num(r[6]) or 0), int(num(r[12]) or 0)]
        return out

    per_day("inst", lambda d: f"{TW}/fund/T86?date={d}&selectType=ALL&response=json", parse_t86)
    per_day("margin", lambda d: f"{TW}/marginTrading/MI_MARGN?date={d}&selectType=ALL&response=json", parse_margin)

    # 3. 配息紀錄：除權除息計算結果表（今年每次都抓；前兩年只抓一次）
    years = [today.year, today.year - 1, today.year - 2]
    for y in years:
        mark = DATA / f"_divs_{y}.done"
        done = set(mark.read_text().split()) if mark.exists() else set()
        if y != today.year and set(codes) <= done:
            continue
        end = today if y == today.year else dt.date(y, 12, 31)
        try:
            js = tget(f"{TW}/exRight/TWT49U?startDate={y}0101&endDate={end:%Y%m%d}&response=json")
        except Exception as e:  # noqa: BLE001
            log(f"除權息 {y} 失敗 {e!r}")
            continue
        for r in js.get("data") or []:
            c = r[1].strip()
            if c in data and "息" in r[6]:
                d = roc_date(r[0])
                cash, prev = num(r[5]), num(r[3])
                if d and cash:
                    data[c]["divs"][d.isoformat()] = [cash, prev]
        if y != today.year:
            mark.write_text(" ".join(codes))

    # 4. 即將除息（預告表）、本益比
    try:
        js = tget(f"{TW}/exRight/TWT48U?response=json")
        for c in codes:
            data[c]["upcoming"] = None
        for r in js.get("data") or []:
            c = r[1].strip()
            d = roc_date(r[0])
            if c in data and d and d >= today:
                data[c]["upcoming"] = [d.isoformat(), num(r[7])]
    except Exception as e:  # noqa: BLE001
        log(f"預告表失敗 {e!r}")
    try:
        for r in get("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL"):
            if r.get("Code") in data:
                data[r["Code"]]["ratio"] = [num(r.get("PEratio")), num(r.get("DividendYield")), num(r.get("PBratio"))]
    except Exception as e:  # noqa: BLE001
        log(f"本益比失敗 {e!r}")

    # 5. 相關新聞：Google 新聞的標題和連結（只放標題、連到原網站）
    for code, name, kind, _ in stocks:
        q = urllib.parse.quote(f"{name} {code}" if kind == "ETF" else f"{name} 股價 OR {name} 營收 OR {name} 法人")
        try:
            data[code]["gnews"] = fetch_gnews(q, name, code)
        except Exception as e:  # noqa: BLE001
            log(f"{code} 新聞失敗 {e!r}")

    for c in codes:
        save(c, data[c])


def fetch_gnews(q, name, code):
    url = f"https://news.google.com/rss/search?q={q}+when:7d&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    out, seen = [], set()
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        src = (it.findtext("source") or "").strip()
        link = (it.findtext("link") or "").strip()
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3].strip()
        if not title or not link.startswith("https://") or (name not in title and code not in title):
            continue
        key = re.sub(r"\W", "", title)[:18]
        if key in seen:
            continue
        seen.add(key)
        try:
            when = email.utils.parsedate_to_datetime(it.findtext("pubDate")).astimezone(TZ).strftime("%Y-%m-%d %H:%M")
        except Exception:  # noqa: BLE001
            when = ""
        out.append({"title": title[:80], "source": src[:30], "url": link, "time": when})
    out.sort(key=lambda x: x["time"], reverse=True)
    return out[:6]


def own_news(name, code):
    """早報裡提到這檔的新聞（自己寫的摘要）。"""
    out = []
    for p in sorted((ROOT / "news" / "data").glob("????-??-??.json"), reverse=True)[:14]:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        items = list(d.get("top", [])) + [x for sec in d.get("sections", []) for x in sec.get("items", [])]
        for it in items:
            if name in it.get("title", "") or name in it.get("summary", "") or code in it.get("title", ""):
                out.append({**it, "date": d["date"]})
    return out[:3]


# ---------- 畫圖（靜態 SVG） ----------

GREEN, GOLD, BROWN, RED, DOWN = "#1E5631", "#E0A100", "#8A5A1E", "#D2222D", "#1F8A4C"


def fmt(v, nd=2):
    if v is None:
        return "—"
    if abs(v) >= 1000:
        return f"{v:,.0f}" if v == int(v) else f"{v:,.{nd}f}".rstrip("0").rstrip(".")
    return f"{v:.{nd}f}".rstrip("0").rstrip(".")


def ma(vals, n):
    out = []
    for i in range(len(vals)):
        out.append(sum(vals[i - n + 1:i + 1]) / n if i >= n - 1 else None)
    return out


def chart(rows, n):
    """rows：[(date, o, h, l, c, v)] 全部；n：顯示最後幾天。"""
    closes = [r[4] for r in rows]
    m20, m60 = ma(closes, 20), ma(closes, 60)
    rows, m20, m60 = rows[-n:], m20[-n:], m60[-n:]
    W, H, VH, L, R, T = 560, 210, 64, 4, 58, 10
    vals = [r[4] for r in rows] + [x for x in m20 + m60 if x]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.08 or hi * 0.02
    lo, hi = lo - pad, hi + pad
    k = len(rows)
    xs = [L + (W - L - R) * (i + 0.5) / k for i in range(k)]

    def y(v):
        return T + (H - T - 6) * (1 - (v - lo) / (hi - lo))
    parts = [f'<svg viewBox="0 0 {W} {H + VH + 24}" role="img" aria-label="股價走勢圖" preserveAspectRatio="none" class="ch">']
    # 格線與價格標示
    for i in range(5):
        v = lo + (hi - lo) * (i + 0.5) / 5
        yy = y(v)
        parts.append(f'<line x1="{L}" x2="{W - R}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="#EAD7A8" stroke-width="1"/>'
                     f'<text x="{W - R + 6}" y="{yy + 4:.1f}" font-size="15" fill="#7A6A4E">{fmt(v, 1)}</text>')
    # 月份標示
    last_m = None
    labels = []
    for i, r in enumerate(rows):
        mth = r[0][5:7]
        if mth != last_m:
            if last_m is not None:
                parts.append(f'<line x1="{xs[i]:.1f}" x2="{xs[i]:.1f}" y1="{T}" y2="{H + VH}" stroke="#F1E4C4" stroke-width="1"/>')
            lab = f"{int(mth)}月" if n > 30 else f"{int(mth)}/{int(r[0][8:])}"
            if n <= 30 and last_m is not None:
                lab = f"{int(mth)}/{int(r[0][8:])}"
            labels.append((xs[i], lab))
            last_m = mth
    if len(labels) > 1 and labels[1][0] - labels[0][0] < 48:
        labels.pop(0)
    for x, lab in labels:
        parts.append(f'<text x="{x:.1f}" y="{H + VH + 18}" font-size="15" fill="#7A6A4E">{lab}</text>')
    # 均線
    for series, color in ((m60, BROWN), (m20, GOLD)):
        pts = [f"{xs[i]:.1f},{y(v):.1f}" for i, v in enumerate(series) if v]
        if len(pts) > 1:
            parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="1.6" stroke-dasharray="{"5 3" if color == BROWN else "none"}"/>')
    # 收盤價
    pts = " ".join(f"{xs[i]:.1f},{y(r[4]):.1f}" for i, r in enumerate(rows))
    area = f"{xs[0]:.1f},{H - 6} " + pts + f" {xs[-1]:.1f},{H - 6}"
    parts.append(f'<polygon points="{area}" fill="{GREEN}" opacity=".07"/>')
    parts.append(f'<polyline points="{pts}" fill="none" stroke="{GREEN}" stroke-width="2.2" stroke-linejoin="round"/>')
    parts.append(f'<circle cx="{xs[-1]:.1f}" cy="{y(rows[-1][4]):.1f}" r="4" fill="{GREEN}"/>')
    # 成交量
    vmax = max(r[5] for r in rows) or 1
    bw = max(1.0, (W - L - R) / k * 0.7)
    prev = None
    full = [r for r in rows]
    for i, r in enumerate(full):
        up = prev is None or r[4] >= prev
        hgt = (VH - 8) * r[5] / vmax
        parts.append(f'<rect x="{xs[i] - bw / 2:.1f}" y="{H + VH - hgt:.1f}" width="{bw:.1f}" height="{hgt:.1f}" fill="{RED if up else DOWN}" opacity=".75"/>')
        prev = r[4]
    parts.append(f'<text x="{W - R + 6}" y="{H + 14}" font-size="15" fill="#7A6A4E">成交量</text>')
    parts.append("</svg>")
    return "".join(parts)


def inst_chart(items):
    """items：[(date, foreign, trust, dealer)]，單位張。"""
    W, H, L, R = 560, 170, 4, 4
    k = len(items)
    vmax = max([abs(v) for it in items for v in it[1:]] + [1])
    mid = H / 2
    gw = (W - L - R) / k
    bw = gw * 0.26
    cols = (GREEN, GOLD, BROWN)
    parts = [f'<svg viewBox="0 0 {W} {H + 20}" role="img" aria-label="三大法人買賣超" preserveAspectRatio="none" class="ch">',
             f'<line x1="{L}" x2="{W - R}" y1="{mid}" y2="{mid}" stroke="#CDBB8E"/>']
    for i, it in enumerate(items):
        x0 = L + gw * i + gw * 0.11
        for j, v in enumerate(it[1:]):
            h = (mid - 8) * abs(v) / vmax
            yy = mid - h if v >= 0 else mid
            parts.append(f'<rect x="{x0 + j * bw:.1f}" y="{yy:.1f}" width="{bw - 1:.1f}" height="{max(h, .5):.1f}" fill="{cols[j]}"/>')
        if i % 5 == 0 or i == k - 1:
            d = it[0]
            parts.append(f'<text x="{L + gw * i + gw / 2:.1f}" y="{H + 16}" font-size="15" fill="#7A6A4E" text-anchor="middle">{int(d[5:7])}/{int(d[8:])}</text>')
    parts.append("</svg>")
    return "".join(parts)


# ---------- 網頁 ----------

CSS2 = """
.sh{padding-top:16px}
.sh h1{font-size:26px;margin:0}.sh h1 small{font-size:15px;color:var(--mute);font-weight:500;margin-left:4px}
.quote{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 12px;margin:2px 0 10px}
.quote .px{font-size:40px;font-weight:900;font-variant-numeric:tabular-nums;line-height:1.1}
.quote .chg{font-size:18px;font-weight:900}
.quote .dt{color:var(--mute);font-size:13.5px}
.kv{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin:12px 0 0;background:var(--card);border:1px solid var(--line);border-radius:14px;overflow:hidden}
.kv div{padding:7px 10px;border-right:1px solid var(--line);border-bottom:1px solid var(--line);margin:0 -1px -1px 0}
.kv b{display:block;font-size:12px;color:var(--mute);font-weight:500;white-space:nowrap}
.kv span{font-size:15.5px;font-weight:800;font-variant-numeric:tabular-nums;white-space:nowrap}
.sum{background:#fff;border-left:5px solid var(--green);border-radius:10px;padding:9px 14px;margin:12px 0 0;font-size:15px}
.box{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:12px 14px}
.rng{display:flex;flex-wrap:wrap;gap:6px}.rng .panes,.rng .lg{flex-basis:100%}
.rng input{position:absolute;opacity:0;pointer-events:none}
.rng label{border:1px solid var(--line);background:#fff;border-radius:999px;padding:4px 12px;font-size:14px;font-weight:700;cursor:pointer}
.rng input:checked+label{background:var(--green);color:#fff;border-color:var(--green)}
.rng input:focus-visible+label{outline:2px solid var(--ink)}
.pane{display:none}
#r1:checked~.panes .p1,#r3:checked~.panes .p3,#r6:checked~.panes .p6,#r12:checked~.panes .p12{display:block}
svg.ch{width:100%;max-width:760px;height:auto;display:block}
.lg{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;color:var(--mute);margin:6px 0 0}
.lg i{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-right:5px;background:var(--c)}
.lg i.sq{height:10px;width:10px;border-radius:2px}
table.t{width:100%;border-collapse:collapse;font-size:15px;font-variant-numeric:tabular-nums}
table.t th{font-size:13px;color:var(--mute);font-weight:500;text-align:right;padding:6px 6px;border-bottom:1px solid var(--line)}
table.t td{text-align:right;padding:7px 6px;border-bottom:1px dashed var(--line)}
table.t th:first-child,table.t td:first-child{text-align:left}
.pos{color:var(--red);font-weight:700}.neg{color:var(--down);font-weight:700}
.nws{list-style:none;margin:0;padding:0;background:var(--card);border:1px solid var(--line);border-radius:16px}
.nws li{padding:10px 14px;border-top:1px dashed var(--line)}.nws li:first-child{border-top:0}
.nws b{font-size:16px;line-height:1.45}.nws a{text-decoration:none}.nws a:hover b{text-decoration:underline}
.nws .nm{display:block;font-size:13px;color:var(--mute);margin-top:3px}.nws .nm a{color:var(--brown);font-weight:700}
.nws p.s{margin:3px 0 0;font-size:14.5px}
.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.up5{background:#fff;border:2px solid var(--red);border-radius:14px;padding:10px 14px;margin:0 0 10px}
.grid3s{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.sc{display:block;text-decoration:none;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}
.sc:hover{border-color:var(--green)}
.sc b{font-size:17px}.sc small{color:var(--mute);margin-left:6px}
.sc .p{display:block;font-size:22px;font-weight:900;font-variant-numeric:tabular-nums;margin-top:2px}
.tools{display:flex;gap:8px;margin:14px 0 0}
.tools input,.tools select{font:inherit;font-size:16px;border:1px solid var(--line);border-radius:12px;background:#fff;padding:9px 12px;min-height:44px}
.tools input{flex:1}
.fcs{display:flex;gap:6px;overflow-x:auto;padding:10px 0 4px;scrollbar-width:none}.fcs::-webkit-scrollbar{display:none}
.fc{flex:0 0 auto;font:inherit;font-size:14.5px;font-weight:700;border:1px solid var(--line);background:var(--card);border-radius:999px;padding:6px 14px;cursor:pointer;color:var(--ink)}
.fc.on{background:var(--green);border-color:var(--green);color:#fff}
.slist{background:var(--card);border:1px solid var(--line);border-radius:16px;margin-top:6px;overflow:hidden}
.srow{display:grid;grid-template-columns:minmax(0,1fr) 64px 84px 76px;gap:10px;align-items:center;padding:8px 14px;border-top:1px solid var(--line);text-decoration:none}
.srow[hidden]{display:none}.srow:first-child{border-top:0}.srow:hover{background:#fff}
.srow .nm{line-height:1.3}.srow .nm b{display:block;font-size:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.srow .nm small{display:block;color:var(--mute);font-size:12px}
.srow .px{text-align:right;font-weight:800;font-variant-numeric:tabular-nums}
.srow .pc{text-align:center;font-weight:800;font-size:14px;border-radius:8px;padding:4px 0;font-variant-numeric:tabular-nums;background:#eee}
.srow .pc.pos{background:var(--red);color:#fff}.srow .pc.neg{background:var(--down);color:#fff}
svg.sp{width:64px;height:24px;display:block}
@media (max-width:420px){.srow{grid-template-columns:minmax(0,1fr) 48px 70px 68px;gap:8px;padding:9px 12px}svg.sp{width:48px}}
.faq details{background:#fff;border:1px solid var(--line);border-radius:14px;padding:10px 16px;margin:0 0 10px}
.faq summary{font-weight:700;cursor:pointer}.faq p{margin:8px 0 2px;font-size:15px}
.kbar{display:flex;align-items:center;gap:12px;margin:18px 0 0;background:var(--green);color:#fff;text-decoration:none;border-radius:16px;padding:12px 14px;box-shadow:0 5px 0 #0d2e19}
.kbar img{width:52px;height:52px;border-radius:12px;flex:0 0 auto;background:#fff}
.kbar span{font-size:14.5px;line-height:1.5;flex:1}.kbar b{display:block;font-size:16px;color:#FFD54A}
.kbar i{font-style:normal;font-weight:700;background:var(--red);border-radius:999px;padding:8px 14px;white-space:nowrap;font-size:14px}
@media (max-width:860px){.two{grid-template-columns:1fr}.grid3s{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:640px){.kv div{padding:6px 8px}.kv span{font-size:14.5px}.quote .px{font-size:36px}
.kbar{flex-wrap:wrap}.kbar span{flex:1 1 60%}.kbar i{flex:1 0 100%;text-align:center}}
"""


def sign(v, nd=0, unit=""):
    if v is None:
        return "—"
    cls = "pos" if v > 0 else "neg" if v < 0 else ""
    s = f"{v:+,.{nd}f}{unit}"
    return f'<span class="{cls}">{s}</span>'


def lots(shares):
    return round(shares / 1000)


def shell(title, desc, canon, body, ld, active="stocks/", og_title=None):
    ld_s = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canon)}">
<meta property="og:type" content="article">
<meta property="og:title" content="{esc(og_title or title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canon)}">
<meta property="og:image" content="{SITE}news/og.jpg">
<meta property="og:locale" content="zh_TW">
<link rel="icon" href="{SITE}news/icon.png">
<script type="application/ld+json">{ld_s}</script>
<style>{CSS}{NAV_CSS}{CSS2}</style>
<script data-goatcounter="https://shujingtong.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
</head>
<body>
{site_header(active, "stocks-dl-header")}
{body}
<footer><div class="wrap">
<p>資料來源：臺灣證券交易所每日收盤行情、三大法人買賣超、融資融券、除權除息資料（政府資料開放授權條款第 1 版），每個交易日收盤後自動更新，不是即時報價；數字以證交所公告為準。本頁只整理公開資訊，不是投資建議。</p>
<p><a href="{SITE}news/">今日財經早報</a> · <a href="{SITE}etf-dividend/">ETF 除息行事曆</a> · <a href="{SITE}holidays/">台股休市日</a> · <a href="{SITE}">誰是韭菜王</a> · <a href="{PZ_SITE}">韭菜轉珠</a> · 思潮行者工作室出品</p>
</div></footer>
</body>
</html>
"""


GAMES = f"""<h2>🎮 看完行情，用假錢練一下</h2>
<div class="apps">
<div class="app"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><div><b>誰是韭菜王｜模擬股市</b><p>全台同一個模擬股市，新聞有真有假、利多也會出盡。用 500 萬虛擬資金練買賣，賠的是假錢、學到的是真的。</p><a class="cta" data-goatcounter-click="stocks-dl-leekking" href="{esc(DL)}">App Store 免費下載</a></div></div>
<div class="app pz"><img src="{PZ_ICON}" alt="韭菜轉珠"><div><b>韭菜轉珠｜台股題材轉珠 RPG</b><p>台灣50 變成角色，從 1990 萬點崩盤一路打到 AI 行情。一關 1～2 分鐘，把作空的空軍轉下來。</p><a class="cta" data-goatcounter-click="stocks-dl-puzzle-ios" href="{esc(PZ_IOS)}">App Store</a><a class="cta gp" data-goatcounter-click="stocks-dl-puzzle-play" href="{esc(PZ_PLAY)}">Google Play</a> <a class="alt" href="{PZ_SITE}">遊戲介紹 ›</a></div></div>
</div>"""


def md(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.month}/{d.day}（{WEEK[d.weekday()]}）"


def stock_page(code, name, kind, intro, d, others):
    daily = sorted(d["daily"].items())
    if len(daily) < 2:
        return None
    rows = [(k, *v) for k, v in daily]
    last, prev = rows[-1], rows[-2]
    date, o, h, lo, c, vol = last
    chg = c - prev[4]
    pct = chg / prev[4] * 100
    tone = "pos" if chg > 0 else "neg" if chg < 0 else ""
    yr = [r for r in rows if r[0] >= (dt.date.fromisoformat(date) - dt.timedelta(days=365)).isoformat()]
    hi52, lo52 = max(r[2] for r in yr if r[2]), min(r[3] for r in yr if r[3])
    base = [r for r in rows if r[0] < date[:4] + "-01-01"]
    ytd = (c / base[-1][4] - 1) * 100 if base else None

    # 配息：近一年合計
    divs = sorted(d["divs"].items(), reverse=True)
    cut = (dt.date.fromisoformat(date) - dt.timedelta(days=365)).isoformat()
    cash_12m = sum(v[0] for k, v in divs if k > cut)
    kv = [("開盤", fmt(o)), ("最高", fmt(h)), ("最低", fmt(lo)), ("成交量", f"{lots(vol):,} 張"),
          ("52週高", fmt(hi52)), ("52週低", fmt(lo52)),
          ("今年以來", f"{ytd:+.2f}%" if ytd is not None else "—")]
    ratio = d.get("ratio")
    if kind == "股票" and ratio:
        kv.append(("本益比", fmt(ratio[0])))
    elif cash_12m:
        kv.append(("近一年殖利率", f"{cash_12m / c * 100:.2f}%"))
    else:
        kv.append(("近一年配息", "—"))

    # 三大法人
    inst = sorted(d["inst"].items())[-20:]
    inst_l = [(k, lots(v[0]), lots(v[1]), lots(v[2])) for k, v in inst]

    def tot(n, j):
        return sum(x[j] for x in inst_l[-n:])
    summary = f"{esc(name)} {md(date)}收盤 {fmt(c)} 元，{'上漲' if chg > 0 else '下跌' if chg < 0 else '平盤'}"
    if chg:
        summary += f" {fmt(abs(chg))} 元（{pct:+.2f}%）"
    summary += "。"
    if inst_l:
        f5 = tot(5, 1)
        summary += f"外資近 5 個交易日{'買超' if f5 >= 0 else '賣超'} {abs(f5):,} 張"
        t5 = tot(5, 2)
        summary += f"，投信{'買超' if t5 >= 0 else '賣超'} {abs(t5):,} 張。"

    charts = []
    for key, n, lab in (("1", 22, "1 個月"), ("3", 66, "3 個月"), ("6", 130, "半年"), ("12", 250, "1 年")):
        if len(rows) >= min(n, 10):
            charts.append((key, lab, chart(rows, min(n, len(rows)))))
    radios = "".join(f'<input type="radio" name="rg" id="r{k}"{" checked" if k == "3" else ""}><label for="r{k}">{lab}</label>' for k, lab, _ in charts)
    panes = "".join(f'<div class="pane p{k}">{svg}</div>' for k, _, svg in charts)

    inst_html = ""
    if inst_l:
        trs = "".join(
            f"<tr><td>{lab}</td><td>{sign(tot(n, 1))}</td><td>{sign(tot(n, 2))}</td><td>{sign(tot(n, 3))}</td></tr>"
            for n, lab in ((1, f"{md(inst_l[-1][0])[:-3]}"), (5, "近 5 日"), (20, f"近 {len(inst_l)} 日")))
        inst_html = f"""<section><h2>🏦 三大法人買賣超</h2><div class="box">
{inst_chart(inst_l)}
<div class="lg"><span><i class="sq" style="--c:{GREEN}"></i>外資</span><span><i class="sq" style="--c:{GOLD}"></i>投信</span><span><i class="sq" style="--c:{BROWN}"></i>自營商</span><span>往上＝買超、往下＝賣超</span></div>
<table class="t"><tr><th>單位：張</th><th>外資</th><th>投信</th><th>自營商</th></tr>{trs}</table></div></section>"""

    mg = sorted(d["margin"].items())[-20:]
    margin_html = ""
    if mg:
        (ld_, (mb, sb)) = mg[-1]
        mb0, sb0 = mg[-2][1] if len(mg) > 1 else (mb, sb)
        mbf, sbf = mg[0][1]
        margin_html = f"""<section><h2>💳 融資融券</h2><div class="box"><table class="t">
<tr><th>{md(ld_)}</th><th>餘額</th><th>比前一天</th><th>近 {len(mg)} 日增減</th></tr>
<tr><td>融資</td><td>{mb:,} 張</td><td>{sign(mb - mb0, unit=' 張')}</td><td>{sign(mb - mbf, unit=' 張')}</td></tr>
<tr><td>融券</td><td>{sb:,} 張</td><td>{sign(sb - sb0, unit=' 張')}</td><td>{sign(sb - sbf, unit=' 張')}</td></tr>
</table><p class="note">融資＝借錢買股票，融券＝借股票來賣。餘額變多，代表用借的在買（或在賣）的人變多。</p></div></section>"""

    up = d.get("upcoming")
    up_html = ""
    if up:
        link = f' <a href="{SITE}etf-dividend/">看 ETF 除息行事曆 ›</a>' if kind == "ETF" else ""
        up_html = (f'<div class="up5">⏰ 下一次除息：<b>{md(up[0])}</b>，每股配息 {fmt(up[1], 4) + " 元" if up[1] else "待公告"}。'
                   f'最晚要在除息日前一個交易日收盤前買進。{link}</div>')
    div_rows = "".join(
        f"<tr><td>{k.replace('-', '/')}</td><td>{fmt(v[0], 4)} 元</td><td>{fmt(v[1])}</td><td>{v[0] / v[1] * 100:.2f}%</td></tr>"
        for k, v in divs[:12] if v[1])
    div_html = f"""<section><h2>💰 配息紀錄</h2>{up_html}<div class="box"><table class="t">
<tr><th>除息日</th><th>每股配息</th><th>除息前收盤</th><th>單次殖利率</th></tr>{div_rows or '<tr><td colspan="4">近三年沒有配息紀錄</td></tr>'}</table>
{f'<p class="note">近一年合計配息 {fmt(cash_12m, 4)} 元，以最新收盤價算約 {cash_12m / c * 100:.2f}%。</p>' if cash_12m else ''}</div></section>"""

    mine = own_news(name, code)
    gn = d.get("gnews") or []
    news_html = ""
    if mine or gn:
        li = "".join(
            f'<li><b>{esc(x["title"])}</b><p class="s">{esc(x["summary"])}</p><span class="nm">{md(x["date"])}早報・<a href="{esc(x["url"])}" target="_blank" rel="noopener nofollow">看原文：{esc(x["source"])} ›</a></span></li>'
            for x in mine)
        li += "".join(
            f'<li><a href="{esc(x["url"])}" target="_blank" rel="noopener nofollow"><b>{esc(x["title"])}</b></a><span class="nm">{esc(x["source"])}{"・" + x["time"][5:10].replace("-", "/") if x["time"] else ""}</span></li>'
            for x in gn)
        news_html = f'<section><h2>📰 {esc(name)}相關新聞 <small>最近一週，點標題看原文</small></h2><ul class="nws">{li}</ul></section>'

    faq = [
        (f"{name}股價多久更新一次？", "每個交易日收盤後自動更新，三大法人大約傍晚、融資融券大約晚上公布後補上。這頁不是盤中即時報價。"),
        ("月線、季線是什麼？", "月線是最近 20 個交易日收盤價的平均，季線是最近 60 個交易日的平均，用來看股價比最近一段時間的平均高還是低。"),
        ("三大法人是誰？", "外資（外國機構投資人）、投信（國內基金公司）、自營商（券商自己的部位）。買超代表當天買的比賣的多。"),
    ]
    faq_html = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in faq)
    oth = "".join(f'<a href="{URL}{oc}/">{esc(on)}（{oc}）</a>' for oc, on, *_ in others if oc != code)

    body = f"""<div class="wrap head sh">
<h1>{esc(name)} <small>{code}・{esc(kind)}</small></h1>
<div class="quote"><span class="px {tone}">{fmt(c)}</span><span class="chg {tone}">{'▲' if chg > 0 else '▼' if chg < 0 else ''}{fmt(abs(chg))}（{pct:+.2f}%）</span><span class="dt">{md(date)}收盤</span></div>
</div>
<main class="wrap">
<div class="box rng">{radios}<div class="panes">{panes}</div>
<div class="lg"><span><i style="--c:{GREEN}"></i>收盤價</span><span><i style="--c:{GOLD}"></i>月線</span><span><i style="--c:{BROWN}"></i>季線</span><span>量：紅漲綠跌</span></div>
</div>
<div class="kv">{"".join(f"<div><b>{a}</b><span>{b}</span></div>" for a, b in kv)}</div>
<p class="sum">{summary}</p>
{inst_html}
{news_html}
<a class="kbar" data-goatcounter-click="stocks-leekking-banner" href="{esc(DL)}"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><span><b>看懂法人在買什麼了嗎？</b>《誰是韭菜王》用 500 萬虛擬資金，在全台同一個模擬股市練買賣，賠的是假錢。</span><i>免費玩 ›</i></a>
<div class="two">{margin_html}{div_html}</div>
<a class="pzbar" data-goatcounter-click="stocks-puzzle-banner" href="{PZ_SITE}"><img src="{PZ_ICON}" alt="韭菜轉珠"><span><b>{'台積電也在遊戲裡' if code == '2330' else '看完行情，休息一下？'}</b>《韭菜轉珠》把台灣50 變成角色，從萬點崩盤打到 AI 行情，把作空的空軍轉下來！</span><i>免費玩 ›</i></a>
<section><h2>ℹ️ 關於{esc(name)}</h2><p class="lead" style="font-size:15.5px;margin:0">{esc(intro)}</p></section>
<section class="faq"><h2>❓ 常見問題</h2>{faq_html}</section>
<h2>🔎 其他熱門個股</h2><div class="past">{oth}<a href="{URL}">全部 ›</a></div>
{GAMES}
</main>"""
    title = f"{name}（{code}）股價走勢、三大法人、融資融券、配息｜誰是韭菜王"
    desc = f"{name} {code} {md(date)}收盤 {fmt(c)} 元（{pct:+.2f}%）。看 1 年股價線圖、成交量、外資投信買賣超、融資融券和歷年配息，每天收盤後自動更新。"[:155]
    ld = [
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "誰是韭菜王", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": "熱門個股", "item": URL},
            {"@type": "ListItem", "position": 3, "name": f"{name} {code}", "item": f"{URL}{code}/"}]},
    ]
    return shell(title, desc, f"{URL}{code}/", body, ld, og_title=f"{name}（{code}）股價")


def index_page(cards, updated):
    chips = "".join(f'<button type="button" class="fc{" on" if f == "全部" else ""}" data-f="{f}">{f}</button>' for f in FILTERS)
    rows = "".join(
        f'<a class="srow" href="{URL}{code}/" data-g="{esc(grp)}" data-k="{esc(name)} {code}" data-p="{pct:.4f}" data-i="{i}">'
        f'<span class="nm"><b>{esc(name)}</b><small>{code}・{esc(grp)}</small></span>{sp}'
        f'<span class="px">{fmt(c)}</span><span class="pc {"pos" if pct > 0 else "neg" if pct < 0 else ""}">{pct:+.2f}%</span></a>'
        for i, (code, name, kind, grp, c, pct, sp) in enumerate(cards))
    body = f"""<div class="wrap head"><span class="kicker">熱門個股</span><h1>熱門台股、ETF 股價一覽</h1>
<p class="upd">資料更新：{esc(updated)}（台灣時間）・點一檔看線圖、法人、新聞</p></div>
<main class="wrap">
<div class="tools"><input id="q" type="search" placeholder="搜尋名稱或代號，例如 台積電、0056" aria-label="搜尋股票">
<select id="so" aria-label="排序"><option value="i">熱門排序</option><option value="up">漲最多</option><option value="dn">跌最多</option></select></div>
<div class="fcs" role="group" aria-label="分類">{chips}</div>
<div class="slist" id="sl">{rows}</div>
<p class="note" id="none" hidden>找不到符合的股票。</p>
<a class="kbar" data-goatcounter-click="stocks-index-banner" href="{esc(DL)}"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><span><b>想試試看自己會不會選股？</b>《誰是韭菜王》用 500 萬虛擬資金練買賣，全台同一個模擬股市一起比。</span><i>免費玩 ›</i></a>
{GAMES}</main>
<script>{{
const L=document.getElementById('sl'),Q=document.getElementById('q'),S=document.getElementById('so'),N=document.getElementById('none');
let F='全部';
const rows=[...L.children];
function draw(){{
  const q=Q.value.trim().toLowerCase();
  const list=rows.filter(r=>(F==='全部'||r.dataset.g===F)&&(!q||r.dataset.k.toLowerCase().includes(q)));
  const k=S.value;
  list.sort((a,b)=>k==='up'?b.dataset.p-a.dataset.p:k==='dn'?a.dataset.p-b.dataset.p:a.dataset.i-b.dataset.i);
  rows.forEach(r=>r.hidden=true);
  list.forEach(r=>{{r.hidden=false;L.appendChild(r)}});
  N.hidden=list.length>0;
}}
document.querySelectorAll('.fc').forEach(b=>b.addEventListener('click',()=>{{
  F=b.dataset.f;document.querySelectorAll('.fc').forEach(x=>x.classList.toggle('on',x===b));draw();
}}));
Q.addEventListener('input',draw);S.addEventListener('change',draw);
}}</script>"""
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "熱門台股、ETF 股價一覽", "url": URL}
    return shell("熱門台股、ETF 股價一覽：台積電、0050、0056…｜誰是韭菜王", "熱門台股和 ETF 的股價線圖、成交量、三大法人、融資融券、配息紀錄和相關新聞，每天收盤後自動更新。", URL, body, ld)


def main():
    today = dt.datetime.now(TZ).date()
    if "--offline" not in sys.argv:
        update(STOCKS, today)
    OUT.mkdir(exist_ok=True)
    cards = []
    for code, name, kind, intro in STOCKS:
        d = load(code)
        page = stock_page(code, name, kind, intro, d, STOCKS)
        if not page:
            log(f"{code} 沒有資料，略過")
            continue
        (OUT / code).mkdir(exist_ok=True)
        (OUT / code / "index.html").write_text(page, encoding="utf-8")
        daily = sorted(d["daily"].items())
        c, p = daily[-1][1][3], daily[-2][1][3]
        grp = "ETF" if kind == "ETF" else GROUP.get(code, "其他")
        cards.append((code, name, kind, grp, c, (c / p - 1) * 100, spark([v[3] for _, v in daily])))
    if cards:
        (OUT / "index.html").write_text(index_page(cards, dt.datetime.now(TZ).strftime("%Y/%m/%d %H:%M")), encoding="utf-8")
    print(f"完成：{len(cards)} 檔")


if __name__ == "__main__":
    main()
