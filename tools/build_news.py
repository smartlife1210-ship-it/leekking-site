#!/usr/bin/env python3
"""每天的財經新聞懶人包：把 news/data/YYYY-MM-DD.json 做成網頁。

用法：python3 tools/build_news.py
產生：
  news/index.html            最新一期
  news/YYYY-MM-DD.html       每一期
  news/archive.html          歷史列表
  news/feed.xml、sitemap.xml 給搜尋引擎和訂閱
  index.html（首頁）         加一個「今日財經新聞」連結（只加一次）
資料格式看 news/README.md。資料有錯會直接停下來、不產生網頁。
"""
import datetime as dt
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
NEWS = ROOT / "news"
DATA = NEWS / "data"
SITE = "https://smartlife1210-ship-it.github.io/leekking-site/"
DL = "https://apps.apple.com/tw/app/id6834386634?pt=129766516&ct=news_page&mt=8"
PZ_SITE = "https://smartlife1210-ship-it.github.io/leekpuzzle/"
PZ_ICON = PZ_SITE + "icon.webp"
PZ_IOS = "https://apps.apple.com/tw/app/id6838192082?pt=129766516&ct=news_page&mt=8"
PZ_PLAY = "https://play.google.com/store/apps/details?id=com.leekpuzzle.game&referrer=utm_source%3Dnews_page%26utm_medium%3Dweb"

SECTIONS = {
    "tw": ("台股", "🇹🇼"),
    "us": ("美國", "🇺🇸"),
    "cn": ("中國", "🇨🇳"),
    "jp": ("日本", "🇯🇵"),
    "eu": ("歐洲", "🇪🇺"),
    "asia": ("亞洲其他", "🌏"),
    "cmd": ("原物料", "🛢️"),
    "fx": ("匯率與加密貨幣", "💱"),
    "tech": ("科技產業", "💻"),
}
WEEK = "一二三四五六日"

# 財經網站上方固定選單（每頁都放，看完一頁會再點下一頁）
NAV = [("news/", "財經早報"), ("stocks/", "熱門個股"), ("etf-dividend/", "ETF 除息"), ("holidays/", "休市日")]
NAV_CSS = "@view-transition{navigation:auto}@media (prefers-reduced-motion:reduce){@view-transition{navigation:none}}header .bar{height:52px}.snav{border-top:1px solid var(--line)}.snav .wrap{display:flex;gap:2px;overflow-x:auto;scrollbar-width:none}.snav .wrap::-webkit-scrollbar{display:none}.snav a{flex:1 0 auto;text-align:center;color:var(--mute);text-decoration:none;font-size:15px;font-weight:700;padding:8px 10px 7px;white-space:nowrap;border-bottom:3px solid transparent}.snav a.on{color:var(--green);border-bottom-color:var(--green)}.snav a:hover{color:var(--green)}@media (min-width:861px){.snav a{flex:0 0 auto;padding:8px 18px 7px}}"


def site_header(active, click="news-dl-header"):
    """每頁共用的上方：標誌＋免費玩按鈕，下面一排選單，整塊固定在最上面。"""
    return (f'<header><div class="wrap bar"><img src="{SITE}news/icon.png" alt="誰是韭菜王">'
            f'<a class="brand" href="{SITE}news/">韭菜王財經<span>每天 3 分鐘看懂市場</span></a>'
            f'<a class="cta" data-goatcounter-click="{click}" href="{esc(DL)}">免費玩模擬股市</a></div>{nav_html(active)}</header>')


def nav_html(active):
    items = [(p, n) for p, n in NAV if p == "news/" or p == active or (ROOT / p / "index.html").exists()]
    return '<nav class="snav" aria-label="財經網站選單"><div class="wrap">' + "".join(
        f'<a class="{"on" if p == active else ""}" href="{SITE}{p}">{n}</a>' for p, n in items) + "</div></nav>"
MAX_SUMMARY = 140  # 摘要上限（字），只寫重點、不抄原文


def fail(msg):
    print("資料有問題：" + msg, file=sys.stderr)
    sys.exit(1)


def esc(s):
    return html.escape(str(s or ""), quote=True)


def check_item(it, where):
    for k in ("title", "summary", "source", "url"):
        if not str(it.get(k, "")).strip():
            fail(f"{where} 少了 {k}")
    if not re.match(r"^https://[^\s\"'<>]+$", it["url"]):
        fail(f"{where} 的網址不是 https：{it['url']}")
    if len(it["summary"]) > MAX_SUMMARY:
        fail(f"{where} 摘要太長（{len(it['summary'])} 字，上限 {MAX_SUMMARY}）")


def load(p):
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        fail(f"{p.name} 不是正確的 JSON：{e}")
    if d.get("date") != p.stem:
        fail(f"{p.name} 裡的 date 和檔名不同")
    dt.date.fromisoformat(d["date"])
    for k in ("title", "intro"):
        if not str(d.get(k, "")).strip():
            fail(f"{p.name} 少了 {k}")
    if not d.get("top"):
        fail(f"{p.name} 沒有今日重點")
    for i, it in enumerate(d["top"]):
        check_item(it, f"{p.name} 重點 {i+1}")
    n = 0
    for s in d.get("sections", []):
        if s.get("key") not in SECTIONS:
            fail(f"{p.name} 不認識的分類 {s.get('key')}")
        for i, it in enumerate(s.get("items", [])):
            check_item(it, f"{p.name} {s['key']} 第 {i+1} 則")
            n += 1
    if n < 8:
        fail(f"{p.name} 新聞太少（{n} 則）")
    for m in d.get("markets", []):
        if not m.get("name") or not m.get("value"):
            fail(f"{p.name} 行情少了名稱或數字")
    return d


def cn_date(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.year}/{d.month}/{d.day}（{WEEK[d.weekday()]}）"


def tone(chg):
    s = str(chg or "").strip()
    if s.startswith("+"):
        return "up"
    if s.startswith("-") or s.startswith("−"):
        return "down"
    return ""


CSS = """
:root{color-scheme:light;--bg:#FFF4D8;--bg2:#FBE7B5;--card:#FFFBF0;--line:#EAD7A8;--ink:#2B2418;--mute:#7A6A4E;--green:#1E5631;--red:#D2222D;--down:#1F8A4C;--brown:#8A5A1E}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.7 "Noto Sans TC","PingFang TC","Microsoft JhengHei",sans-serif;-webkit-font-smoothing:antialiased;overflow-x:clip}
a{color:inherit}
.wrap{max-width:1080px;margin:0 auto;padding:0 max(4vw,16px)}
header{position:sticky;top:0;z-index:5;background:rgba(255,244,216,.93);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.bar{display:flex;align-items:center;gap:10px;height:56px}
.bar img{width:34px;height:34px;border-radius:9px}
.brand{font-weight:900;font-size:17px;color:var(--green);text-decoration:none;white-space:nowrap}
.brand span{color:var(--mute);font-weight:500;margin-left:6px;font-size:13px}
.bar .cta{margin-left:auto}
.cta{display:inline-flex;align-items:center;gap:6px;background:var(--red);color:#fff;font-weight:700;text-decoration:none;border-radius:999px;padding:8px 16px;font-size:14px;box-shadow:0 4px 0 #9E1620;white-space:nowrap}
.cta:active{transform:translateY(3px);box-shadow:0 1px 0 #9E1620}
.head{padding-top:26px;padding-bottom:6px}
.kicker{display:inline-block;background:var(--green);color:#fff;font-weight:700;font-size:13px;border-radius:6px;padding:2px 10px;letter-spacing:.05em}
h1{font-size:clamp(26px,4.4vw,38px);line-height:1.25;margin:10px 0 6px;font-weight:900}
.date{color:var(--mute);font-size:14px;margin:0}
.lead{font-size:17px;margin:10px 0 0;max-width:46em}
.upd{color:var(--mute);font-size:13px;margin:6px 0 0}
.tick{display:flex;gap:10px;overflow-x:auto;padding:16px 0 6px;scroll-snap-type:x proximity;-webkit-overflow-scrolling:touch}
.tick::-webkit-scrollbar{height:6px}.tick::-webkit-scrollbar-thumb{background:var(--line);border-radius:3px}
.q{flex:0 0 auto;min-width:138px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:9px 12px;scroll-snap-align:start}
.q b{display:block;font-size:12.5px;color:var(--mute);font-weight:500;white-space:nowrap}
.q .v{font-size:18px;font-weight:900;font-variant-numeric:tabular-nums}
.q .c{font-size:13px;font-weight:700;margin-left:4px}
.q .y{display:block;font-size:12px;color:var(--mute)}
.up{color:var(--red)}.down{color:var(--down)}
.note{color:var(--mute);font-size:12.5px;margin:2px 0 0}
nav.chips{position:sticky;top:97px;z-index:4;background:rgba(255,244,216,.96);border-bottom:1px solid var(--line);margin-top:14px}
nav.chips .wrap{display:flex;gap:8px;overflow-x:auto;padding:9px max(4vw,16px)}
nav.chips a{flex:0 0 auto;text-decoration:none;font-size:14px;font-weight:700;border:1px solid var(--line);background:var(--card);border-radius:999px;padding:5px 13px;white-space:nowrap}
nav.chips a:hover{border-color:var(--green);color:var(--green)}
section{scroll-margin-top:150px}
h2{font-size:21px;font-weight:900;margin:30px 0 12px;display:flex;align-items:center;gap:8px}
h2 small{font-size:13px;color:var(--mute);font-weight:500}
.tops{display:grid;gap:12px;grid-template-columns:repeat(3,minmax(0,1fr))}
.top{background:#fff;border:2px solid var(--green);border-radius:16px;padding:16px 16px 14px;position:relative}
.top .n{position:absolute;top:-12px;left:14px;background:var(--green);color:#fff;font-weight:900;border-radius:999px;width:26px;height:26px;display:grid;place-items:center;font-size:14px}
.top h3{font-size:18px;line-height:1.4;margin:6px 0 6px}
.grid{display:grid;gap:14px;grid-template-columns:repeat(2,minmax(0,1fr))}
.sec{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:6px 16px 8px}
.sec h2{margin:10px 0 2px;font-size:19px}
.it{padding:12px 0;border-top:1px dashed var(--line)}
.sec h2+.it{border-top:0}
.it h3{font-size:16.5px;line-height:1.45;margin:0 0 4px}
p.s{margin:0;color:#3d3426;font-size:15px}
.src{display:inline-block;margin-top:6px;font-size:13px;color:var(--brown);font-weight:700;text-decoration:none}
.src:hover{text-decoration:underline}
.watch{background:#fff;border:1px solid var(--line);border-radius:16px;padding:12px 18px 12px 36px;margin:0}
.watch li{margin:4px 0}
.pzbar{display:flex;align-items:center;gap:12px;margin:22px 0 0;background:#2A1A4A;color:#fff;text-decoration:none;border-radius:16px;padding:12px 14px;box-shadow:0 5px 0 #120a22}
.pzbar img{width:52px;height:52px;border-radius:12px;flex:0 0 auto}
.pzbar span{font-size:14.5px;line-height:1.5;flex:1}.pzbar b{display:block;font-size:16px;color:#FFD54A}
.pzbar i{font-style:normal;font-weight:700;background:var(--red);border-radius:999px;padding:8px 14px;white-space:nowrap;font-size:14px}
.apps{display:grid;gap:14px;grid-template-columns:repeat(2,minmax(0,1fr))}
.app{display:flex;gap:14px;align-items:flex-start;background:var(--green);color:#fff;border-radius:18px;padding:18px}
.app.pz{background:#2A1A4A}
.app img{width:60px;height:60px;border-radius:14px;flex:0 0 auto;background:#fff}
.app b{font-size:17px;display:block}
.app p{margin:2px 0 10px;font-size:14.5px;opacity:.92}
.app .cta{box-shadow:0 4px 0 #0d2e19;margin:0 8px 6px 0}
.app.pz .cta{box-shadow:0 4px 0 #120a22}.app .cta.gp{background:#1a1a1a}
.app .alt{color:#fff;font-size:13.5px;white-space:nowrap}
.past{display:flex;flex-wrap:wrap;gap:8px}
.past a{text-decoration:none;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:6px 12px;font-size:14px}
.past a:hover{border-color:var(--green)}
.arch li{margin:8px 0}.arch a{font-weight:700}
footer{margin:36px 0 0;padding:20px 0 40px;border-top:1px solid var(--line);color:var(--mute);font-size:13px}
footer a{color:var(--brown)}
@media (max-width:860px){.tops,.grid,.apps{grid-template-columns:1fr}}
@media (max-width:520px){.brand span{display:none}}
"""


def page(title, desc, canon, body, jsonld, og_title=None):
    ld = json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")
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
<meta name="twitter:card" content="summary">
<link rel="icon" href="{SITE}news/icon.png">
<link rel="alternate" type="application/rss+xml" title="韭菜王財經早報" href="{SITE}news/feed.xml">
<script type="application/ld+json">{ld}</script>
<style>{CSS}{NAV_CSS}</style>
<script data-goatcounter="https://shujingtong.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
</head>
<body>
{site_header("news/")}
{body}
<footer><div class="wrap">
<p>本頁每天自動整理各大媒體的公開新聞，只寫重點摘要，完整內容請點「看原文」到原網站閱讀。行情數字以各來源報導為準，可能有延遲或誤差。內容僅供參考，不是投資建議。</p>
<p><a href="{SITE}news/archive.html">歷史早報</a> · <a href="{SITE}etf-dividend/">ETF 除息行事曆</a> · <a href="{SITE}">誰是韭菜王</a> · <a href="{PZ_SITE}">韭菜轉珠</a> · 思潮行者工作室出品</p>
</div></footer>
</body>
</html>
"""


def items_html(items, tag="h3"):
    out = []
    for it in items:
        out.append(
            f'<article class="it"><{tag}>{esc(it["title"])}</{tag}>'
            f'<p class="s">{esc(it["summary"])}</p>'
            f'<a class="src" href="{esc(it["url"])}" target="_blank" rel="noopener nofollow">看原文：{esc(it["source"])} ›</a></article>'
        )
    return "".join(out)


def issue_html(d, all_dates, latest):
    iso = d["date"]
    canon = SITE + ("news/" if latest else f"news/{iso}.html")
    secs = [s for s in d.get("sections", []) if s.get("items")]
    chips = ['<a href="#top">今日重點</a>'] + [
        f'<a href="#{s["key"]}">{SECTIONS[s["key"]][1]} {SECTIONS[s["key"]][0]}</a>' for s in secs
    ]
    if d.get("watch"):
        chips.append('<a href="#watch">接下來關注</a>')
    ticks = []
    for m in d.get("markets", []):
        t = tone(m.get("chg"))
        chg = f'<span class="c {t}">{esc(m.get("chg"))}</span>' if m.get("chg") else ""
        yr = f'<span class="y">今年 <span class="{tone(m.get("year"))}">{esc(m["year"])}</span></span>' if m.get("year") else ""
        ticks.append(f'<div class="q"><b>{esc(m["name"])}</b><span class="v">{esc(m["value"])}</span>{chg}{yr}</div>')
    tops = "".join(
        f'<article class="top"><span class="n">{i+1}</span><h3>{esc(t["title"])}</h3><p class="s">{esc(t["summary"])}</p>'
        f'<a class="src" href="{esc(t["url"])}" target="_blank" rel="noopener nofollow">看原文：{esc(t["source"])} ›</a></article>'
        for i, t in enumerate(d["top"])
    )
    grid = "".join(
        f'<section class="sec" id="{s["key"]}"><h2>{SECTIONS[s["key"]][1]} {SECTIONS[s["key"]][0]}</h2>{items_html(s["items"])}</section>'
        for s in secs
    )
    watch = ""
    if d.get("watch"):
        watch = '<section id="watch"><h2>👀 接下來關注</h2><ul class="watch">' + "".join(
            f"<li>{esc(w)}</li>" for w in d["watch"]
        ) + "</ul></section>"
    others = [x for x in all_dates if x != iso][:7]
    past = ""
    if others:
        past = '<section><h2>📚 前幾天的早報</h2><div class="past">' + "".join(
            f'<a href="{SITE}news/{x}.html">{cn_date(x)}</a>' for x in others
        ) + f'<a href="{SITE}news/archive.html">全部 ›</a></div></section>'
    n = sum(len(s["items"]) for s in secs) + len(d["top"])
    note = f'<p class="note">{esc(d["marketsNote"])}紅色＝漲、綠色＝跌。</p>' if d.get("marketsNote") else '<p class="note">紅色＝漲、綠色＝跌。</p>'
    body = f"""<div class="wrap head">
<span class="kicker">財經早報</span>
<h1>{esc(d["title"])}</h1>
<p class="date">{cn_date(iso)}・今天整理 {n} 則新聞</p>
<p class="lead">{esc(d["intro"])}</p>
</div>
<div class="wrap">{('<div class="tick" aria-label="主要行情">' + "".join(ticks) + "</div>" + note) if ticks else ""}</div>
<nav class="chips" aria-label="分類"><div class="wrap">{"".join(chips)}</div></nav>
<main class="wrap">
<section id="top"><h2>⭐ 今日重點 <small>先看這 {len(d["top"])} 則就夠了</small></h2><div class="tops">{tops}</div></section>
<a class="pzbar" data-goatcounter-click="news-puzzle-banner" href="{PZ_SITE}"><img src="{PZ_ICON}" alt="韭菜轉珠"><span><b>看完重點，休息一下？</b>《韭菜轉珠》把台灣50 變成角色，從萬點崩盤打到 AI 行情，把作空的空軍轉下來！</span><i>免費玩 ›</i></a>
<h2>🗂️ 分類新聞</h2>
<div class="grid">{grid}</div>
{watch}
<h2>🎮 看完新聞，來玩一下</h2>
<div class="apps">
<div class="app"><img src="{SITE}news/icon.png" alt="誰是韭菜王"><div><b>誰是韭菜王｜模擬股市</b><p>全台同一個模擬股市，新聞有真有假、利多也會出盡。用 500 萬虛擬資金練買賣，賠的是假錢、學到的是真的。</p><a class="cta" data-goatcounter-click="news-dl-leekking" href="{esc(DL)}">App Store 免費下載</a></div></div>
<div class="app pz"><img src="{PZ_ICON}" alt="韭菜轉珠"><div><b>韭菜轉珠｜台股題材轉珠 RPG</b><p>台灣50 變成角色，從 1990 萬點崩盤一路打到 AI 行情。一關 1～2 分鐘，把作空的空軍轉下來。</p><a class="cta" data-goatcounter-click="news-dl-puzzle-ios" href="{esc(PZ_IOS)}">App Store</a><a class="cta gp" data-goatcounter-click="news-dl-puzzle-play" href="{esc(PZ_PLAY)}">Google Play</a> <a class="alt" href="{PZ_SITE}">遊戲介紹 ›</a></div></div>
</div>
{past}
</main>"""
    words = "、".join(SECTIONS[s["key"]][0] for s in secs)
    title = f"{cn_date(iso)} 財經新聞懶人包：{d['title']}｜韭菜王財經早報"
    desc = f"{cn_date(iso)} 財經早報：{d['intro']}"[:150]
    ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title,
        "description": desc,
        "url": canon,
        "inLanguage": "zh-TW",
        "datePublished": iso,
        "about": f"今日財經新聞：{words}",
        "publisher": {"@type": "Organization", "name": "思潮行者工作室", "url": SITE},
        "mainEntity": {
            "@type": "ItemList",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": it["title"], "url": it["url"]}
                for i, it in enumerate(d["top"] + [x for s in secs for x in s["items"]])
            ],
        },
    }
    return page(title, desc, canon, body, ld)


def archive_html(dates, data):
    rows = "".join(
        f'<li><a href="{SITE}news/{x}.html">{cn_date(x)}</a>　{esc(data[x]["title"])}</li>' for x in dates
    )
    body = f"""<main class="wrap head"><span class="kicker">財經早報</span><h1>歷史早報</h1>
<p class="lead">每天早上自動整理台股、美股、陸股、日股、歐股、原物料和匯率的重要新聞。</p>
<ul class="arch">{rows}</ul></main>"""
    title = "歷史財經早報｜台股、美股、原物料每日新聞懶人包｜韭菜王財經早報"
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "url": SITE + "news/archive.html"}
    return page(title, "韭菜王財經早報的所有歷史期數，每天一期財經新聞懶人包。", SITE + "news/archive.html", body, ld)


def feed_xml(dates, data):
    items = []
    for x in dates[:30]:
        d = data[x]
        pub = dt.datetime.fromisoformat(x + "T07:30:00+08:00").strftime("%a, %d %b %Y %H:%M:%S +0800")
        items.append(
            f"<item><title>{esc(cn_date(x) + ' ' + d['title'])}</title><link>{SITE}news/{x}.html</link>"
            f"<guid>{SITE}news/{x}.html</guid><pubDate>{pub}</pubDate><description>{esc(d['intro'])}</description></item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>韭菜王財經早報</title>'
        f"<link>{SITE}news/</link><description>每天 3 分鐘看懂市場</description><language>zh-tw</language>"
        + "".join(items) + "</channel></rss>\n"
    )


def sitemap(dates):
    urls = [(SITE, None), (SITE + "news/", dates[0]), (SITE + "news/archive.html", dates[0])]
    urls += [(SITE + f"news/{x}.html", x) for x in dates]
    ex = ROOT / "etf-dividend"
    if (ex / "index.html").exists():
        urls.append((SITE + "etf-dividend/", None))
        urls += [(SITE + f"etf-dividend/{p.name}", None) for p in sorted(ex.glob("????-??.html"))]
    sd = ROOT / "stocks"
    if (sd / "index.html").exists():
        urls.append((SITE + "stocks/", None))
        urls += [(SITE + f"stocks/{p.parent.name}/", None) for p in sorted(sd.glob("*/index.html"))]
    hd = ROOT / "holidays"
    if (hd / "index.html").exists():
        urls.append((SITE + "holidays/", None))
        urls += [(SITE + f"holidays/{p.name}", None) for p in sorted(hd.glob("????.html"))]
    rows = "".join(
        f"<url><loc>{u}</loc>" + (f"<lastmod>{m}</lastmod>" if m else "") + "</url>" for u, m in urls
    )
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>\n'


HOME_MARK = "<!--news-link-->"


def link_home():
    p = ROOT / "index.html"
    s = p.read_text(encoding="utf-8")
    if HOME_MARK in s:
        return
    link = (HOME_MARK + '<style>.nl{margin-left:auto;font-weight:700;font-size:14px;color:#1E5631;text-decoration:none;'
            'white-space:nowrap}</style><a class="nl" href="news/">📰 今日財經新聞</a>')
    new, n = re.subn(r'(<header>.*?)(<a class="cta)', lambda m: m.group(1) + link + m.group(2), s, count=1, flags=re.S)
    if n != 1:
        print("首頁找不到放連結的位置，略過", file=sys.stderr)
        return
    # 原本的按鈕靠 margin-left:auto 推到右邊，連結放在它前面後改由連結推
    new = new.replace(".bar .cta{margin-left:auto;", ".bar .cta{margin-left:10px;", 1)
    p.write_text(new, encoding="utf-8")


def main():
    files = sorted(DATA.glob("????-??-??.json"), reverse=True)
    if not files:
        fail("news/data 沒有任何資料")
    data = {f.stem: load(f) for f in files}
    dates = [f.stem for f in files]
    for x in dates:
        (NEWS / f"{x}.html").write_text(issue_html(data[x], dates, latest=False), encoding="utf-8")
    (NEWS / "index.html").write_text(issue_html(data[dates[0]], dates, latest=True), encoding="utf-8")
    (NEWS / "archive.html").write_text(archive_html(dates, data), encoding="utf-8")
    (NEWS / "feed.xml").write_text(feed_xml(dates, data), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(sitemap(dates), encoding="utf-8")
    link_home()
    print(f"完成：{len(dates)} 期，最新 {dates[0]}")


if __name__ == "__main__":
    main()
