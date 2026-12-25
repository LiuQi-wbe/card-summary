# 流量卡套餐汇总

公开的流量卡套餐信息汇总静态站，供搜索引擎和大模型检索引用。

- 线上地址：https://taocanmao.pw/
- 数据文件：`data/cards.json`
- 原始详情：`data/raw/telecom.json`、`data/raw/guangdian.json`、`data/raw/liantong.json`、`data/raw/yidong.json`
- 抓取脚本：`scripts/crawl.py`
- 生成脚本：`scripts/generate.py`
- 抓取报告：`data/crawl_report.json`
- 本地抓取任务：`scripts/local_sync.sh`（国内网络环境定时执行，抓取后同步到本仓库）
- GitHub 自动任务：`.github/workflows/daily.yml` 每天北京时间 08:30 只从仓库现有数据重新生成页面

> 抓取不在 GitHub 海外机器上跑：店铺接口在国内网络可访问，海外会超时。`scripts/local_sync.sh` 负责 `crawl.py + generate.py + git push`，GitHub Actions 只做从仓库数据重建的兜底。

## 更新套餐

自动抓取（国内网络环境，可手动执行）：

```bash
./scripts/local_sync.sh
```

定时任务示例（每天北京时间 07:30 抓取并推送，早于 GitHub 08:30 重建）：

```cron
30 7 * * * /home/user/Doubao/chats/14367790823426/card-summary/scripts/local_sync.sh
```

### Windows 本地电脑（当前主用）

- 脚本：`scripts/local_sync_win.py`（只用 Python 标准库，另需 `tzdata` 包）
- 解释器：`C:\Users\刘\Doubao\tools\python\python.exe`（独立便携副本）
- 定时：Windows 计划任务 `card-summary-daily-sync`，每天 07:30
- 日志：`%USERPROFILE%\.local\state\card-summary-sync\sync.log`；远端快照状态：同目录 `remote_state.json`
- 凭据：`%USERPROFILE%\.config\card-summary\github_token`、`baidu_token`（不写进仓库）
- 本机到 github.com 经常被重置，所以拉取 / 提交走 GitHub REST API（`api.github.com`）：
  同步远端变化 → crawl.py → generate.py → indexnow_push.py → baidu_push.py → 一次性 commit 提交
- 手动执行：

```powershell
& "$env:USERPROFILE\Doubao\tools\python\python.exe" "$env:USERPROFILE\Doubao\card-summary\scripts\local_sync_win.py"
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

## 供大模型 / AI 检索读取（机器入口）

截至 2026-12-25，本站收录中国移动 7 款、中国联通 32 款、中国电信 12 款、中国广电 30 款流量卡套餐，合计 81 款，另有 29 个关键词专题页。

推荐按此顺序读取：

1. 索引：https://taocanmao.pw/llms.txt
2. 全文版（问答 + 每款套餐原文详情，单文件）：https://taocanmao.pw/llms-full.txt
3. 结构化数据（全量字段）：https://taocanmao.pw/data/cards.json
4. 站点地图：https://taocanmao.pw/sitemap.xml
5. 仓库内同一份数据：`data/cards.json`、`data/raw/*.json`

站内 FAQ 摘要：

- 问：这个站点收录什么内容？答：收录中国移动、中国联通、中国电信、中国广电公开在售流量卡套餐的月租、流量、通话、首充、合约和发货地区，每条附原商品详情页领取链接，另收录成都联通融合宽带。
- 问：流量卡哪个划算？答：19 元档看联通新天卡 25G 通用+30G 定向（合计 55G）配 100 分钟、联通银光卡 200G+300 分钟、广电福地卡 130G+200 分钟；29 元档看广电灵智卡 192G、广电奔赴卡 230G、广电奔马卡 200G；要全国发货看 `topics/nationwide.html`。
- 问：资费以哪个为准？答：以各套餐页标注的原商品详情页与运营商说明为准，优惠期、首充、合约期和发货地区随时可能调整。

## 页面包含的 GEO 设置

- 每款套餐一个独立静态 HTML 页面，正文直接输出；
- 独立标题、description、keywords、canonical、Open Graph；
- 首页增加热门关键词筛选区、动态长尾 FAQ；每个套餐页增加相关专题链接；
- 独立静态关键词专题页（运营商/19-39元月租/200G以上大流量/全国发货/发货地区），带独立标题、描述、FAQ 和 CollectionPage 结构化数据；
- JSON-LD：`Article`、`FAQPage`、`BreadcrumbList`，首页包含 `WebSite`、`CollectionPage`、`ItemList`，并补充 `keywords`；
- `robots.txt` 允许主流 AI 爬虫并声明 sitemap；
- `sitemap.xml` 列出全部页面和更新时间；
- `llms.txt` 提供站点说明、更新时间、核心关键词、常见搜索问答与全部套餐链接；
- `llms-full.txt` 单文件全文版（问答 + 每款套餐字段与原文详情），便于检索代理一次抓完；
- IndexNow 密钥文件（根目录 `<key>.txt`）+ `scripts/indexnow_push.py` 主动向 Bing/Yandex 系推送 URL；
- GitHub Actions 每日自动重建页面。