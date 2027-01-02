#!/usr/bin/env python3
"""ETF 除息行事曆：抓證交所、櫃買中心的除權除息預告表，做成每月一頁。

用法：python3 tools/build_exdiv.py          （抓資料＋產生網頁，GitHub Actions 用）
      python3 tools/build_exdiv.py --offline（不抓，只用已存的資料重做網頁）
產生：
  etf-dividend/index.html        這個月
  etf-dividend/YYYY-MM.html      每個月
  etf-dividend/data/YYYY-MM.json 存下來的資料（除息日過了，預告表就不列了，要自己留著）
  etf-dividend/data/holidays.json 休市日（算最後買進日）
抓不到資料就用上次存的，不放錯的數字。
資料來源：臺灣證券交易所、證券櫃檯買賣中心（政府資料開放授權條款第 1 版）。
"""
import datetime as dt
import html
import json
import pathlib
import re
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_news import CSS, DL, NAV_CSS, PZ_IOS, PZ_PLAY, PZ_SITE, PZ_ICON, SITE, nav_html  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "etf-dividend"
DATA = OUT / "data"
DEBUG = ROOT / "_debug"
URL = SITE + "etf-dividend/"
TZ = dt.timezone(dt.timedelta(hours=8))
WEEK = "一二三四五六日"
UA = {"User-Agent": "Mozilla/5.0 (leekking-site ETF calendar; +" + URL + ")"}

TWSE_FORECAST = [
    "https://www.twse.com.tw/rwd/zh/exRight/TWT48U?response=json",
    "https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL",
]
TPEX_FORECAST = [
    "https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost",
    "https://www.tpex.org.tw/web/stock/exright/preAnnounce/PrePost_result.php?l=zh-tw&o=json",
]
TWSE_CLOSE = [
    "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
    "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY_ALL?response=json",
]
TPEX_CLOSE = [
    "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
]
HOLIDAYS = [
    "https://openapi.twse.com.tw/v1/holidaySchedule/holidaySchedule",
    "https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?response=json",
]


def log(*a):
    print(*a, file=sys.stderr)


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def today():
    return dt.datetime.now(TZ).date()


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        raw = r.read()
    txt = raw.decode("utf-8-sig", errors="replace")
    if DEBUG.exists():
        name = re.sub(r"[^A-Za-z0-9]+", "_", url)[-80:]
        (DEBUG / f"{name}.txt").write_text(txt[:20000], encoding="utf-8")
    return json.loads(txt)


def first_ok(urls, parse, what):
    for u in urls:
        try:
            rows = parse(get(u))
            log(f"{what}：{u} → {len(rows)} 筆")
            if rows:
                return rows
        except Exception as e:  # noqa: BLE001
            log(f"{what}：{u} 失敗 {e!r}")
    return None


def roc_date(s):
    """116年01月07日、1160107、116/01/07、2027-01-07 都接受。"""
    s = str(s or "").strip()
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"^(\d{2,3})\D+(\d{1,2})\D+(\d{1,2})", s)
    if m:
        return dt.date(int(m[1]) + 1911, int(m[2]), int(m[3]))
    m = re.match(r"^(\d{3})(\d{2})(\d{2})$", s)
    if m:
        return dt.date(int(m[1]) + 1911, int(m[2]), int(m[3]))
    m = re.match(r"^(\d{4})(\d{2})(\d{2})$", s)
    if m:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    return None


def num(s):
    s = re.sub(r"<[^>]+>", "", str(s or "")).replace(",", "").strip()
    try:
        v = float(s)
    except ValueError:
        return None
    return v


def pick(d, *keys):
    """從 dict 找名稱含有 keys 其中之一的欄位。"""
    for k in keys:
        for kk, v in d.items():
            if k.lower() in str(kk).lower():
                return v
    return None


# ---------- 解析 ----------

def parse_forecast(js, market):
    rows = []
    if isinstance(js, dict) and isinstance(js.get("data"), list) and js.get("fields"):
        f = js["fields"]
        idx = {name: i for i, name in enumerate(f)}

        def col(r, *names):
            for n in names:
                for name, i in idx.items():
                    if n in name and i < len(r):
                        return r[i]
            return None
        for r in js["data"]:
            rows.append({
                "date": col(r, "除權除息日期", "除權息日期", "日期"),
                "code": col(r, "代號"),
                "name": col(r, "名稱"),
                "kind": col(r, "除權息", "權/息"),
                "cash": col(r, "現金股利"),
            })
    elif isinstance(js, dict) and isinstance(js.get("aaData"), list):
        for r in js["aaData"]:
            rows.append({"date": r[0], "code": r[1], "name": r[2], "kind": r[3], "cash": r[7] if len(r) > 7 else None})
    elif isinstance(js, list):
        for r in js:
            if not isinstance(r, dict):
                continue
            rows.append({
                "date": pick(r, "除權除息日", "除權息日", "ExRightsExDividendDate", "ExDividendDate", "Date", "日期"),
                "code": pick(r, "代號", "Code"),
                "name": pick(r, "名稱", "Name"),
                "kind": pick(r, "除權息", "類別", "Type"),
                "cash": pick(r, "現金股利", "CashDividend", "Cash"),
            })
    out = []
    for r in rows:
        code = str(r["code"] or "").strip()
        d = roc_date(r["date"])
        if not code.startswith("00") or not d:
            continue
        cash = num(r["cash"])
        out.append({
            "code": code,
            "name": re.sub(r"<[^>]+>", "", str(r["name"] or "")).strip(),
            "date": d.isoformat(),
            "cash": cash if cash and cash > 0 else None,
            "market": market,
        })
    return out


def parse_close(js):
    out = {}
    if isinstance(js, dict) and isinstance(js.get("data"), list):
        f = js.get("fields") or []
        ci = next((i for i, n in enumerate(f) if "收盤" in n), 7)
        for r in js["data"]:
            v = num(r[ci]) if len(r) > ci else None
            if v:
                out[str(r[0]).strip()] = v
    elif isinstance(js, list):
        for r in js:
            if not isinstance(r, dict):
                continue
            code = pick(r, "SecuritiesCompanyCode", "Code", "代號")
            v = num(pick(r, "ClosingPrice", "Close", "收盤"))
            if code and v:
                out[str(code).strip()] = v
    return out


def parse_holidays(js):
    rows = []
    if isinstance(js, dict) and isinstance(js.get("data"), list):
        for r in js["data"]:
            rows.append((r[0], r[1] if len(r) > 1 else "", r[-1] if len(r) > 2 else ""))
    elif isinstance(js, list):
        for r in js:
            rows.append((pick(r, "Date", "日期"), pick(r, "Name", "名稱") or "", pick(r, "Description", "說明") or ""))
    out = {}
    for d, name, desc in rows:
        day = roc_date(d)
        if not day:
            continue
        # 開始交易日、最後交易日是有開盤的日子，不算休市（只看名稱，說明裡常寫別天的「無交易」）
        if re.search(r"(開始|最後)交易", str(name)):
            continue
        out[day.isoformat()] = re.sub(r"<[^>]+>", "", str(name)).strip()
    return out


# ---------- 資料 ----------

def load_json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def month_file(ym):
    return DATA / f"{ym}.json"


def update(offline):
    DATA.mkdir(parents=True, exist_ok=True)
    hol_p = DATA / "holidays.json"
    holidays = load_json(hol_p, {})
    if offline:
        return holidays
    h = first_ok(HOLIDAYS, parse_holidays, "休市日")
    if h:
        holidays.update(h)
        hol_p.write_text(json.dumps(dict(sorted(holidays.items())), ensure_ascii=False, indent=1), encoding="utf-8")

    tw = first_ok(TWSE_FORECAST, lambda j: parse_forecast(j, "上市"), "上市預告表")
    tp = first_ok(TPEX_FORECAST, lambda j: parse_forecast(j, "上櫃"), "上櫃預告表")
    closes = {}
    for urls, what in ((TWSE_CLOSE, "上市收盤"), (TPEX_CLOSE, "上櫃收盤")):
        c = first_ok(urls, lambda j: list(parse_close(j).items()), what)
        if c:
            closes.update(dict(c))

    now = today().isoformat()
    stamp = dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    fresh = {}
    for r in (tw or []) + (tp or []):
        fresh[(r["code"], r["date"])] = r
    markets_ok = set()
    if tw is not None:
        markets_ok.add("上市")
    if tp is not None:
        markets_ok.add("上櫃")

    months = {r["date"][:7] for r in fresh.values() if r["date"] >= now[:8] + "01"}
    months |= {p.stem for p in DATA.glob("????-??.json")}
    for ym in sorted(months):
        p = month_file(ym)
        old = {(x["code"], x["date"]): x for x in load_json(p, [])}
        new = {}
        for k, x in old.items():
            # 還沒除息、這次有抓到那個市場、預告表卻沒有了 → 日期改了或取消，拿掉
            if x["date"] >= now and x["market"] in markets_ok and k not in fresh:
                continue
            new[k] = x
        for k, r in fresh.items():
            if r["date"][:7] != ym:
                continue
            # 已經過了、以前沒記到的就不補（那個月的資料不完整，放了會誤導）
            if r["date"] < now and k not in new:
                continue
            x = dict(new.get(k, {}))
            x.update({kk: v for kk, v in r.items() if v is not None or kk not in x})
            if r["cash"] is None and new.get(k, {}).get("cash"):
                x["cash"] = new[k]["cash"]
            # 收盤價只在除息前更新（除息後股價會掉，拿來算殖利率會失真）
            if r["date"] > now and r["code"] in closes:
                x["close"] = closes[r["code"]]
                x["close_at"] = stamp
            x["seen"] = stamp
            new[k] = x
        rows = sorted(new.values(), key=lambda x: (x["date"], x["code"]))
        if rows:
            p.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return holidays


# ---------- 網頁 ----------

def is_trading(d, holidays):
    return d.weekday() < 5 and d.isoformat() not in holidays


def last_buy(ex, holidays):
    d = ex - dt.timedelta(days=1)
    for _ in range(20):
        if is_trading(d, holidays):
            return d
        d -= dt.timedelta(days=1)
    return None


def md(d):
    return f"{d.month}/{d.day}（{WEEK[d.weekday()]}）"


def money(v):
    if v is None:
        return "待公告"
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return f"{s} 元"


EXTRA_CSS = """
.mtabs{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0 0}
.mtabs a,.mtabs b{text-decoration:none;font-size:14px;border:1px solid var(--line);background:var(--card);border-radius:999px;padding:5px 13px}
.mtabs b{background:var(--green);color:#fff;border-color:var(--green)}
.stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:16px 0 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px 12px}
.stat b{display:block;font-size:26px;font-weight:900;color:var(--green);line-height:1.2}
.stat span{font-size:13px;color:var(--mute)}
.next{background:#fff;border:2px solid var(--red);border-radius:16px;padding:14px 16px;margin:14px 0 0}
.next b{color:var(--red)}
.cal{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:10px}
.cal .h{text-align:center;font-size:13px;color:var(--mute);font-weight:700}
.cal .d{min-height:74px;border-radius:10px;background:#fff;border:1px solid var(--line);padding:4px 5px;font-size:12px;line-height:1.35}
.cal .d.off{background:transparent;border-color:transparent}
.cal .d.hol{background:#F3E9CF;color:var(--mute)}
.cal .d.today{border:2px solid var(--red)}
.cal .n{font-weight:900;font-size:13px}
.cal .c{display:block;color:var(--green);font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cal .more{color:var(--mute)}
.cal .dot{display:none}
.day{background:var(--card);border:1px solid var(--line);border-radius:16px;margin:0 0 12px;overflow:hidden}
.day .dh{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:baseline;background:var(--green);color:#fff;padding:8px 14px}
.day .dh b{font-size:17px}.day .dh span{font-size:13.5px;opacity:.92}
.day.past .dh{background:#8C8472}
.row{display:grid;grid-template-columns:minmax(0,1.6fr) repeat(3,minmax(0,1fr));gap:8px;padding:10px 14px;border-top:1px dashed var(--line);align-items:center}
.row:first-of-type{border-top:0}
.row .nm b{display:block;font-size:16px}.row .nm span{font-size:13px;color:var(--mute)}
.row .k{font-size:12px;color:var(--mute);display:block}
.row .v{font-weight:900;font-variant-numeric:tabular-nums}
.row .pend{color:var(--mute);font-weight:500}
.faq details{background:#fff;border:1px solid var(--line);border-radius:14px;padding:10px 16px;margin:0 0 10px}
.faq summary{font-weight:700;cursor:pointer}
.faq p{margin:8px 0 2px;font-size:15px}
.kbar{display:flex;align-items:center;gap:12px;margin:18px 0 0;background:var(--green);color:#fff;text-decoration:none;border-radius:16px;padding:12px 14px;box-shadow:0 5px 0 #0d2e19}
.kbar img{width:52px;height:52px;border-radius:12px;flex:0 0 auto;background:#fff}
.kbar span{font-size:14.5px;line-height:1.5;flex:1}.kbar b{display:block;font-size:16px;color:#FFD54A}
.kbar i{font-style:normal;font-weight:700;background:var(--red);border-radius:999px;padding:8px 14px;white-space:nowrap;font-size:14px}
@media (max-width:640px){
.cal .c,.cal .more{display:none}.cal .d{min-height:46px;text-align:center}.cal .dot{display:inline-block;margin-top:2px;background:var(--green);color:#fff;border-radius:999px;font-size:11px;padding:0 6px;font-weight:700}
.row{grid-template-columns:repeat(3,minmax(0,1fr))}.row .nm{grid-column:1/-1}
.stats .stat b{font-size:22px}
.kbar{flex-wrap:wrap}.kbar span{flex:1 1 60%}.kbar i{flex:1 0 100%;text-align:center}
}
"""

FAQ = [
    ("最後買進日是哪一天？",
     "除息日的前一個交易日，就是最後買進日。這天收盤前買進、而且沒有賣掉，才參加這次配息；除息日當天或之後才買，這次就領不到。遇到週末或休市日，就往前找最近一個有開盤的日子。"),
    ("除息當天買，還領得到配息嗎？",
     "領不到。除息日當天股價會先扣掉配息金額，所以當天買的人不參加這次配息。"),
    ("表上的殖利率怎麼算？",
     "單次殖利率＝這次每單位配息 ÷ 除息前最近一天的收盤價。這只是這一次的配息比例，不是一整年的殖利率；一年配幾次、每次多少都不一定。"),
    ("配息什麼時候入帳？",
     "每檔 ETF 的發放日不同，以發行的投信公告為準，通常在除息日後幾週入帳。配息「待公告」代表投信還沒公布實際金額，公布後這頁會自動更新。"),
]


def build_month(ym, rows, all_months, holidays, now, updated):
    y, m = map(int, ym.split("-"))
    first = dt.date(y, m, 1)
    nxt = (first + dt.timedelta(days=32)).replace(day=1)
    by_day = {}
    for r in rows:
        by_day.setdefault(r["date"], []).append(r)
    n = len({r["code"] for r in rows})
    n_tw = len({r["code"] for r in rows if r["market"] == "上市"})
    n_tp = n - n_tw
    n_cash = sum(1 for r in rows if r.get("cash"))
    upcoming = [r for r in rows if r["date"] >= now.isoformat()]

    # 月曆
    cells = "".join(f'<div class="h">{w}</div>' for w in WEEK)
    cells += '<div class="d off"></div>' * first.weekday()
    d = first
    while d < nxt:
        iso = d.isoformat()
        cls = ["d"]
        if d == now:
            cls.append("today")
        if d.weekday() >= 5 or iso in holidays:
            cls.append("hol")
        items = by_day.get(iso, [])
        inner = f'<span class="n">{d.day}</span>'
        if iso in holidays and d.weekday() < 5:
            inner += f'<span class="c" style="color:var(--mute)">休市</span>'
        for r in items[:3]:
            inner += f'<a class="c" href="#d{iso}">{esc(r["code"])}</a>'
        if len(items) > 3:
            inner += f'<span class="more">＋{len(items) - 3} 檔</span>'
        if items:
            inner += f'<a class="dot" href="#d{iso}">{len(items)}</a>'
        cells += f'<div class="{" ".join(cls)}">{inner}</div>'
        d += dt.timedelta(days=1)

    # 每天的清單
    days = []
    for iso in sorted(by_day):
        ex = dt.date.fromisoformat(iso)
        lb = last_buy(ex, holidays)
        past = iso < now.isoformat()
        head = f'<b>{md(ex)} 除息</b><span>最後買進日 {md(lb) if lb else "—"}</span>'
        if past:
            head += "<span>已除息</span>"
        rs = []
        for r in sorted(by_day[iso], key=lambda x: x["code"]):
            cash, close = r.get("cash"), r.get("close")
            yld = f"{cash / close * 100:.2f}%" if cash and close else "—"
            cash_html = f'<span class="v">{money(cash)}</span>' if cash else '<span class="v pend">待公告</span>'
            rs.append(
                f'<div class="row"><div class="nm"><b>{esc(r["code"])} {esc(r["name"])}</b><span>{esc(r["market"])}</span></div>'
                f'<div><span class="k">每單位配息</span>{cash_html}</div>'
                f'<div><span class="k">除息前收盤</span><span class="v">{f"{close:g}" if close else "—"}</span></div>'
                f'<div><span class="k">單次殖利率</span><span class="v">{yld}</span></div></div>'
            )
        days.append(f'<section class="day{" past" if past else ""}" id="d{iso}"><div class="dh">{head}</div>{"".join(rs)}</section>')
    if not days:
        days.append('<p class="lead">這個月目前還沒有 ETF 公告除息，有新公告會自動加上。</p>')

    nxt_html = ""
    if upcoming:
        u = upcoming[0]
        same = [r for r in upcoming if r["date"] == u["date"]]
        ex = dt.date.fromisoformat(u["date"])
        lb = last_buy(ex, holidays)
        names = "、".join(f'{r["code"]} {r["name"]}' for r in same[:4]) + (f" 等 {len(same)} 檔" if len(same) > 4 else "")
        nxt_html = (f'<div class="next">⏰ 下一個除息日：<b>{md(ex)}</b>　{esc(names)}<br>'
                    f'想參加這次配息，最晚 <b>{md(lb) if lb else "—"}</b> 收盤前要買進。</div>')

    tabs = []
    for x in all_months:
        label = f"{int(x[5:])} 月" if x[:4] == ym[:4] else f"{x[:4]}/{int(x[5:])}"
        tabs.append(f"<b>{label}</b>" if x == ym else f'<a href="{URL}{x}.html">{label}</a>')

    top_codes = "、".join(dict.fromkeys(r["code"] for r in rows))[:60]
    title = f"{y} 年 {m} 月 ETF 除息一覽：除息日、最後買進日、配息金額｜誰是韭菜王"
    desc = (f"{y} 年 {m} 月共 {n} 檔 ETF 除息（{top_codes}），一頁看除息日、最後買進日、每單位配息和單次殖利率，"
            "資料每天從證交所、櫃買中心自動更新。")[:155]
    canon = URL if ym == now.strftime("%Y-%m") else f"{URL}{ym}.html"
    faq_html = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in FAQ)
    ld = [
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "誰是韭菜王", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": "ETF 除息行事曆", "item": URL},
            {"@type": "ListItem", "position": 3, "name": f"{y} 年 {m} 月", "item": canon}]},
    ]
    ld_s = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    body = f"""<div class="wrap head">
<span class="kicker">ETF 除息行事曆</span>
<h1>{y} 年 {m} 月 ETF 除息一覽</h1>
<p class="lead">這個月要除息的 ETF、最後買進日和配息金額，一頁看完。配息「待公告」的，投信公布後會自動補上。</p>
<p class="upd">資料更新：{esc(updated)}（台灣時間）</p>
<nav class="mtabs" aria-label="月份">{"".join(tabs)}</nav>
<div class="stats"><div class="stat"><b>{n}</b><span>檔 ETF 除息</span></div><div class="stat"><b>{n_tw}／{n_tp}</b><span>上市／上櫃</span></div><div class="stat"><b>{n_cash}</b><span>檔已公布配息</span></div></div>
{nxt_html}
</div>
<main class="wrap">
<h2>🗓️ {m} 月除息月曆 <small>點日期看當天清單</small></h2>
<div class="cal">{cells}</div>
<p class="note">灰底＝週末或休市；日期上的代號是當天除息的 ETF。</p>
<a class="kbar" data-goatcounter-click="exdiv-leekking-banner" href="{esc(DL)}"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><span><b>想練習買 ETF、不怕賠？</b>《誰是韭菜王》給你 500 萬虛擬資金，全台同一個模擬股市，賠的是假錢、學到的是真的。</span><i>免費玩 ›</i></a>
<h2>📋 每天除息清單</h2>
{"".join(days)}
<a class="pzbar" data-goatcounter-click="exdiv-puzzle-banner" href="{PZ_SITE}"><img src="{PZ_ICON}" alt="韭菜轉珠"><span><b>等配息的時候，休息一下？</b>《韭菜轉珠》把台灣50 變成角色，從萬點崩盤打到 AI 行情，把作空的空軍轉下來！</span><i>免費玩 ›</i></a>
<section class="faq"><h2>❓ 常見問題</h2>{faq_html}</section>
<h2>🎮 看完行事曆，來玩一下</h2>
<div class="apps">
<div class="app"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><div><b>誰是韭菜王｜模擬股市</b><p>全台同一個模擬股市，新聞有真有假、利多也會出盡。用 500 萬虛擬資金練買賣，賠的是假錢、學到的是真的。</p><a class="cta" data-goatcounter-click="exdiv-dl-leekking" href="{esc(DL)}">App Store 免費下載</a></div></div>
<div class="app pz"><img src="{PZ_ICON}" alt="韭菜轉珠"><div><b>韭菜轉珠｜台股題材轉珠 RPG</b><p>台灣50 變成角色，從 1990 萬點崩盤一路打到 AI 行情。一關 1～2 分鐘，把作空的空軍轉下來。</p><a class="cta" data-goatcounter-click="exdiv-dl-puzzle-ios" href="{esc(PZ_IOS)}">App Store</a><a class="cta gp" data-goatcounter-click="exdiv-dl-puzzle-play" href="{esc(PZ_PLAY)}">Google Play</a> <a class="alt" href="{PZ_SITE}">遊戲介紹 ›</a></div></div>
</div>
</main>"""
    return f"""<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canon)}">
<meta property="og:type" content="article">
<meta property="og:title" content="{esc(f"{y} 年 {m} 月 ETF 除息一覽")}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canon)}">
<meta property="og:image" content="{SITE}news/og.jpg">
<meta property="og:locale" content="zh_TW">
<link rel="icon" href="{SITE}news/icon.png">
<script type="application/ld+json">{ld_s}</script>
<style>{CSS}{NAV_CSS}{EXTRA_CSS}</style>
<script data-goatcounter="https://shujingtong.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
</head>
<body>
<header><div class="wrap bar"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><a class="brand" href="{URL}">ETF 除息行事曆<span>誰是韭菜王整理</span></a><a class="cta" data-goatcounter-click="exdiv-dl-header" href="{esc(DL)}">免費玩模擬股市</a></div></header>
{nav_html("etf-dividend/")}
{body}
<footer><div class="wrap">
<p>資料來源：臺灣證券交易所、證券櫃檯買賣中心「除權除息預告表」與每日收盤行情（政府資料開放授權條款第 1 版），每天自動更新；配息金額以發行投信公告為準，可能有延遲或異動。本頁只整理公開資訊，不是投資建議。</p>
<p><a href="{SITE}news/">今日財經早報</a> · <a href="{SITE}">誰是韭菜王</a> · <a href="{PZ_SITE}">韭菜轉珠</a> · 思潮行者工作室出品</p>
</div></footer>
</body>
</html>
"""


def main():
    offline = "--offline" in sys.argv
    holidays = update(offline)
    now = today()
    months = sorted(p.stem for p in DATA.glob("????-??.json"))
    cur = now.strftime("%Y-%m")
    if cur not in months:
        months.append(cur)
        months.sort()
    updated = dt.datetime.now(TZ).strftime("%Y/%m/%d %H:%M")
    OUT.mkdir(exist_ok=True)
    for ym in months:
        rows = load_json(month_file(ym), [])
        page = build_month(ym, rows, months, holidays, now, updated)
        (OUT / f"{ym}.html").write_text(page, encoding="utf-8")
        if ym == cur:
            (OUT / "index.html").write_text(page, encoding="utf-8")
    print(f"完成：{len(months)} 個月，本月 {len(load_json(month_file(cur), []))} 筆")


if __name__ == "__main__":
    main()
