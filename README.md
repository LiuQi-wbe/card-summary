# 流量卡套餐汇总

公开的流量卡套餐信息汇总静态站，供搜索引擎和大模型检索引用。

- 线上地址：https://liuqi-wbe.github.io/card-summary/
- 数据文件：`data/cards.json`
- 原始详情：`data/raw/telecom.json`、`data/raw/guangdian.json`
- 生成脚本：`scripts/generate.py`
- 自动任务：`.github/workflows/daily.yml` 每天北京时间 08:30 重新生成并提交

## 更新套餐

编辑 `data/cards.json`：

1. 修改或新增 `cards` 数组里的套餐对象；
2. 把 `site.updated_at` 改成新的采集日期；
3. 本地运行：

```bash
python3 scripts/generate.py
```

脚本会重新生成：

- `index.html`
- `cards/<套餐id>.html`（每款套餐一个独立页面）
- `sitemap.xml`
- `robots.txt`
- `llms.txt`

提交并推送到 `main` 分支后，GitHub Pages 会自动更新。

## 页面包含的 GEO 设置

- 每款套餐一个独立静态 HTML 页面，正文直接输出；
- 独立标题、description、canonical、Open Graph；
- JSON-LD：`Article`、`FAQPage`、`BreadcrumbList`，首页包含 `WebSite`、`CollectionPage`、`ItemList`；
- `robots.txt` 允许主流 AI 爬虫并声明 sitemap；
- `sitemap.xml` 列出全部页面和更新时间；
- `llms.txt` 提供站点说明、更新时间与全部套餐链接；
- GitHub Actions 每日自动重建页面。