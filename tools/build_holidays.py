#!/usr/bin/env python3
"""台股休市日：抓證交所「市場開休市日期」，做成每年一頁。

用法：python3 tools/build_holidays.py [--offline]
產生：holidays/index.html（今年）、holidays/YYYY.html、holidays/data/YYYY.json
抓不到就用上次存的資料。資料來源：臺灣證券交易所。
"""
import datetime as dt
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_exdiv import HOLIDAYS, TZ, WEEK, esc, get, log, pick, roc_date  # noqa: E402
from build_news import CSS, DL, NAV_CSS, PZ_ICON, PZ_IOS, PZ_PLAY, PZ_SITE, SITE, nav_html  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "holidays"
DATA = OUT / "data"
URL = SITE + "holidays/"


def clean(s):
    return re.sub(r"<[^>]+>", " ", str(s or "")).replace("  ", " ").strip()


def fetch():
    for u in HOLIDAYS:
        try:
            js = get(u)
        except Exception as e:  # noqa: BLE001
            log(f"休市日：{u} 失敗 {e!r}")
            continue
        rows = []
        if isinstance(js, dict) and isinstance(js.get("data"), list):
            for r in js["data"]:
                rows.append((r[0], r[1] if len(r) > 1 else "", r[-1] if len(r) > 2 else ""))
        elif isinstance(js, list):
            for r in js:
                rows.append((pick(r, "Date", "日期"), pick(r, "Name", "名稱"), pick(r, "Description", "說明")))
        out = []
        for d, name, desc in rows:
            day = roc_date(d)
            if not day:
                continue
            name = clean(name)
            if re.search(r"(開始|最後)交易", name):
                kind = "open"
            elif "無交易" in name:
                kind = "settle"
            else:
                kind = "closed"
            out.append({"date": day.isoformat(), "name": name, "desc": clean(desc), "kind": kind})
        log(f"休市日：{u} → {len(out)} 筆")
        if out:
            return out
    return None


def save(rows):
    DATA.mkdir(parents=True, exist_ok=True)
    by_year = {}
    for r in rows:
        by_year.setdefault(r["date"][:4], []).append(r)
    for y, rs in by_year.items():
        (DATA / f"{y}.json").write_text(json.dumps(sorted(rs, key=lambda x: x["date"]), ensure_ascii=False, indent=1), encoding="utf-8")


YEAR = [None]


def md(d):
    y = f"{d.year}/" if YEAR[0] and d.year != YEAR[0] else ""
    return f"{y}{d.month}/{d.day}（{WEEK[d.weekday()]}）"


CSS2 = """
.big{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:18px 0 0}
.big div{background:#fff;border:2px solid var(--line);border-radius:16px;padding:12px 14px}
.big div.hot{border-color:var(--red)}
.big b{display:block;font-size:26px;font-weight:900;line-height:1.2;color:var(--green)}
.big .hot b{color:var(--red)}
.big span{font-size:13.5px;color:var(--mute)}
.next{background:#fff;border:2px solid var(--red);border-radius:16px;padding:14px 16px;margin:14px 0 0}
.next b{color:var(--red)}
.brk{background:var(--card);border:1px solid var(--line);border-radius:16px;margin:0 0 12px;overflow:hidden}
.brk.past{opacity:.6}
.brk .bh{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:baseline;background:var(--green);color:#fff;padding:9px 14px}
.brk.past .bh{background:#8C8472}
.brk .bh b{font-size:17px}.brk .bh span{font-size:14px;opacity:.92}
.brk .bb{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;padding:9px 14px}
.brk .k{display:block;font-size:12.5px;color:var(--mute)}
.brk .v{font-weight:900}
.brk p{margin:0;padding:0 14px 10px;font-size:14px;color:var(--mute)}
.year{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.mon{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:8px}
.mon h3{margin:0 0 4px;font-size:15px;text-align:center}
.mon .g{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:2px;font-size:11.5px;text-align:center}
.mon .g i{font-style:normal;color:var(--mute)}
.mon .g span{padding:2px 0;border-radius:5px}
.mon .g .we{color:#B0A58B}
.mon .g .cl{background:var(--red);color:#fff;font-weight:700}
.mon .g .st{background:#F2B8BB;color:#7a1016;font-weight:700}
.mon .g .op{background:var(--green);color:#fff;font-weight:700}
.mon .g .td{outline:2px solid var(--ink)}
.legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13px;color:var(--mute);margin:8px 0 0}
.legend span::before{content:"";display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px;vertical-align:-1px;background:var(--c)}
.faq details{background:#fff;border:1px solid var(--line);border-radius:14px;padding:10px 16px;margin:0 0 10px}
.faq summary{font-weight:700;cursor:pointer}
.faq p{margin:8px 0 2px;font-size:15px}
.kbar{display:flex;align-items:center;gap:12px;margin:18px 0 0;background:var(--green);color:#fff;text-decoration:none;border-radius:16px;padding:12px 14px;box-shadow:0 5px 0 #0d2e19}
.kbar img{width:52px;height:52px;border-radius:12px;flex:0 0 auto;background:#fff}
.kbar span{font-size:14.5px;line-height:1.5;flex:1}.kbar b{display:block;font-size:16px;color:#FFD54A}
.kbar i{font-style:normal;font-weight:700;background:var(--red);border-radius:999px;padding:8px 14px;white-space:nowrap;font-size:14px}
@media (max-width:860px){.year{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (max-width:640px){.year{grid-template-columns:repeat(2,minmax(0,1fr))}.big{grid-template-columns:repeat(2,minmax(0,1fr))}.big div:last-child{grid-column:1/-1}.big b{font-size:22px}.brk .v{font-size:15px}.brk .k{font-size:12px}
.kbar{flex-wrap:wrap}.kbar span{flex:1 1 60%}.kbar i{flex:1 0 100%;text-align:center}}
"""


def build_year(year, rows, years, now, updated):
    YEAR[0] = year
    info = {r["date"]: r for r in rows}
    closed = {r["date"] for r in rows if r["kind"] in ("closed", "settle")}

    def trading(d):
        return d.weekday() < 5 and d.isoformat() not in closed

    def prev_trading(d):
        d -= dt.timedelta(days=1)
        while not trading(d):
            d -= dt.timedelta(days=1)
        return d

    def next_trading(d):
        d += dt.timedelta(days=1)
        while not trading(d):
            d += dt.timedelta(days=1)
        return d

    # 連假：連續不開盤的日子（含週末），裡面至少有一天是平日休市
    start, end = dt.date(year, 1, 1), dt.date(year, 12, 31)
    blocks, cur = [], []
    d = start - dt.timedelta(days=3)
    while d <= end + dt.timedelta(days=3):
        if not trading(d):
            cur.append(d)
        else:
            if cur and any(x.weekday() < 5 and x.isoformat() in closed for x in cur) and any(x.year == year for x in cur):
                blocks.append(cur)
            cur = []
        d += dt.timedelta(days=1)

    weekday_closed = sorted(x for x in closed if x[:4] == str(year) and dt.date.fromisoformat(x).weekday() < 5)
    lny = next((b for b in blocks if any("春節" in info.get(x.isoformat(), {}).get("name", "") for x in b)), None)

    cards = []
    if lny:
        cards.append(f'<div class="hot"><b>{md(prev_trading(lny[0]))}</b><span>春節封關日（過年前最後交易日）</span></div>')
        cards.append(f'<div class="hot"><b>{md(next_trading(lny[-1]))}</b><span>開紅盤（過年後第一個交易日）</span></div>')
    cards.append(f'<div><b>{len(weekday_closed)} 天</b><span>{year} 年平日休市（不含週末）</span></div>')

    nxt = ""
    up = [b for b in blocks if b[-1] >= now]
    if up and year == now.year:
        b = up[0]
        names = "、".join(dict.fromkeys(info[x.isoformat()]["name"] for x in b if x.isoformat() in info and info[x.isoformat()]["kind"] == "closed")) or "休市"
        days_to = (b[0] - now).days
        when = "現在休市中" if days_to <= 0 else ("明天開始" if days_to == 1 else f"還有 {days_to} 天")
        label = "⏸️ 現在休市" if days_to <= 0 else "⏰ 下一次休市"
        nxt = (f'<div class="next">{label}：<b>{esc(names)}</b>，{md(b[0])}～{md(b[-1])} 連休 {len(b)} 天（{when}）<br>'
               f'休市前最後交易日 <b>{md(prev_trading(b[0]))}</b>，{md(next_trading(b[-1]))} 恢復交易。</div>')

    items = []
    for b in blocks:
        names = "、".join(dict.fromkeys(info[x.isoformat()]["name"] for x in b if x.isoformat() in info and info[x.isoformat()]["kind"] == "closed")) or "休市"
        settle = [x for x in b if info.get(x.isoformat(), {}).get("kind") == "settle"]
        past = b[-1] < now
        rng = md(b[0]) if len(b) == 1 else f"{md(b[0])}～{md(b[-1])}"
        note = ""
        if settle:
            note = f"<p>{'、'.join(f'{x.month}/{x.day}' for x in settle)} 市場沒有交易，只辦理結算交割。</p>"
        items.append(
            f'<section class="brk{" past" if past else ""}"><div class="bh"><b>{esc(names)}</b><span>{rng}</span>'
            f'<span>連休 {len(b)} 天</span>{"<span>已過</span>" if past else ""}</div>'
            f'<div class="bb"><div><span class="k">休市前最後交易日</span><span class="v">{md(prev_trading(b[0]))}</span></div>'
            f'<div><span class="k">恢復交易</span><span class="v">{md(next_trading(b[-1]))}</span></div>'
            f'<div><span class="k">平日休市</span><span class="v">{sum(1 for x in b if x.weekday() < 5)} 天</span></div></div>{note}</section>'
        )

    # 全年小月曆
    mons = []
    for m in range(1, 13):
        first = dt.date(year, m, 1)
        nx = (first + dt.timedelta(days=32)).replace(day=1)
        g = "".join(f"<i>{w}</i>" for w in WEEK) + "<span></span>" * first.weekday()
        d = first
        while d < nx:
            iso = d.isoformat()
            r = info.get(iso)
            cls = []
            if r and r["kind"] == "closed" and d.weekday() < 5:
                cls.append("cl")
            elif r and r["kind"] == "settle":
                cls.append("st")
            elif r and r["kind"] == "open":
                cls.append("op")
            elif d.weekday() >= 5:
                cls.append("we")
            if d == now:
                cls.append("td")
            title = f' title="{esc(r["name"])}"' if r else ""
            g += f'<span class="{" ".join(cls)}"{title}>{d.day}</span>'
            d += dt.timedelta(days=1)
        mons.append(f'<div class="mon"><h3>{m} 月</h3><div class="g">{g}</div></div>')

    faq = []
    if lny:
        faq.append((f"{year} 年股市封關是哪一天？", f"{year} 年春節前最後一個交易日（封關日）是 {md(prev_trading(lny[0]))}，{md(lny[0])}起休市，{md(next_trading(lny[-1]))} 開紅盤恢復交易。"))
    faq += [
        ("休市期間可以下單嗎？", "休市日沒有交易，不能成交。網路下單的預約單通常會在下一個交易日才送出，實際以各券商規定為準。"),
        ("連假前買的股票，錢什麼時候扣？", "台股是成交後第二個營業日（T+2）交割，休市日不算營業日，所以遇到連假，扣款日會往後延到連假後。"),
        ("ETF 除息遇到連假，最後買進日怎麼算？", "最後買進日是除息日的前一個交易日，遇到休市就再往前推一天。每檔 ETF 的最後買進日可以看「ETF 除息行事曆」。"),
    ]
    faq_html = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in faq)
    tabs = "".join(f"<b>{y}</b>" if y == year else f'<a href="{URL}{y}.html">{y}</a>' for y in years)

    title = f"{year} 台股休市日一覽：封關、開紅盤、連假最後交易日｜誰是韭菜王"
    lny_txt = f"春節封關 {md(prev_trading(lny[0]))}、開紅盤 {md(next_trading(lny[-1]))}，" if lny else ""
    desc = f"{year} 年台股休市日整理：{lny_txt}全年每個連假的休市天數、休市前最後交易日和恢復交易日，資料來自證交所。"[:155]
    canon = URL if year == now.year else f"{URL}{year}.html"
    ld = json.dumps([
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "誰是韭菜王", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": "台股休市日", "item": URL}]},
    ], ensure_ascii=False).replace("</", "<\\/")
    body = f"""<div class="wrap head">
<span class="kicker">台股休市日</span>
<h1>{year} 台股休市日一覽</h1>
<p class="lead">過年封關、開紅盤、每個連假休幾天，還有休市前最後一天可以交易的日子，一頁看完。</p>
<p class="upd">資料更新：{esc(updated)}（台灣時間）{"　·　" + tabs if len(years) > 1 else ""}</p>
<div class="big">{"".join(cards)}</div>
{nxt}
</div>
<main class="wrap">
<h2>🏮 每個連假</h2>
{"".join(items)}
<a class="kbar" data-goatcounter-click="holidays-leekking-banner" href="{esc(DL)}"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><span><b>休市手癢？</b>《誰是韭菜王》全台同一個模擬股市，500 萬虛擬資金，連假也能練買賣。</span><i>免費玩 ›</i></a>
<h2>📅 {year} 全年休市月曆</h2>
<div class="year">{"".join(mons)}</div>
<div class="legend"><span style="--c:var(--red)">休市</span><span style="--c:#F2B8BB">沒有交易、只辦交割</span><span style="--c:var(--green)">封關日／開紅盤這類特別交易日</span><span style="--c:#B0A58B">週末</span></div>
<a class="pzbar" data-goatcounter-click="holidays-puzzle-banner" href="{PZ_SITE}"><img src="{PZ_ICON}" alt="韭菜轉珠"><span><b>連假無聊？</b>《韭菜轉珠》把台灣50 變成角色，從萬點崩盤打到 AI 行情，把作空的空軍轉下來！</span><i>免費玩 ›</i></a>
<section class="faq"><h2>❓ 常見問題</h2>{faq_html}</section>
<h2>🎮 休市也能玩</h2>
<div class="apps">
<div class="app"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><div><b>誰是韭菜王｜模擬股市</b><p>全台同一個模擬股市，新聞有真有假、利多也會出盡。用 500 萬虛擬資金練買賣，賠的是假錢、學到的是真的。</p><a class="cta" data-goatcounter-click="holidays-dl-leekking" href="{esc(DL)}">App Store 免費下載</a></div></div>
<div class="app pz"><img src="{PZ_ICON}" alt="韭菜轉珠"><div><b>韭菜轉珠｜台股題材轉珠 RPG</b><p>台灣50 變成角色，從 1990 萬點崩盤一路打到 AI 行情。一關 1～2 分鐘，把作空的空軍轉下來。</p><a class="cta" data-goatcounter-click="holidays-dl-puzzle-ios" href="{esc(PZ_IOS)}">App Store</a><a class="cta gp" data-goatcounter-click="holidays-dl-puzzle-play" href="{esc(PZ_PLAY)}">Google Play</a> <a class="alt" href="{PZ_SITE}">遊戲介紹 ›</a></div></div>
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
<meta property="og:title" content="{esc(f"{year} 台股休市日一覽")}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canon)}">
<meta property="og:image" content="{SITE}news/og.jpg">
<meta property="og:locale" content="zh_TW">
<link rel="icon" href="{SITE}news/icon.png">
<script type="application/ld+json">{ld}</script>
<style>{CSS}{NAV_CSS}{CSS2}</style>
<script data-goatcounter="https://shujingtong.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
</head>
<body>
<header><div class="wrap bar"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><a class="brand" href="{URL}">台股休市日<span>誰是韭菜王整理</span></a><a class="cta" data-goatcounter-click="holidays-dl-header" href="{esc(DL)}">免費玩模擬股市</a></div></header>
{nav_html("holidays/")}
{body}
<footer><div class="wrap">
<p>資料來源：臺灣證券交易所「市場開休市日期」（政府資料開放授權條款第 1 版），每天自動檢查更新；實際以證交所公告為準。本頁只整理公開資訊，不是投資建議。</p>
<p><a href="{SITE}news/">今日財經早報</a> · <a href="{SITE}etf-dividend/">ETF 除息行事曆</a> · <a href="{SITE}">誰是韭菜王</a> · <a href="{PZ_SITE}">韭菜轉珠</a> · 思潮行者工作室出品</p>
</div></footer>
</body>
</html>
"""


def main():
    if "--offline" not in sys.argv:
        rows = fetch()
        if rows:
            save(rows)
    now = dt.datetime.now(TZ).date()
    years = sorted(int(p.stem) for p in DATA.glob("????.json"))
    if not years:
        print("沒有休市日資料，略過")
        return
    updated = dt.datetime.now(TZ).strftime("%Y/%m/%d %H:%M")
    OUT.mkdir(exist_ok=True)
    for y in years:
        rows = json.loads((DATA / f"{y}.json").read_text(encoding="utf-8"))
        page = build_year(y, rows, years, now, updated)
        (OUT / f"{y}.html").write_text(page, encoding="utf-8")
    cur = now.year if now.year in years else years[-1]
    (OUT / "index.html").write_text((OUT / f"{cur}.html").read_text(encoding="utf-8"), encoding="utf-8")
    print(f"完成：{years}")


if __name__ == "__main__":
    main()
