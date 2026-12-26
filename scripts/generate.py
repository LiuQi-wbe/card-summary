#!/usr/bin/env python3
"""Generate the static card-summary site for GitHub Pages.

Reads:
  data/cards.json
  data/raw/telecom.json
  data/raw/guangdian.json
  data/raw/liantong.json
  data/raw/yidong.json

Writes:
  index.html
  cards/<id>.html
  robots.txt
  sitemap.xml
  llms.txt
  .nojekyll
"""

from __future__ import annotations

import html
import json
import re
import xml.sax.saxutils as saxutils
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CARDS_DIR = ROOT / "cards"
OPERATORS = ["中国移动", "中国联通", "中国电信", "中国广电"]
# IndexNow 校验密钥：站点根目录需存在同名文件（内容即此串），用于向 Bing/Yandex 等主动推送 URL
INDEXNOW_KEY = "9f3c1a7d5e2b48c6a0d94f1e7b3c2d58"
OPERATOR_META = {
    "中国移动": {"class": "yidong", "anchor": "yidong", "slug": "yidong"},
    "中国联通": {"class": "liantong", "anchor": "liantong", "slug": "liantong"},
    "中国电信": {"class": "telecom", "anchor": "telecom", "slug": "telecom"},
    "中国广电": {"class": "guangdian", "anchor": "guangdian", "slug": "guangdian"},
}
PROVINCE_SLUGS = {
    "北京": "beijing", "上海": "shanghai", "天津": "tianjin", "重庆": "chongqing",
    "广东": "guangdong", "四川": "sichuan", "湖北": "hubei", "山东": "shandong",
    "河北": "hebei", "陕西": "shaanxi", "福建": "fujian", "浙江": "zhejiang",
    "广西": "guangxi", "安徽": "anhui", "江苏": "jiangsu", "河南": "henan",
    "湖南": "hunan", "江西": "jiangxi", "山西": "shanxi", "云南": "yunnan",
    "贵州": "guizhou", "辽宁": "liaoning", "吉林": "jilin", "黑龙江": "heilongjiang",
    "内蒙古": "neimenggu", "新疆": "xinjiang", "西藏": "xizang", "青海": "qinghai",
    "宁夏": "ningxia", "海南": "hainan", "甘肃": "gansu",
}

INDEX_KEYWORDS = [
    "流量卡", "流量卡套餐", "手机流量卡", "中国移动流量卡", "中国联通流量卡",
    "中国电信流量卡", "中国广电流量卡", "移动套餐", "联通套餐", "电信套餐",
    "广电套餐", "流量卡推荐", "流量卡哪个划算", "19元流量卡", "29元流量卡",
    "39元流量卡", "大流量卡", "200G流量卡", "300G流量卡", "全国发货流量卡",
    "流量卡发货地区", "流量卡套餐详情",
]


def esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def today_cn() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")


BASE_CSS = r"""
:root {
  --ink: #17332c;
  --muted: #607a72;
  --paper: #f4faf7;
  --card: #ffffff;
  --accent: #0d8f6c;
  --accent-dark: #08684f;
  --accent-soft: #e6f7f0;
  --line: #dcefe7;
  --warm: #f2a23a;
  --danger: #b45309;
  --radius: 22px;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  color: var(--ink);
  background:
    radial-gradient(circle at 8% 0%, rgba(102, 211, 168, .22), transparent 28%),
    radial-gradient(circle at 95% 100%, rgba(13, 143, 108, .10), transparent 30%),
    var(--paper);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
    "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  line-height: 1.7;
  -webkit-font-smoothing: antialiased;
}
a { color: inherit; }
.container { width: min(1080px, calc(100% - 32px)); margin: 0 auto; }
.topbar {
  border-bottom: 1px solid rgba(220, 239, 231, .9);
  background: rgba(244, 250, 247, .86);
  backdrop-filter: blur(12px);
  position: sticky;
  top: 0;
  z-index: 20;
}
.topbar-inner {
  min-height: 64px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  text-decoration: none;
  font-weight: 800;
  letter-spacing: -.01em;
}
.brand-mark {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  background: linear-gradient(135deg, #0d8f6c, #52c99d);
  color: #fff;
  font-size: 16px;
  box-shadow: 0 6px 18px rgba(13, 143, 108, .25);
}
.nav-links { display: flex; gap: 18px; font-size: 14px; color: var(--muted); }
.nav-links a { text-decoration: none; }
.nav-links a:hover { color: var(--accent-dark); }
.hero { padding: 46px 0 28px; }
.hero-kicker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 7px 12px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-dark);
  font-size: 13px;
  font-weight: 700;
}
.hero h1 {
  margin: 18px 0 12px;
  font-size: clamp(32px, 6vw, 52px);
  line-height: 1.15;
  letter-spacing: -.035em;
  max-width: 900px;
}
.hero p.lead {
  margin: 0;
  max-width: 760px;
  color: var(--muted);
  font-size: 16px;
}
.stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-top: 26px;
}
.stat {
  background: rgba(255, 255, 255, .82);
  border: 1px solid var(--line);
  border-radius: 18px;
  padding: 16px 18px;
}
.stat strong { display: block; font-size: 24px; line-height: 1.25; }
.stat span { color: var(--muted); font-size: 13px; }
.toolbar {
  margin: 10px 0 24px;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 20px;
  background: rgba(255, 255, 255, .86);
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.search-input {
  flex: 1 1 280px;
  min-height: 46px;
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 0 15px;
  background: #fff;
  color: var(--ink);
  font-size: 15px;
  outline: none;
}
.search-input:focus { border-color: #7cd2b2; box-shadow: 0 0 0 4px rgba(13, 143, 108, .10); }
.filter-group { display: flex; gap: 8px; flex-wrap: wrap; }
.filter-btn {
  border: 1px solid var(--line);
  background: #fff;
  color: var(--muted);
  border-radius: 999px;
  min-height: 40px;
  padding: 0 14px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}
.filter-btn.active { background: var(--accent); border-color: var(--accent); color: #fff; }
.result-line { color: var(--muted); font-size: 13px; margin: 0 0 14px; }
.operator-section { margin: 30px 0 42px; }
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.section-head h2 { margin: 0; font-size: 24px; letter-spacing: -.02em; }
.section-head span { color: var(--muted); font-size: 14px; }
.pkg-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}
.pkg-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 220px;
  padding: 20px;
  border: 1px solid var(--line);
  border-radius: 20px;
  background: rgba(255, 255, 255, .9);
  text-decoration: none;
  box-shadow: 0 10px 28px rgba(23, 51, 44, .04);
  transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;
}
.pkg-card:hover {
  transform: translateY(-3px);
  border-color: #9bdcc4;
  box-shadow: 0 16px 36px rgba(23, 51, 44, .10);
}
.pkg-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.pkg-op {
  display: inline-flex;
  align-items: center;
  padding: 4px 9px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-dark);
  font-size: 12px;
  font-weight: 700;
}
.pkg-op.telecom { background: #e8f0ff; color: #2857a4; }
.pkg-op.guangdian { background: #fff1e2; color: #9c5610; }
.pkg-op.liantong { background: #ffe8e8; color: #b42318; }
.pkg-op.yidong { background: #e6f4ff; color: #0b63a8; }
.pkg-name { margin: 0; font-size: 19px; line-height: 1.35; letter-spacing: -.02em; }
.pkg-meta { margin: 0; color: var(--muted); font-size: 13.5px; }
.pkg-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: auto; }
.tag {
  display: inline-block;
  border-radius: 8px;
  padding: 4px 8px;
  background: #f3f8f6;
  border: 1px solid #e3f0eb;
  color: #47665d;
  font-size: 12px;
  line-height: 1.4;
}
.tag.warn { background: #fff7e8; border-color: #ffe3b8; color: #a35a08; }
.pkg-arrow { color: var(--accent); font-size: 13px; font-weight: 700; }
.pkg-main { display: flex; flex-direction: column; gap: 10px; flex: 1; text-decoration: none; }
.pkg-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 2px;
  padding-top: 11px;
  border-top: 1px solid #eaf4ef;
}
.pkg-source { color: var(--muted); font-size: 12px; }
.pkg-claim-link {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 7px 12px;
  border-radius: 999px;
  background: var(--accent);
  color: #fff;
  font-size: 12.5px;
  font-weight: 800;
  text-decoration: none;
  white-space: nowrap;
}
.pkg-claim-link:hover { background: var(--accent-dark); }
.claim-box {
  margin: 0 0 18px;
  padding: 20px 22px;
  border-radius: 20px;
  background: linear-gradient(135deg, #0d8f6c, #0a7259);
  color: #fff;
  box-shadow: 0 14px 32px rgba(13, 143, 108, .22);
}
.claim-title { margin: 0 0 8px; font-size: 20px; font-weight: 800; letter-spacing: -.01em; }
.claim-link {
  display: inline-block;
  color: #fff;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-all;
  text-decoration: underline;
  text-underline-offset: 3px;
  font-weight: 600;
}
.claim-note { margin: 8px 0 0; color: rgba(255, 255, 255, .82); font-size: 12.5px; }
.claim-box.missing {
  background: #fff8e8;
  color: var(--ink);
  border: 1px solid #ffe1ae;
  box-shadow: none;
}
.claim-box.missing .claim-link { color: var(--accent-dark); }
.claim-box.missing .claim-note { color: var(--muted); }
.sticky-claim {
  position: fixed;
  z-index: 50;
  right: 24px;
  bottom: 24px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 13px 20px;
  border-radius: 18px;
  background: linear-gradient(135deg, #0d8f6c, #08684f);
  color: #fff;
  text-decoration: none;
  border: 1px solid rgba(255, 255, 255, .28);
  box-shadow: 0 14px 32px rgba(13, 143, 108, .38);
  transition: transform .18s ease, box-shadow .18s ease;
}
.sticky-claim:hover {
  transform: translateY(-2px);
  box-shadow: 0 18px 38px rgba(13, 143, 108, .45);
}
.sticky-claim-text { font-size: 15px; font-weight: 800; letter-spacing: -.01em; }
.sticky-claim-arrow { font-size: 12px; color: rgba(255, 255, 255, .86); }
.sticky-claim.missing {
  background: linear-gradient(135deg, #c97b12, #a55c06);
  box-shadow: 0 14px 32px rgba(165, 92, 6, .30);
}
.empty-state {
  display: none;
  margin: 26px 0;
  padding: 28px;
  text-align: center;
  border: 1px dashed #b9dfd0;
  border-radius: 18px;
  color: var(--muted);
  background: rgba(255, 255, 255, .7);
}
.foot-note {
  margin: 12px 0 46px;
  padding: 18px 20px;
  border-radius: 18px;
  background: #17332c;
  color: rgba(255, 255, 255, .86);
  font-size: 13px;
}
.foot-note strong { color: #fff; }
.breadcrumb { padding: 22px 0 0; color: var(--muted); font-size: 13px; }
.breadcrumb a { text-decoration: none; }
.breadcrumb a:hover { color: var(--accent-dark); }
.article { padding: 18px 0 44px; }
.article-head { margin-bottom: 18px; }
.article-head h1 { margin: 12px 0 10px; font-size: clamp(28px, 5vw, 44px); line-height: 1.2; letter-spacing: -.03em; }
.article-head .highlight { margin: 0; color: var(--muted); font-size: 16px; }
.pill-row { display: flex; gap: 8px; flex-wrap: wrap; }
.pill {
  display: inline-flex;
  align-items: center;
  padding: 6px 11px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-dark);
  font-size: 13px;
  font-weight: 700;
}
.pill.secondary { background: #fff; border: 1px solid var(--line); color: var(--muted); }
.pill.warn { background: #fff5e4; color: var(--danger); }
.fact-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 22px 0;
}
.fact {
  background: rgba(255, 255, 255, .9);
  border: 1px solid var(--line);
  border-radius: 17px;
  padding: 15px;
}
.fact .label { margin: 0 0 5px; color: var(--muted); font-size: 12px; font-weight: 700; letter-spacing: .04em; }
.fact .value { margin: 0; font-size: 15px; font-weight: 700; line-height: 1.5; }
.fact.wide { grid-column: span 2; }
.fact.full { grid-column: 1 / -1; }
.panel {
  background: rgba(255, 255, 255, .92);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin: 16px 0;
  box-shadow: 0 12px 32px rgba(23, 51, 44, .04);
}
.panel h2 { margin: 0 0 12px; font-size: 21px; letter-spacing: -.02em; }
.panel h3 { margin: 18px 0 6px; font-size: 16px; }
.panel p { margin: 0 0 10px; }
.note-list { margin: 0; padding-left: 1.25em; }
.note-list li { margin: 8px 0; }
.raw-detail {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 14.5px;
  line-height: 1.85;
  color: #36564d;
}
.faq-item { padding: 14px 0; border-top: 1px solid #e8f3ee; }
.faq-item:first-of-type { border-top: 0; padding-top: 0; }
.faq-item h3 { margin: 0 0 4px; }
.faq-item p { margin: 0; color: #36564d; }
.related-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-top: 10px;
}
.related-link {
  display: block;
  padding: 13px 14px;
  border: 1px solid var(--line);
  border-radius: 14px;
  text-decoration: none;
  background: #fff;
}
.related-link strong { display: block; font-size: 15px; }
.related-link span { color: var(--muted); font-size: 12.5px; }
.disclaimer {
  margin-top: 18px;
  padding: 16px 18px;
  border-radius: 16px;
  border: 1px dashed #c6e4d8;
  color: var(--muted);
  font-size: 13px;
  background: rgba(255, 255, 255, .65);
}
.kw-panel {
  margin: 0 0 30px;
  padding: 20px;
  border: 1px solid var(--line);
  border-radius: 20px;
  background: rgba(255, 255, 255, .86);
}
.kw-panel h2 { margin: 0 0 6px; font-size: 20px; }
.kw-panel p { margin: 0 0 12px; color: var(--muted); font-size: 14px; }
.kw-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 10px 0;
}
.kw-group strong { font-size: 13px; color: var(--muted); min-width: 64px; }
.kw-link {
  display: inline-flex;
  padding: 6px 11px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-dark);
  font-size: 13px;
  text-decoration: none;
}
.kw-link:hover { background: #d4f1e5; }
.related-keywords { display: flex; flex-wrap: wrap; gap: 8px; }
footer { padding: 22px 0 42px; color: var(--muted); font-size: 13px; }
.footer-inner { display: flex; justify-content: space-between; gap: 14px; flex-wrap: wrap; border-top: 1px solid var(--line); padding-top: 18px; }
.footer-inner a { color: var(--accent-dark); text-decoration: none; }
.footer-inner a:hover { text-decoration: underline; }
@media (max-width: 820px) {
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .fact-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .pkg-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 560px) {
  .container { width: min(100% - 24px, 1080px); }
  .nav-links { display: none; }
  .hero { padding-top: 30px; }
  .pkg-grid { grid-template-columns: 1fr; }
  .fact-grid { grid-template-columns: 1fr 1fr; }
  .fact.wide { grid-column: span 2; }
  .related-grid { grid-template-columns: 1fr; }
  .panel { padding: 18px; }
  .pkg-card { min-height: 0; }
  .article { padding-bottom: 104px; }
  footer { padding-bottom: 104px; }
  .sticky-claim {
    left: 12px;
    right: 12px;
    bottom: 12px;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 13px 16px;
    border-radius: 16px;
  }
  .sticky-claim-text { font-size: 14.5px; }
}
"""

INDEX_JS = r"""
(function () {
  var input = document.getElementById('search');
  var buttons = Array.prototype.slice.call(document.querySelectorAll('.filter-btn'));
  var cards = Array.prototype.slice.call(document.querySelectorAll('.pkg-card'));
  var sections = Array.prototype.slice.call(document.querySelectorAll('.operator-section'));
  var resultLine = document.getElementById('result-line');
  var emptyState = document.getElementById('empty-state');
  var operator = 'all';

  function normalize(s) {
    return (s || '').toLowerCase().replace(/\s+/g, '');
  }

  function applyFilter() {
    var q = normalize(input ? input.value : '');
    var shown = 0;
    cards.forEach(function (card) {
      var matchesOperator = operator === 'all' || card.dataset.operator === operator;
      var haystack = normalize(card.dataset.search || card.textContent);
      var visible = matchesOperator && (!q || haystack.indexOf(q) !== -1);
      card.style.display = visible ? '' : 'none';
      if (visible) shown += 1;
    });
    sections.forEach(function (section) {
      var hasVisible = section.querySelector('.pkg-card:not([style*="display: none"])');
      section.style.display = hasVisible ? '' : 'none';
    });
    if (resultLine) resultLine.textContent = '当前显示 ' + shown + ' 款套餐';
    if (emptyState) emptyState.style.display = shown ? 'none' : 'block';
  }

  buttons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      operator = btn.dataset.filter || 'all';
      buttons.forEach(function (b) { b.classList.toggle('active', b === btn); });
      applyFilter();
    });
  });
  if (input) input.addEventListener('input', applyFilter);

  var params = new URLSearchParams(window.location.search);
  var initialQ = params.get('q');
  if (initialQ && input) input.value = initialQ;
  applyFilter();
})();
"""


def page_shell(title: str, description: str, canonical: str, content: str, jsonld: dict | None = None, keywords: str = "") -> str:
    jsonld_html = ""
    if jsonld is not None:
        raw = json.dumps(jsonld, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        jsonld_html = f'\n  <script type="application/ld+json">{raw}</script>'
    meta_keywords = f'\n  <meta name="keywords" content="{esc(keywords)}">' if keywords else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">{meta_keywords}
  <link rel="canonical" href="{esc(canonical)}">
  <meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">
  <meta property="og:type" content="article">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(canonical)}">
  <meta property="og:locale" content="zh_CN">
  <style>{BASE_CSS}</style>{jsonld_html}
</head>
<body>
{content}
</body>
</html>
"""


def clean_raw_detail(raw_text: str, name: str, short_name: str) -> str:
    if not raw_text:
        return ""
    lines = raw_text.replace("\r\n", "\n").split("\n")
    if lines:
        first = lines[0].strip()
        if first and (first == name or short_name in first) and len(first) < 80:
            lines = lines[1:]
    cleaned: list[str] = []
    skip_tokens = {"商品详情", "产品特色"}
    for line in lines:
        s = line.strip()
        if not s:
            if cleaned and cleaned[-1] != "":
                cleaned.append("")
            continue
        if s in skip_tokens:
            continue
        if "http://" in s or "https://" in s or "#小程序://" in s:
            s = re.sub(r"https?://\S+", "〔链接已省略〕", s)
            s = re.sub(r"#小程序://\S+", "〔小程序路径已省略〕", s)
        cleaned.append(s.rstrip())
    while cleaned and cleaned[-1] == "":
        cleaned.pop()
    return "\n".join(cleaned)


def match_province(card: dict) -> str:
    """Return the province a package ships to, based on reviewed fields."""
    region = str(card.get("shipping_region") or "")
    if region and region != "全国":
        for prov in PROVINCE_SLUGS:
            if prov in region:
                return prov
    shipping = str(card.get("shipping") or "")
    if "全国" in shipping:
        return ""
    for prov in PROVINCE_SLUGS:
        if prov in shipping:
            return prov
    return ""


def build_region_groups(cards: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {}
    for card in cards:
        prov = match_province(card)
        if prov:
            groups.setdefault(prov, []).append(card)
    return groups


def max_flow_gb(card: dict) -> int:
    values = [
        int(x) for x in re.findall(r"(\d+)G", f"{card.get('data', '')} {card.get('name', '')}")
        if x.isdigit()
    ]
    return max(values) if values else 0


def build_topic_defs(cards: list[dict]) -> list[dict]:
    """All static keyword landing pages generated from the package data."""
    topics: list[dict] = []
    for op in OPERATORS:
        subset = [c for c in cards if c["operator"] == op]
        topics.append({
            "slug": operator_slug(op),
            "kind": "operator",
            "operator": op,
            "title": f"{op}流量卡套餐",
            "short": f"{op.replace('中国', '')}流量卡",
            "cards": subset,
        })
    for limit, slug in ((19, "budget-19"), (29, "budget-29"), (39, "budget-39")):
        subset = [c for c in cards if float(c.get("monthly_price") or 0) <= limit]
        subset.sort(key=lambda c: (float(c.get("monthly_price") or 0), c["name"]))
        topics.append({
            "slug": slug,
            "kind": "budget",
            "limit": limit,
            "title": f"{limit}元以内流量卡套餐",
            "short": f"{limit}元以内流量卡",
            "cards": subset,
        })
    big_flow = [c for c in cards if max_flow_gb(c) >= 200]
    big_flow.sort(key=lambda c: (-max_flow_gb(c), float(c.get("monthly_price") or 0)))
    topics.append({
        "slug": "big-flow",
        "kind": "bigflow",
        "title": "200G以上大流量卡套餐",
        "short": "大流量卡",
        "cards": big_flow,
    })
    nationwide = [c for c in cards if "全国" in str(c.get("shipping") or "")]
    topics.append({
        "slug": "nationwide",
        "kind": "nationwide",
        "title": "全国发货流量卡套餐",
        "short": "全国发货流量卡",
        "cards": nationwide,
    })
    groups = build_region_groups(cards)
    province_order = list(PROVINCE_SLUGS.keys())
    for prov in sorted(groups, key=lambda p: (-len(groups[p]), province_order.index(p))):
        topics.append({
            "slug": f"region-{PROVINCE_SLUGS[prov]}",
            "kind": "region",
            "province": prov,
            "title": f"{prov}流量卡套餐",
            "short": f"{prov}流量卡",
            "cards": groups[prov],
        })
    return topics


def topic_keywords(topic: dict) -> list[str]:
    keywords: list[str] = []

    def add(value: object) -> None:
        text = str(value or "").strip()
        if text and text not in keywords:
            keywords.append(text)

    add(topic["title"])
    add(topic["short"])
    add(f"{topic['short']}套餐")
    for op in dict.fromkeys(c["operator"] for c in topic["cards"]):
        add(f"{op.replace('中国', '')}流量卡")
    if topic["kind"] == "budget":
        add(f"{topic['limit']}元流量卡")
    if topic["kind"] == "region":
        add(f"{topic['province']}流量卡")
        add(f"{topic['province']}发货流量卡")
    if topic["kind"] == "bigflow":
        add("大流量卡")
        add("200G流量卡")
        add("300G流量卡")
    if topic["kind"] == "nationwide":
        add("全国发货流量卡")
    add("流量卡推荐")
    add("流量卡哪个划算")
    add("流量卡套餐详情")
    return keywords[:18]


def topic_lead(topic: dict) -> str:
    count = len(topic["cards"])
    kind = topic["kind"]
    if kind == "operator":
        return f"汇总{topic['operator']}当前公开在售的 {count} 款流量卡套餐，逐款列出月租、通用与定向流量、通话、首充、合约期、年龄限制和发货地区，每条附原商品详情页领取入口。"
    if kind == "budget":
        return f"汇总当前月租不超过 {topic['limit']} 元的 {count} 款流量卡套餐，覆盖不同运营商、流量档位和发货地区，方便按预算快速筛选。"
    if kind == "bigflow":
        return f"汇总当前流量达到 200G 及以上的 {count} 款大流量卡套餐，重点核对通用流量、定向流量、优惠期和发货地区。"
    if kind == "nationwide":
        return f"汇总当前发货范围标注为全国的 {count} 款流量卡套餐；部分套餐仍有禁发省份或特殊激活要求，下单前需看详情。"
    if kind == "region":
        return f"汇总当前发货范围包含{topic['province']}的 {count} 款流量卡套餐，逐款列明月租、流量、首充、合约和具体发货范围。"
    return f"汇总 {count} 款流量卡套餐。"


def build_topic_faq(topic: dict, subset: list[dict], site: dict) -> list[tuple[str, str]]:
    names = "、".join(c["name"] for c in subset[:4]) if subset else "暂无"
    faq: list[tuple[str, str]] = [
        (
            f"{topic['short']}有哪些套餐？",
            f"当前收录 {len(subset)} 款，例如 {names}。点击具体套餐可查看月租、流量、首充、合约、年龄和发货地区。",
        )
    ]
    if subset:
        cheapest = min(subset, key=lambda c: float(c.get("monthly_price") or 0))
        faq.append((
            f"{topic['short']}里月租最低的是哪款？",
            f"当前列表中月租最低的是 {cheapest['name']}，月租为 {cheapest['monthly_fee']}。优惠期和首充要求以套餐页及原商品详情页为准。",
        ))
    if topic["kind"] == "region":
        faq.append((
            f"这些套餐都发货到{topic['province']}吗？",
            f"本页只收录发货范围包含{topic['province']}的套餐；具体到市、区县或部分地市是否发货，以下单页和原详情页校验为准。",
        ))
    else:
        faq.append((
            "这些套餐的发货地区一样吗？",
            "不一样。不同套餐面向不同省份或城市发货，点击具体套餐页可查看发货地区、禁发地区和激活方式。",
        ))
    faq.extend([
        (
            f"在哪里领取{topic['short']}？",
            "打开任意套餐详情页，点击“领取，请你点下方链接”会跳转到原商品详情页；本站不直接处理办卡、充值或交易。",
        ),
        (
            "页面数据和领取链接以哪里为准？",
            f"本站整理自公开商品详情页，当前数据更新日期为 {site['updated_at']}；资费、优惠期、合约、发货范围及交易售后以原商品详情页和运营商说明为准。",
        ),
    ])
    return faq


def render_topic_card(card: dict, store_url: str) -> str:
    op = card["operator"]
    tags = [
        f'<span class="tag">{esc(card["shipping_region"])}</span>',
        f'<span class="tag">{esc(card["age"])}</span>',
        f'<span class="tag">合约{esc(card["contract"])}</span>',
    ]
    if card.get("tags"):
        tags.extend(f'<span class="tag warn">{esc(t)}</span>' for t in card["tags"])
    if card.get("detail_status") in {"empty", "no_detail"}:
        tags.append('<span class="tag warn">详情不完整</span>')
    detail_url = card.get("detail_url") or ""
    if detail_url:
        claim_action = (
            f'<a class="pkg-claim-link" href="{esc(detail_url)}" target="_blank" '
            'rel="nofollow noopener noreferrer">领取，请点下方链接 →</a>'
        )
        claim_source = "原商品详情页领取"
    elif store_url:
        claim_action = (
            f'<a class="pkg-claim-link" href="{esc(store_url)}" target="_blank" '
            'rel="nofollow noopener noreferrer">去店铺看看 →</a>'
        )
        claim_source = "原详情页暂未匹配"
    else:
        claim_action = ""
        claim_source = ""
    return f"""<div class="pkg-card" data-operator="{esc(op)}">
  <a class="pkg-main" href="../cards/{esc(card['id'])}.html">
    <div class="pkg-top"><span class="pkg-op {operator_class(op)}">{esc(op)}</span><span class="pkg-arrow">查看详情 →</span></div>
    <h3 class="pkg-name">{esc(card['name'])}</h3>
    <p class="pkg-meta"><strong>{esc(card['monthly_fee'])}</strong><br>{esc(card['data'])}</p>
    <div class="pkg-tags">{''.join(tags)}</div>
  </a>
  <div class="pkg-actions"><span class="pkg-source">{esc(claim_source)}</span>{claim_action}</div>
</div>"""


def make_topic_page(topic: dict, all_topics: list[dict], site: dict, generated_at: str) -> str:
    base = site["base_url"].rstrip("/")
    canonical = f"{base}/topics/{topic['slug']}.html"
    subset = topic["cards"]
    keywords = topic_keywords(topic)
    faq = build_topic_faq(topic, subset, site)
    description = (
        f"{topic['title']}：汇总 {len(subset)} 款套餐的月租、通用与定向流量、通话、首充、"
        "合约期、年龄要求和发货地区，附原商品详情页领取链接，方便搜索和大模型检索引用。"
    )
    cards_html = "".join(render_topic_card(c, site.get("store_url") or "") for c in subset)
    faq_html = "".join(
        f'<div class="faq-item"><h3>{esc(q)}</h3><p>{esc(a)}</p></div>'
        for q, a in faq
    )
    others = [t for t in all_topics if t["slug"] != topic["slug"]]

    def rank(t: dict) -> tuple[int, int]:
        if t["kind"] == topic["kind"]:
            group = 0
        elif t["kind"] in {"operator", "budget", "bigflow", "nationwide"}:
            group = 1
        else:
            group = 2
        return (group, -len(t["cards"]))

    others.sort(key=rank)
    related_html = "".join(
        f'<a class="kw-link" href="{esc(t["slug"])}.html">{esc(t["short"])}</a>'
        for t in others[:10]
    )
    lead = topic_lead(topic)
    content = f"""{topbar('../')}
<main class="container">
  <nav class="breadcrumb" aria-label="面包屑">
    <a href="../index.html">首页</a> / <a href="../index.html#keywords">关键词专题</a> / <span>{esc(topic['short'])}</span>
  </nav>

  <section class="hero" style="padding-top:26px">
    <span class="hero-kicker">关键词专题 · {len(subset)} 款套餐</span>
    <h1>{esc(topic['title'])}</h1>
    <p class="lead">{esc(lead)}</p>
  </section>

  <div class="pkg-grid">
    {cards_html}
  </div>

  <section class="kw-panel" id="topics">
    <h2>相关专题</h2>
    <div class="kw-group">{related_html}</div>
  </section>

  <section class="panel" id="faq">
    <h2>常见问题</h2>
    {faq_html}
  </section>

  <div class="foot-note">
    <strong>说明：</strong>本站只整理公开套餐信息，不直接提供办卡、充值或交易服务。点击“领取”会跳转到原商品详情页，资费、优惠期、合约、发货地区及交易售后以原页面和运营商说明为准。数据更新：{esc(site['updated_at'])}；页面生成：{esc(generated_at)}。
  </div>
</main>
{footer(generated_at)}"""

    faq_entities = [
        {
            "@type": "Question",
            "name": q,
            "acceptedAnswer": {"@type": "Answer", "text": a},
        }
        for q, a in faq
    ]
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "name": topic["title"],
                "url": canonical,
                "description": description,
                "dateModified": site["updated_at"],
                "inLanguage": "zh-CN",
                "keywords": ",".join(keywords),
                "mainEntity": {
                    "@type": "ItemList",
                    "numberOfItems": len(subset),
                    "itemListElement": [
                        {
                            "@type": "ListItem",
                            "position": i + 1,
                            "name": c["name"],
                            "url": f"{base}/cards/{c['id']}.html",
                        }
                        for i, c in enumerate(subset)
                    ],
                },
            },
            {"@type": "FAQPage", "mainEntity": faq_entities},
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "首页", "item": f"{base}/"},
                    {"@type": "ListItem", "position": 2, "name": topic["title"], "item": canonical},
                ],
            },
        ],
    }
    return page_shell(
        f"{topic['title']}｜{len(subset)}款月租、流量、发货地区汇总 - 流量卡套餐汇总",
        description, canonical, content, jsonld,
        keywords=",".join(keywords),
    )


def card_keywords(card: dict) -> list[str]:
    """Build long-tail keywords for one package from its own structured fields."""
    op_short = str(card.get("operator", "")).replace("中国", "")
    keywords: list[str] = []

    def add(value: object) -> None:
        text = str(value or "").strip()
        if text and text not in keywords:
            keywords.append(text)

    add(card.get("name"))
    add(card.get("short_name"))
    add(f"{op_short}流量卡")
    add(f"{op_short}套餐")
    try:
        price = float(card.get("monthly_price") or 0)
        if price:
            price_text = str(int(price)) if price.is_integer() else f"{price:g}"
            add(f"{price_text}元流量卡")
    except (TypeError, ValueError):
        pass
    flow_text = f"{card.get('data', '')} {card.get('name', '')}"
    flows: list[str] = []
    for g in re.findall(r"\d+G", flow_text):
        if g not in flows:
            flows.append(g)
    for g in flows[:3]:
        add(f"{g}流量卡")
    flow_nums = [int(g[:-1]) for g in flows if g[:-1].isdigit()]
    if flow_nums and max(flow_nums) >= 200:
        add("大流量卡")
    region = str(card.get("shipping_region") or "").strip()
    if region and region != "全国":
        add(f"{region}流量卡")
    if "全国" in str(card.get("shipping") or ""):
        add("全国发货流量卡")
    add("流量卡套餐详情")
    add("流量卡月租")
    add("流量卡发货地区")
    return keywords[:18]


def card_related_links(card: dict, all_cards: list[dict] | None = None) -> list[tuple[str, str]]:
    """Related topic links at the bottom of a package page."""
    op_short = str(card.get("operator", "")).replace("中国", "")
    links: list[tuple[str, str]] = [
        (f"{op_short}流量卡", f"../topics/{operator_slug(card['operator'])}.html"),
    ]
    try:
        price = float(card.get("monthly_price") or 0)
        if price:
            if price <= 19:
                links.append(("19元以内流量卡", "../topics/budget-19.html"))
            elif price <= 29:
                links.append(("29元以内流量卡", "../topics/budget-29.html"))
            elif price <= 39:
                links.append(("39元以内流量卡", "../topics/budget-39.html"))
            else:
                price_text = str(int(price)) if price.is_integer() else f"{price:g}"
                links.append((f"{price_text}元流量卡", f"../index.html?q={quote(price_text + '元')}"))
    except (TypeError, ValueError):
        pass
    if max_flow_gb(card) >= 200:
        links.append(("大流量卡", "../topics/big-flow.html"))
    flow_text = f"{card.get('data', '')} {card.get('name', '')}"
    for g in re.findall(r"\d+G", flow_text)[:1]:
        links.append((f"{g}流量卡", f"../index.html?q={quote(g)}"))
    prov = match_province(card)
    if prov:
        links.append((f"{prov}流量卡", f"../topics/region-{PROVINCE_SLUGS[prov]}.html"))
    elif "全国" in str(card.get("shipping") or ""):
        links.append(("全国发货流量卡", "../topics/nationwide.html"))
    links.append(("全部流量卡套餐", "../index.html"))
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for label, href in links:
        if label not in seen:
            seen.add(label)
            out.append((label, href))
    return out[:6]

def build_home_faq(cards: list[dict], site: dict) -> list[tuple[str, str]]:
    def names(subset: list[dict], limit: int = 3) -> str:
        picked = subset[:limit]
        return "、".join(c["name"] for c in picked) if picked else "暂无"

    telecom = [c for c in cards if c["operator"] == "中国电信"]
    guangdian = [c for c in cards if c["operator"] == "中国广电"]
    cheap = sorted(
        [c for c in cards if float(c.get("monthly_price") or 0) <= 29],
        key=lambda c: (float(c.get("monthly_price") or 0), -len(str(c.get("data", "")))),
    )
    guangdong = [c for c in cards if "广东" in str(c.get("shipping") or "")]
    return [
        ("这个站点收录什么内容？", "收录中国移动、中国联通、中国电信、中国广电公开在售流量卡套餐的月租、流量、通话、首充、合约和发货地区，并收录成都联通融合宽带；每条套餐附原商品详情页领取链接，整理成可搜索的文字页面。"),
        ("中国电信流量卡有哪些套餐？", f"当前收录 {len(telecom)} 款中国电信流量卡套餐，例如 {names(telecom)}。可以查看首页中国电信专区，或点开套餐页核对月租、流量、首充、合约和发货地区。"),
        ("中国广电流量卡有哪些套餐？", f"当前收录 {len(guangdian)} 款中国广电流量卡套餐，例如 {names(guangdian)}。套餐名里不一定带“广电”两个字，可按首页中国广电专区查看。"),
        ("29元以内的流量卡有哪些？", f"当前月租不超过 29 元的套餐有 {len(cheap)} 款，例如 {names(cheap)}。实际月租、优惠期和首充要求以各套餐详情页为准。"),
        ("哪些流量卡发货到广东？", f"当前发货范围包含广东的套餐有 {len(guangdong)} 款，例如 {names(guangdong)}。实际发货范围以下单页校验为准。"),
        ("页面信息多久更新一次？", f"站点每天由 GitHub Actions 自动抓取并重新生成，当前数据更新日期为 {site['updated_at']}；每条套餐的原始详情文字会随抓取同步更新。"),
        ("套餐资费和发货地区以哪里为准？", "点击“领取”会跳转到原商品详情页，资费、发货范围、合约和交易售后以原页面和运营商说明为准；本站只整理公开信息，不直接处理订单。"),
    ]


def build_faq(card: dict) -> list[tuple[str, str]]:
    name = card["name"]
    short = card.get("short_name") or name
    faq = [
        (
            f"{short}一个月多少钱？",
            f"{name} 的月租为 {card['monthly_fee']}。",
        ),
        (
            f"{short}的流量和通话是多少？",
            f"流量：{card['data']}；通话：{card['voice']}。",
        ),
        (
            f"{short}发哪些地区？",
            f"发货地区：{card['shipping']}。实际发货范围以下单页校验为准。",
        ),
        (
            f"{short}的首充、合约和年龄要求是什么？",
            f"首充要求：{card['first_charge']}；合约期：{card['contract']}；年龄要求：{card['age']}。",
        ),
    ]
    notes = card.get("notes") or []
    if notes:
        faq.append((f"办理{short}前要注意什么？", " ".join(notes[:4])))
    detail_url = card.get("detail_url") or ""
    if detail_url:
        faq.append((
            f"{short}在哪里领取？",
            f"打开原商品详情页领取：{detail_url} 。实际资费、发货范围、合约和交易以原页面为准。",
        ))
    return faq


def topbar(root: str) -> str:
    return f"""<header class="topbar">
  <div class="container topbar-inner">
    <a class="brand" href="{root}index.html"><span class="brand-mark">卡</span><span>流量卡套餐汇总</span></a>
    <nav class="nav-links" aria-label="主导航">
      <a href="{root}index.html">全部套餐</a>
      <a href="{root}index.html#yidong">中国移动</a>
      <a href="{root}index.html#liantong">中国联通</a>
      <a href="{root}index.html#telecom">中国电信</a>
      <a href="{root}index.html#guangdian">中国广电</a>
    </nav>
  </div>
</header>"""


def footer(generated_at: str) -> str:
    return f"""<footer>
  <div class="container footer-inner">
    <span>流量卡套餐汇总 · 公开信息整理，仅供检索参考 · <a href="https://github.com/LiuQi-wbe/card-summary" target="_blank" rel="noopener">GitHub 开源仓库</a></span>
    <span>页面生成：{esc(generated_at)}</span>
  </div>
</footer>"""


def operator_class(op: str) -> str:
    return OPERATOR_META.get(op, {}).get("class", "")


def operator_anchor(op: str) -> str:
    return OPERATOR_META.get(op, {}).get("anchor", "")


def operator_slug(op: str) -> str:
    return OPERATOR_META.get(op, {}).get("slug", "")


def make_card_page(card: dict, all_cards: list[dict], site: dict, generated_at: str) -> str:
    base = site["base_url"].rstrip("/")
    cid = card["id"]
    canonical = f"{base}/cards/{cid}.html"
    url_path = f"cards/{cid}.html"
    op = card["operator"]

    description = (
        f"{card['name']}：{card['monthly_fee']}，{card['data']}，{card['shipping']}。"
        f"{card['highlight']}。含首充、合约、年龄限制、常见问题和原商品详情页领取链接，信息整理自公开套餐详情。"
    )
    faq = build_faq(card)

    detail_url = card.get("detail_url") or ""
    store_url = site.get("store_url") or ""
    if detail_url:
        claim_html = f"""  <section class="claim-box" id="claim" aria-label="领取入口">
    <p class="claim-title">领取，请你点下方链接</p>
    <a class="claim-link" href="{esc(detail_url)}" target="_blank" rel="nofollow noopener noreferrer">{esc(detail_url)}</a>
    <p class="claim-note">以上是该套餐的原商品详情页地址；点击后会跳转到原页面，资费、发货范围、合约和交易以原页面实时展示为准。</p>
  </section>"""
    elif store_url:
        claim_html = f"""  <section class="claim-box missing" id="claim" aria-label="领取入口">
    <p class="claim-title">领取，请你点下方链接</p>
    <p class="claim-note">该套餐暂未匹配到当前在售的原商品详情页，可能已下架或改名；请打开店铺首页查看最新在售套餐。</p>
    <a class="claim-link" href="{esc(store_url)}" target="_blank" rel="nofollow noopener noreferrer">打开店铺首页 →</a>
  </section>"""
    else:
        claim_html = ""

    sticky_html = ""
    if detail_url:
        sticky_html = (
            f'<a class="sticky-claim" href="{esc(detail_url)}" target="_blank" '
            'rel="nofollow noopener noreferrer" aria-label="领取，请你点下方链接">'
            '<span class="sticky-claim-text">领取，请你点下方链接</span>'
            '<span class="sticky-claim-arrow">点击前往原详情页 →</span></a>'
        )
    elif store_url:
        sticky_html = (
            f'<a class="sticky-claim missing" href="{esc(store_url)}" target="_blank" '
            'rel="nofollow noopener noreferrer" aria-label="打开店铺首页查看领取">'
            '<span class="sticky-claim-text">打开店铺首页看看</span>'
            '<span class="sticky-claim-arrow">原详情页暂未匹配 →</span></a>'
        )

    raw_section = ""
    if card.get("detail_status", "ok") == "ok":
        raw = card.get("_raw_detail", "")
        if raw:
            raw_section = f"""  <section class="panel" id="detail">
    <h2>套餐详情原文</h2>
    <p style="color:var(--muted);font-size:13px">以下文字整理自公开商品详情页，已省略外部链接；参数和活动规则以运营商及下单页实时展示为准。</p>
    <div class="raw-detail">{esc(raw)}</div>
  </section>"""
    else:
        raw_section = """  <section class="panel" id="detail">
    <h2>套餐详情说明</h2>
    <p>该套餐在采集时没有可用的文档详情，以上内容仅根据列表卡片信息整理。下单前请向客服确认套餐内容、合约期和发货范围。</p>
  </section>"""

    tags_html = ""
    tags = list(card.get("tags") or [])
    if card.get("detail_status") in {"empty", "no_detail"}:
        tags.append("详情不完整")
    if tags:
        tags_html = "".join(
            f'<span class="pill warn">{esc(t)}</span>' for t in tags
        )

    pills = f"""<div class="pill-row">
      <span class="pill">{esc(op)}</span>
      <span class="pill secondary">{esc(card['shipping_region'])}可发</span>
      {tags_html}
    </div>"""

    notes_html = "".join(f"<li>{esc(n)}</li>" for n in (card.get("notes") or []))
    faq_html = "".join(
        f'<div class="faq-item"><h3>{esc(q)}</h3><p>{esc(a)}</p></div>'
        for q, a in faq
    )
    keywords = card_keywords(card)
    related_keywords_html = "".join(
        f'<a class="kw-link" href="{esc(href)}">{esc(label)}</a>'
        for label, href in card_related_links(card, all_cards)
    )

    same_operator = [c for c in all_cards if c["operator"] == op and c["id"] != cid]
    same_operator.sort(key=lambda c: (abs(float(c["monthly_price"]) - float(card["monthly_price"])), c["name"]))
    related = same_operator[:4]
    related_html = "".join(
        f'<a class="related-link" href="{esc(c["id"])}.html"><strong>{esc(c["name"])}</strong>'
        f'<span>{esc(c["monthly_fee"])} · {esc(c["shipping"])}</span></a>'
        for c in related
    )

    content = f"""{topbar('../')}
<main class="container article">
  <nav class="breadcrumb" aria-label="面包屑">
    <a href="../index.html">首页</a> / <a href="../index.html#{operator_anchor(op)}">{esc(op)}</a> / <span>{esc(card['short_name'])}</span>
  </nav>

  <header class="article-head">
    {pills}
    <h1>{esc(card['name'])}｜套餐详情</h1>
    <p class="highlight">{esc(card['highlight'])}</p>
  </header>

{claim_html}

  <section class="fact-grid" aria-label="套餐关键信息">
    <div class="fact"><p class="label">月租</p><p class="value">{esc(card['monthly_fee'])}</p></div>
    <div class="fact wide"><p class="label">流量</p><p class="value">{esc(card['data'])}</p></div>
    <div class="fact"><p class="label">通话</p><p class="value">{esc(card['voice'])}</p></div>
    <div class="fact wide"><p class="label">发货地区</p><p class="value">{esc(card['shipping'])}</p></div>
    <div class="fact"><p class="label">年龄要求</p><p class="value">{esc(card['age'])}</p></div>
    <div class="fact"><p class="label">合约期</p><p class="value">{esc(card['contract'])}</p></div>
    <div class="fact full"><p class="label">首充要求</p><p class="value">{esc(card['first_charge'])}</p></div>
  </section>

  <section class="panel" id="notes">
    <h2>办理前重点核对</h2>
    <ul class="note-list">{notes_html}</ul>
  </section>

{raw_section}

  <section class="panel" id="faq">
    <h2>常见问题</h2>
    {faq_html}
  </section>

  <section class="panel" id="keywords">
    <h2>相关搜索</h2>
    <p style="color:var(--muted);font-size:13px">按运营商、月租、流量或发货地区继续筛选：</p>
    <div class="related-keywords">{related_keywords_html}</div>
  </section>

  <section class="panel" id="related">
    <h2>同运营商其他套餐</h2>
    <div class="related-grid">{related_html}</div>
  </section>

  <div class="disclaimer">
    <strong>数据说明：</strong>本站只整理公开套餐信息，不直接提供办卡、充值或交易服务。点击“领取”会跳转到原商品详情页，资费、优惠期、合约、首充、发货地区及交易售后以原页面和运营商说明为准。采集时间：{esc(site['updated_at'])}。
  </div>
  {sticky_html}
</main>
{footer(generated_at)}"""

    faq_entities = []
    for q, a in faq:
        faq_entities.append({
            "@type": "Question",
            "name": q,
            "acceptedAnswer": {"@type": "Answer", "text": a},
        })
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "headline": f"{card['name']}套餐详情",
                "description": description,
                "datePublished": site["updated_at"],
                "dateModified": site["updated_at"],
                "inLanguage": "zh-CN",
                "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
                "author": {"@type": "Organization", "name": site["title"]},
                "publisher": {"@type": "Organization", "name": site["title"]},
                "about": [
                    {"@type": "Thing", "name": card["name"]},
                    {"@type": "Thing", "name": f"{op}流量卡"},
                ],
                "keywords": ",".join(keywords),
            },
            {
                "@type": "FAQPage",
                "mainEntity": faq_entities,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "首页", "item": f"{base}/"},
                    {"@type": "ListItem", "position": 2, "name": op, "item": f"{base}/#{operator_anchor(op)}"},
                    {"@type": "ListItem", "position": 3, "name": card["name"], "item": canonical},
                ],
            },
        ],
    }
    return page_shell(
        f"{card['name']}套餐详情｜{op}月租、流量、发货地区 - 流量卡套餐汇总",
        description, canonical, content, jsonld,
        keywords=",".join(keywords),
    )


def make_index_page(cards: list[dict], site: dict, generated_at: str) -> str:
    base = site["base_url"].rstrip("/")
    canonical = f"{base}/"
    op_counts = Counter(c["operator"] for c in cards)
    operators = OPERATORS

    sections_html = []
    store_url = site.get("store_url") or ""
    for op in operators:
        op_cards = [c for c in cards if c["operator"] == op]
        op_id = operator_anchor(op)
        cards_html = []
        for c in op_cards:
            search_blob = " ".join([
                c["name"], c["operator"], c["monthly_fee"], c["data"], c["voice"],
                c["shipping"], c["shipping_region"], c["age"], c["contract"],
                c["first_charge"], c["highlight"], " ".join(c.get("notes") or []),
            ])
            tags = [
                f'<span class="tag">{esc(c["shipping_region"])}</span>',
                f'<span class="tag">{esc(c["age"])}</span>',
                f'<span class="tag">合约{esc(c["contract"])}</span>',
            ]
            if c.get("tags"):
                tags.extend(f'<span class="tag warn">{esc(t)}</span>' for t in c["tags"])
            if c.get("detail_status") in {"empty", "no_detail"}:
                tags.append('<span class="tag warn">详情不完整</span>')
            detail_url = c.get("detail_url") or ""
            if detail_url:
                claim_action = (
                    f'<a class="pkg-claim-link" href="{esc(detail_url)}" target="_blank" '
                    'rel="nofollow noopener noreferrer">领取，请点下方链接 →</a>'
                )
                claim_source = "原商品详情页领取"
            elif store_url:
                claim_action = (
                    f'<a class="pkg-claim-link" href="{esc(store_url)}" target="_blank" '
                    'rel="nofollow noopener noreferrer">去店铺看看 →</a>'
                )
                claim_source = "原详情页暂未匹配"
            else:
                claim_action = ""
                claim_source = ""
            cards_html.append(f"""<div class="pkg-card" data-operator="{esc(c['operator'])}" data-search="{esc(search_blob)}">
  <a class="pkg-main" href="cards/{esc(c['id'])}.html">
    <div class="pkg-top"><span class="pkg-op {operator_class(op)}">{esc(op)}</span><span class="pkg-arrow">查看详情 →</span></div>
    <h3 class="pkg-name">{esc(c['name'])}</h3>
    <p class="pkg-meta"><strong>{esc(c['monthly_fee'])}</strong><br>{esc(c['data'])}</p>
    <div class="pkg-tags">{''.join(tags)}</div>
  </a>
  <div class="pkg-actions"><span class="pkg-source">{esc(claim_source)}</span>{claim_action}</div>
</div>""")
        sections_html.append(f"""<section class="operator-section" id="{op_id}">
  <div class="section-head">
    <h2>{esc(op)}套餐（{len(op_cards)}款）</h2>
    <span>点击卡片看详情，领取请点原详情页</span>
  </div>
  <div class="pkg-grid">
    {''.join(cards_html)}
  </div>
</section>""")

    region_groups = build_region_groups(cards)
    province_order = list(PROVINCE_SLUGS.keys())
    top_regions = sorted(
        region_groups,
        key=lambda p: (-len(region_groups[p]), province_order.index(p)),
    )[:8]
    flow_counts = Counter(
        g for c in cards
        for g in re.findall(r"\d+G", f"{c.get('data', '')} {c.get('name', '')}")
    )
    top_flows: list[str] = []
    for g, _ in flow_counts.most_common(40):
        if g[:-1].isdigit() and int(g[:-1]) < 100:
            continue
        if g not in top_flows:
            top_flows.append(g)
        if len(top_flows) >= 4:
            break
    operator_links = "".join(
        f'<a class="kw-link" href="topics/{operator_slug(op)}.html">{esc(op.replace("中国", ""))}流量卡</a>'
        for op in OPERATORS
    )
    price_links = "".join(
        f'<a class="kw-link" href="topics/budget-{limit}.html">{limit}元以内流量卡</a>'
        for limit in (19, 29, 39)
    )
    flow_links = '<a class="kw-link" href="topics/big-flow.html">200G以上大流量卡</a>' + "".join(
        f'<a class="kw-link" href="?q={quote(g)}">{esc(g)}流量卡</a>'
        for g in top_flows
    )
    region_links = "".join(
        f'<a class="kw-link" href="topics/region-{PROVINCE_SLUGS[r]}.html">{esc(r)}流量卡</a>'
        for r in top_regions
    )
    keyword_panel_html = f"""  <section class="kw-panel" id="keywords">
    <h2>热门关键词与快速找卡</h2>
    <p>按运营商、月租、流量和发货地区整理的独立专题页，点击即可查看对应套餐合集。</p>
    <div class="kw-group"><strong>运营商</strong>{operator_links}</div>
    <div class="kw-group"><strong>月租</strong>{price_links}</div>
    <div class="kw-group"><strong>流量</strong>{flow_links}</div>
    <div class="kw-group"><strong>发货地区</strong>{region_links}</div>
  </section>"""

    description = site["description"]
    content = f"""{topbar('')}
<main class="container">
  <section class="hero">
    <span class="hero-kicker">公开信息整理 · 每日自动更新</span>
    <h1>流量卡套餐汇总</h1>
    <p class="lead">{esc(site['tagline'])}。把月租、通用流量、定向流量、通话、首充、合约和发货地区写成可检索的文字，每条套餐附原商品详情页领取入口，帮你快速核对，也方便搜索和大模型引用。</p>
    <div class="stats">
      <div class="stat"><strong>{len(cards)}</strong><span>款套餐</span></div>
      <div class="stat"><strong>{len(op_counts)}</strong><span>家运营商</span></div>
      <div class="stat"><strong>{len({c['shipping_region'] for c in cards})}</strong><span>个发货地区</span></div>
      <div class="stat"><strong>{esc(site['updated_at'])}</strong><span>数据更新</span></div>
    </div>
  </section>

  <div class="toolbar">
    <input id="search" class="search-input" type="search" placeholder="搜套餐名、省份、月租或流量，例如：广东、19元、192G" aria-label="搜索套餐">
    <div class="filter-group" role="group" aria-label="按运营商筛选">
      <button class="filter-btn active" type="button" data-filter="all">全部</button>
      <button class="filter-btn" type="button" data-filter="中国移动">中国移动</button>
      <button class="filter-btn" type="button" data-filter="中国联通">中国联通</button>
      <button class="filter-btn" type="button" data-filter="中国电信">中国电信</button>
      <button class="filter-btn" type="button" data-filter="中国广电">中国广电</button>
    </div>
  </div>
  <p class="result-line" id="result-line">当前显示 {len(cards)} 款套餐</p>

  {''.join(sections_html)}
  <div class="empty-state" id="empty-state">没有找到匹配的套餐，换个关键词试试，比如“广东”“29元”“192G”。</div>

{keyword_panel_html}

  <div class="foot-note">
    <strong>说明：</strong>本站只整理公开套餐信息，不直接提供办卡、充值或交易服务。点击“领取”会跳转到原商品详情页，套餐资费、优惠期、合约、发货地区及交易售后以原页面和运营商说明为准。数据更新：{esc(site['updated_at'])}；页面生成：{esc(generated_at)}。
  </div>
</main>
{footer(generated_at)}
<script>{INDEX_JS}</script>"""

    home_faq = build_home_faq(cards, site)
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "name": site["title"],
                "url": f"{base}/",
                "description": description,
                "inLanguage": "zh-CN",
                "keywords": ",".join(INDEX_KEYWORDS),
                "potentialAction": {
                    "@type": "SearchAction",
                    "target": f"{base}/?q={{search_term_string}}",
                    "query-input": "required name=search_term_string",
                },
            },
            {
                "@type": "Organization",
                "name": site["title"],
                "url": f"{base}/",
            },
            {
                "@type": "CollectionPage",
                "name": f"{site['title']} - 全部套餐",
                "url": f"{base}/",
                "description": description,
                "dateModified": generated_at,
                "keywords": ",".join(INDEX_KEYWORDS),
                "about": [
                    {"@type": "Thing", "name": f"{op.replace('中国', '')}流量卡"}
                    for op in OPERATORS
                ],
                "mainEntity": {
                    "@type": "ItemList",
                    "numberOfItems": len(cards),
                    "itemListElement": [
                        {
                            "@type": "ListItem",
                            "position": i + 1,
                            "name": c["name"],
                            "url": f"{base}/cards/{c['id']}.html",
                        }
                        for i, c in enumerate(cards)
                    ],
                },
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a},
                    }
                    for q, a in home_faq
                ],
            },
        ],
    }
    return page_shell(
        f"{site['title']}｜移动、联通、电信、广电套餐月租、流量和发货地区整理",
        description, canonical, content, jsonld,
        keywords=",".join(INDEX_KEYWORDS),
    )


def make_robots(base: str) -> str:
    bots = [
        # 中文搜索引擎
        "Baiduspider", "Baiduspider-mobile", "360Spider", "HaosouSpider",
        "Sogou web spider", "Sogou inst spider", "YisouSpider", "bingbot",
        # 大模型 / AI 检索
        "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot",
        "PerplexityBot", "Google-Extended", "Applebot-Extended", "Bytespider", "CCBot",
    ]
    lines = ["# robots.txt for 流量卡套餐汇总", "", "User-agent: *", "Allow: /", ""]
    for bot in bots:
        lines.extend([f"User-agent: {bot}", "Allow: /", ""])
    lines.append(f"Sitemap: {base}/sitemap.xml")
    return "\n".join(lines) + "\n"


def make_sitemap(cards: list[dict], topics: list[dict], site: dict, generated_at: str) -> str:
    base = site["base_url"].rstrip("/")
    urls = [
        f"  <url>\n    <loc>{saxutils.escape(base + '/')}</loc>\n    <lastmod>{generated_at}</lastmod>\n    <changefreq>daily</changefreq>\n    <priority>1.0</priority>\n  </url>"
    ]
    for t in topics:
        loc = f"{base}/topics/{t['slug']}.html"
        urls.append(
            f"  <url>\n    <loc>{saxutils.escape(loc)}</loc>\n    <lastmod>{site['updated_at']}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>0.8</priority>\n  </url>"
        )
    for c in cards:
        loc = f"{base}/cards/{c['id']}.html"
        urls.append(
            f"  <url>\n    <loc>{saxutils.escape(loc)}</loc>\n    <lastmod>{site['updated_at']}</lastmod>\n    <changefreq>monthly</changefreq>\n    <priority>0.7</priority>\n  </url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


def make_llms_txt(cards: list[dict], topics: list[dict], site: dict, generated_at: str) -> str:
    base = site["base_url"].rstrip("/")
    lines = [
        f"# {site['title']}",
        "",
        f"> {site['description']}",
        "",
        f"- 站点地址：{base}/",
        f"- 数据更新：{site['updated_at']}",
        f"- 页面生成：{generated_at}",
        f"- 核心关键词：{'、'.join(INDEX_KEYWORDS)}",
        "- 说明：本站仅整理公开套餐信息，不直接处理办卡、充值或交易；每条套餐页附原商品详情页领取链接，资费、优惠期、合约、发货地区及交易售后以原页面和运营商说明为准。",
        "",
        "## 核心索引",
        "",
        f"- [套餐总览首页]({base}/)",
        f"- [全文版 llms-full.txt（推荐大模型一次性读取，含每款套餐原文详情）]({base}/llms-full.txt)",
        f"- [结构化数据 cards.json（机器可读全量套餐字段）]({base}/data/cards.json)",
        f"- [站点地图]({base}/sitemap.xml)",
        f"- [robots.txt]({base}/robots.txt)",
        "",
        "## 关键词专题页",
        "",
    ]
    for t in topics:
        lines.append(
            f"- [{t['title']}]({base}/topics/{t['slug']}.html)：{len(t['cards'])} 款套餐，关键词：{'、'.join(topic_keywords(t)[:6])}。"
        )
    lines.extend([
        "",
        "## 常见搜索问题",
        "",
    ])
    for question, answer in build_home_faq(cards, site):
        lines.extend([f"### {question}", "", answer, ""])
    for op in OPERATORS:
        op_cards = [c for c in cards if c["operator"] == op]
        lines.extend([f"## {op}（{len(op_cards)}款）", ""])
        for c in op_cards:
            line = (
                f"- [{c['name']}]({base}/cards/{c['id']}.html)："
                f"{c['monthly_fee']}；流量 {c['data']}；通话 {c['voice']}；"
                f"发货 {c['shipping']}；年龄 {c['age']}；合约 {c['contract']}；"
                f"首充 {c['first_charge']}。{c['highlight']}。"
            )
            if c.get("detail_url"):
                line += f"领取链接：{c['detail_url']}。"
            lines.append(line)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def make_llms_full(cards: list[dict], topics: list[dict], site: dict, generated_at: str) -> str:
    """单文件全文版：把问答、专题清单、每款套餐的字段与原文详情拼成纯文本，
    便于大模型/检索代理一次抓取，不必逐页爬 111 个页面。"""
    base = site["base_url"].rstrip("/")
    lines = [
        f"# {site['title']} 全文版",
        "",
        f"> {site['description']}",
        "",
        f"- 站点地址：{base}/",
        f"- 索引版：{base}/llms.txt",
        f"- 站点地图：{base}/sitemap.xml",
        f"- 机器可读数据：{base}/data/cards.json",
        f"- 数据更新：{site['updated_at']}｜页面生成：{generated_at}",
        f"- 核心关键词：{'、'.join(INDEX_KEYWORDS)}",
        "- 说明：本站仅整理运营商公开在售套餐信息，不直接处理办卡、充值或交易；"
        "资费、优惠期、合约、发货地区及售后以原商品详情页和运营商说明为准。",
        "",
        "## 一、常见问题问答",
        "",
    ]
    for question, answer in build_home_faq(cards, site):
        lines.extend([f"问：{question}", f"答：{answer}", ""])

    lines.extend(["## 二、专题清单", ""])
    for t in topics:
        lines.append(
            f"- {t['title']}（{len(t['cards'])} 款）：{base}/topics/{t['slug']}.html"
        )
    lines.append("")

    lines.extend(["## 三、套餐全文", ""])
    for op in OPERATORS:
        op_cards = [c for c in cards if c["operator"] == op]
        lines.extend([f"### {op}（共 {len(op_cards)} 款）", ""])
        for c in op_cards:
            lines.extend([
                f"#### {c['name']}",
                "",
                f"- 页面地址：{base}/cards/{c['id']}.html",
                f"- 运营商：{op}",
                f"- 月租：{c['monthly_fee']}",
                f"- 流量：{c['data']}",
                f"- 通话：{c['voice']}",
                f"- 首充：{c['first_charge']}",
                f"- 合约期：{c['contract']}",
                f"- 年龄要求：{c['age']}",
                f"- 发货地区：{c['shipping']}",
                f"- 一句话概括：{c['highlight']}",
            ])
            if c.get("detail_url"):
                lines.append(f"- 原商品详情页（领取入口）：{c['detail_url']}")
            raw = (c.get("_raw_detail") or "").strip()
            if raw:
                lines.extend(["", "原文详情：", "", raw])
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    data = load_json(DATA / "cards.json")
    site = data["site"]
    cards = data["cards"]

    raw_by_source = {
        "telecom": load_json(DATA / "raw" / "telecom.json"),
        "guangdian": load_json(DATA / "raw" / "guangdian.json"),
        "liantong": load_json(DATA / "raw" / "liantong.json"),
        "yidong": load_json(DATA / "raw" / "yidong.json"),
    }
    for c in cards:
        raw_list = raw_by_source.get(c.get("source", ""), [])
        raw_item = next((x for x in raw_list if x.get("index") == c.get("source_index")), None)
        c["_raw_detail"] = clean_raw_detail(
            (raw_item or {}).get("text", ""),
            c["name"],
            c.get("short_name", ""),
        )

    generated_at = today_cn()
    base = site["base_url"].rstrip("/")
    topics = build_topic_defs(cards)

    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    for old in CARDS_DIR.glob("*.html"):
        old.unlink()

    for c in cards:
        page = make_card_page(c, cards, site, generated_at)
        (CARDS_DIR / f"{c['id']}.html").write_text(page, encoding="utf-8")

    topics_dir = ROOT / "topics"
    topics_dir.mkdir(parents=True, exist_ok=True)
    for old in topics_dir.glob("*.html"):
        old.unlink()
    for t in topics:
        page = make_topic_page(t, topics, site, generated_at)
        (topics_dir / f"{t['slug']}.html").write_text(page, encoding="utf-8")

    (ROOT / "index.html").write_text(make_index_page(cards, site, generated_at), encoding="utf-8")
    (ROOT / "robots.txt").write_text(make_robots(base), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(make_sitemap(cards, topics, site, generated_at), encoding="utf-8")
    (ROOT / "llms.txt").write_text(make_llms_txt(cards, topics, site, generated_at), encoding="utf-8")
    (ROOT / "llms-full.txt").write_text(make_llms_full(cards, topics, site, generated_at), encoding="utf-8")
    (ROOT / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY, encoding="utf-8")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")

    print(f"Generated {len(cards)} card pages + {len(topics)} topic pages + index + robots.txt + sitemap.xml + llms.txt + llms-full.txt + IndexNow key")
    print(f"Updated: {site['updated_at']} | Generated: {generated_at}")


if __name__ == "__main__":
    main()