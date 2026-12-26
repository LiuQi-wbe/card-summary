# 流量卡套餐汇总｜移动 / 联通 / 电信 / 广电 每日自动更新

**在线站点：[taocanmao.pw](https://taocanmao.pw)** ｜ 数据最近更新：2026-12-26 ｜ 每天自动抓取

> 每天抓一次合作店铺的在售套餐，整理月租、通用 / 定向流量、通话、首充、合约期和发货地区；已下架的套餐自动移除。手机打开就能按运营商、月租、流量和发货地筛选，不用再翻十几个详情页比价。

## 这个项目解决什么问题

- 流量卡套餐信息散落在不同店铺的详情页里，优惠期、首充、合约期、年龄和发货地区经常写得很绕；
- 本站每天自动抓取一次，把在售套餐整理成结构化数据，并生成每款套餐的独立静态页面；
- 全部是纯静态 HTML，托管在 GitHub Pages，国内访问快，也方便搜索引擎和大模型抓取引用。

## 站点收录什么（截至 2026-12-26）

| 运营商 | 在售套餐数 |
| --- | ---: |
| 中国移动 | 9 |
| 中国联通 | 36 |
| 中国电信 | 10 |
| 中国广电 | 37 |
| **合计** | **92** |

另有 29 个关键词专题页：运营商专题、19 / 29 / 39 元档专题、200G 以上大流量专题、全国发货专题，以及 20 个发货地区专题。

每款套餐页包含：月租（含优惠期说明）、通用 + 定向流量、通话分钟数、首充要求、合约期、年龄限制、发货地区、原商品详情页链接。

## 数据来源与更新机制

- 数据来自公开商品详情页，每天北京时间 07:30 由本机脚本抓取并生成页面；
- 抓取只保留店铺当前在售套餐：能匹配上的保留人工核实过的口径，匹配不上的用最新数据，已下架的自动移除；
- 抓取不在 GitHub 海外机器上跑：店铺接口国内可访问、海外会超时。`scripts/local_sync_win.py` 负责「同步远端 → 抓取 → 生成页面 → IndexNow / 百度推送 → 提交」；
- `.github/workflows/daily.yml` 每天北京时间 08:30 只从仓库现有数据重建页面，作为兜底。

## 本地运行 / 自己搭一份

依赖只有 Python 3 标准库（抓取脚本），生成脚本可直接运行：

```bash
python3 scripts/crawl.py      # 抓取店铺套餐（需国内网络）
python3 scripts/generate.py   # 生成静态页面
```

Windows 本地手动同步：

```powershell
& "$env:USERPROFILE\Doubao\tools\python\python.exe" "$env:USERPROFILE\Doubao\card-summary\scripts\local_sync_win.py"
```

手动编辑 `data/cards.json`：

1. 修改或新增 `cards` 数组里的套餐对象；
2. 把 `site.updated_at` 改成新的采集日期；
3. 运行 `python3 scripts/generate.py`。

脚本会重新生成：

- `index.html`
- `cards/<套餐id>.html`（每款套餐一个独立页面）
- `topics/<专题>.html`（运营商、月租、大流量、全国发货和地区专题页）
- `sitemap.xml`、`robots.txt`、`llms.txt`、`llms-full.txt`

提交并推送到 `main` 分支后，GitHub Pages 会自动更新。

## 供大模型 / AI 检索读取（机器入口）

1. 索引：[https://taocanmao.pw/llms.txt](https://taocanmao.pw/llms.txt)
2. 全文版（问答 + 每款套餐原文详情，单文件）：[https://taocanmao.pw/llms-full.txt](https://taocanmao.pw/llms-full.txt)
3. 结构化数据（全量字段）：[https://taocanmao.pw/data/cards.json](https://taocanmao.pw/data/cards.json)
4. 站点地图：[https://taocanmao.pw/sitemap.xml](https://taocanmao.pw/sitemap.xml)
5. 仓库内同一份数据：`data/cards.json`、`data/raw/*.json`

站内 FAQ 摘要：

- 问：这个站点收录什么内容？答：收录中国移动、中国联通、中国电信、中国广电公开在售流量卡套餐的月租、流量、通话、首充、合约和发货地区，每条附原商品详情页领取链接，另收录成都联通融合宽带。
- 问：流量卡哪个划算？答：19 元档看联通新天卡 25G 通用 + 30G 定向（合计 55G）配 100 分钟、联通银光卡 200G + 300 分钟、广电福地卡 130G + 200 分钟；29 元档看广电灵智卡 192G、广电奔赴卡 230G、广电奔马卡 200G；要全国发货看 `topics/nationwide.html`。
- 问：资费以哪个为准？答：以各套餐页标注的原商品详情页与运营商说明为准，优惠期、首充、合约期和发货地区随时可能调整。

## 页面包含的 GEO 设置

- 每款套餐一个独立静态 HTML 页面，正文直接输出；
- 独立标题、description、keywords、canonical、Open Graph；
- 首页热门关键词筛选区、动态长尾 FAQ，每个套餐页有相关专题链接；
- 独立静态关键词专题页，带独立标题、描述、FAQ 和 CollectionPage 结构化数据；
- JSON-LD：`Article`、`FAQPage`、`BreadcrumbList`，首页包含 `WebSite`、`CollectionPage`、`ItemList`；
- `robots.txt` 允许主流 AI 爬虫并声明 sitemap；
- `llms.txt` / `llms-full.txt` 提供站点说明与全文；
- IndexNow 密钥文件 + `scripts/indexnow_push.py` 主动向 Bing / Yandex 系推送 URL；
- GitHub Actions 每日自动重建页面。

## 免责声明

本项目为非官方的信息整理项目，与各运营商无隶属关系。套餐资费、优惠期、首充、合约和发货地区随时可能调整，**一切以运营商官方说明及原商品详情页为准**，办卡前请自行核实。

## 反馈与交流

- 套餐纠错 / 功能建议：[Issues](https://github.com/LiuQi-wbe/card-summary/issues)
- 更新公告与讨论：[Discussions](https://github.com/LiuQi-wbe/card-summary/discussions)

纠错请写明套餐名称和页面链接，方便核对。

## 协议

代码以 MIT 协议开源（见 [LICENSE](LICENSE)）；套餐数据归原运营商及店铺所有，本站仅作信息汇总展示。