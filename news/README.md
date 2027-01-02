# 韭菜王財經早報（news/）

每天台灣時間早上自動產生一期。流程：
1. 把今天的新聞寫成 `news/data/YYYY-MM-DD.json`（檔名＝台灣日期）。
2. 執行 `python3 tools/build_news.py`，會產生 news/index.html、news/日期.html、news/archive.html、news/feed.xml、sitemap.xml，並在首頁加「今日財經新聞」連結（只加一次）。資料有錯會停下來，不產生網頁。
3. 只 commit `news/` 和 `sitemap.xml`（第一次還有 `index.html`、`tools/build_news.py`），推到 main，GitHub Pages 約 1 分鐘上線。

## JSON 格式
- date：台灣日期 YYYY-MM-DD（要跟檔名一樣）
- title：這期標題（用 2～3 件最大的事組成，30 字內）
- intro：一兩句導言（例如休市、假日說明）
- markets：行情（name、value、chg 當日漲跌幅如 "+0.75%"、year 今年以來漲跌幅，可空白）。數字一定要從當天新聞或行情頁查到，查不到就不要放那一項。
- marketsNote：收盤日期說明
- top：今日重點 3 則
- sections：分類，key 只能用 tw 台股、us 美國、cn 中國、jp 日本、eu 歐洲、asia 亞洲其他、cmd 原物料、fx 匯率與加密貨幣、tech 科技產業；每類 2～4 則
- watch：接下來關注（3～6 行）

每則新聞：title（自己的話寫的標題）、summary（自己的話寫的摘要，140 字內，2～3 句）、source（媒體名稱）、url（原文網址，https）。

## 規則
- 只寫摘要、用自己的話，不可以整段照抄原文，也不要引號引用原句。
- 網址一定要是真的搜尋結果出現過的文章網址，不能自己編。
- 不寫投資建議、不報明牌；政治新聞只寫事實、不評論。
- 和前一天重複的新聞不要再放，除非有新進展。
