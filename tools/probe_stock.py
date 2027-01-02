"""暫時用：抓幾個證交所資料的樣本，看格式。"""
import pathlib, time, urllib.request
OUT = pathlib.Path("_debug"); OUT.mkdir(exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0"}
URLS = {
 "stock_day": "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date=20261201&stockNo=2330&response=json",
 "t86": "https://www.twse.com.tw/rwd/zh/fund/T86?date=20261231&selectType=ALL&response=json",
 "margin": "https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date=20261231&selectType=ALL&response=json",
 "twt49u": "https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20260101&endDate=20261231&response=json",
 "oa_t86": "https://openapi.twse.com.tw/v1/fund/T86_ALL",
 "oa_margin": "https://openapi.twse.com.tw/v1/exchangeReport/MI_MARGN",
 "oa_bwibbu": "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
}
for k, u in URLS.items():
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r:
            (OUT / f"{k}.txt").write_bytes(r.read()[:60000])
        print(k, "ok")
    except Exception as e:
        print(k, "fail", e)
    time.sleep(3)
