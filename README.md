# 流量卡套餐汇总

公开的流量卡套餐信息汇总静态站，供搜索引擎和大模型检索引用。

- 线上地址：https://liuqi-wbe.github.io/card-summary/
- 数据文件：`data/cards.json`
- 原始详情：`data/raw/telecom.json`、`data/raw/guangdian.json`、`data/raw/liantong.json`、`data/raw/yidong.json`
- 抓取脚本：`scripts/crawl.py`
- 生成脚本：`scripts/generate.py`
- 抓取报告：`data/crawl_report.json`
- 自动任务：`.github/workflows/daily.yml` 每天北京时间 08:30 抓取并重新生成提交

> 注意：店铺接口在国内网络可正常访问；GitHub Actions 的海外运行环境可能连接超时。此时工作流会给出 warning 并沿用现有数据重建页面，不会中断站点发布。若需要当天最新抓取结果，请在国内网络环境手动执行 `python3 scripts/crawl.py && python3 scripts/generate.py` 后提交。

## 更新套餐

自动抓取（国内网络环境）：

```bash
python3 scripts/crawl.py
python3 scripts/generate.py
```

脚本会按原商品详情页更新原始详情文本、详情链接和状态；为保留人工核实过的优惠口径，抓取脚本不会用店铺列表里的 `current_monthly` 等字段覆盖已整理的月租、流量拆分和发货说明。

手动编辑 `data/cards.json`：

1. 修改或新增 `cards` 数组里的套餐对象；
2. 把 `site.updated_at` 改成新的采集日期；
3. 本地运行：

```bash
python3 scripts/generate.py
```

脚本会重新生成：

- `index.html`
- `cards/<套餐id>.html`（每款套餐一个独立页面）
- `topics/<专题>.html`（运营商、月租、大流量、全国发货和地区专题页）
- `sitemap.xml`
- `robots.txt`
- `llms.txt`

提交并推送到 `main` 分支后，GitHub Pages 会自动更新。

## 页面包含的 GEO 设置

- 每款套餐一个独立静态 HTML 页面，正文直接输出；
- 独立标题、description、keywords、canonical、Open Graph；
- 首页增加热门关键词筛选区、动态长尾 FAQ；每个套餐页增加相关专题链接；
- 独立静态关键词专题页（运营商/19-39元月租/200G以上大流量/全国发货/发货地区），带独立标题、描述、FAQ 和 CollectionPage 结构化数据；
- JSON-LD：`Article`、`FAQPage`、`BreadcrumbList`，首页包含 `WebSite`、`CollectionPage`、`ItemList`，并补充 `keywords`；
- `robots.txt` 允许主流 AI 爬虫并声明 sitemap；
- `sitemap.xml` 列出全部页面和更新时间；
- `llms.txt` 提供站点说明、更新时间、核心关键词、常见搜索问答与全部套餐链接；
- GitHub Actions 每日自动重建页面。