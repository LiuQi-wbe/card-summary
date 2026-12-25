#!/usr/bin/env python3
"""Crawl the shop package list and detail documents, then update local data.

What it updates:
  - data/cards.json                 structured fields + original detail links
  - data/raw/<source>.json          original detail text for every card
  - data/crawl_report.json          what changed in this run

It never places orders, logs in, or uses cookies. It only reads the public
list / document endpoints used by the shop's H5 page.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW_DIR = DATA / "raw"

AGENT_ID = "75bba74e419876502210db56129c38e0"
BASE_URL = "https://h5d.lianhengkj.com"
STORE_URL = f"https://ec.haomifi.com/#/pages/micro_store/index?agent_id={AGENT_ID}"
SHARE_ID = "1136424"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
    "Referer": "https://ec.haomifi.com/",
    "Accept": "application/json, text/plain, */*",
}
SOURCES = {
    "yidong": {"file": "yidong.json", "operator": "中国移动"},
    "liantong": {"file": "liantong.json", "operator": "中国联通"},
    "telecom": {"file": "telecom.json", "operator": "中国电信"},
    "guangdian": {"file": "guangdian.json", "operator": "中国广电"},
}
OPERATOR_TO_SOURCE = {v["operator"]: k for k, v in SOURCES.items()}
SKIP_TITLE_WORDS = ("代客下单", "下单链接", "测试卡", "下架", "已下架")
# 在售号卡少于这个数时，疑似店铺接口异常，本轮不做“下架移除”，防止误删全站
MIN_ACTIVE_FOR_PRUNE = 30


def today_cn() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def request_json(url: str, retries: int = 3, timeout: int = 20) -> dict:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "ignore")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("接口返回不是 JSON 对象")
            return data
        except Exception as exc:  # noqa: BLE001 - retry any fetch error
            last_err = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"请求失败: {url} ({last_err})")


def fetch_all_goods() -> list[dict]:
    """Fetch every page of the shop's package list."""
    items: list[dict] = []
    page = 1
    last_page = 1
    while page <= last_page:
        query = urllib.parse.urlencode({"agent_id": AGENT_ID, "page": page})
        data = request_json(f"{BASE_URL}/v11/micro_store_list/page_goods?{query}")
        rows = data.get("data") or []
        if page == 1:
            try:
                last_page = int(data.get("last_page") or 1)
            except (TypeError, ValueError):
                last_page = 1
            last_page = min(last_page, 100)
        if not rows:
            break
        items.extend(rows)
        if page >= last_page:
            break
        page += 1
        time.sleep(0.25)
    return items


def fetch_document(parent_goods_id: int | str) -> dict:
    """Fetch the detail document for a base/parent goods id."""
    query = urllib.parse.urlencode({
        "goods_id": parent_goods_id,
        "vs": "vs",
        "platform": "android",
        "source": "H5",
        "client_api_version": "/v11/",
        "appid": "__UNI__A23AF79",
        "versionName": "1.0.374",
        "versionCode": "10374",
        "appchannel": "self_1.0.374",
    })
    return request_json(f"{BASE_URL}/v11/other/goods_document?{query}")


class _TextParser(HTMLParser):
    BLOCK_TAGS = {
        "p", "div", "br", "li", "tr", "td", "th", "h1", "h2", "h3",
        "h4", "h5", "h6", "section", "article", "blockquote",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts).replace("\xa0", " ")
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.splitlines()]
        out: list[str] = []
        for line in lines:
            if line:
                out.append(line)
            elif out and out[-1] != "":
                out.append("")
        while out and out[-1] == "":
            out.pop()
        return "\n".join(out)


def html_to_text(value: object) -> str:
    if value is None:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    parser = _TextParser()
    try:
        parser.feed(s)
        parser.close()
        return parser.text()
    except Exception:  # noqa: BLE001 - fall back to tag stripping
        return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def clean_field(value: object) -> str:
    return html_to_text(value).strip()


def normalize_5g(value: object) -> str:
    text = clean_field(value)
    if text == "0":
        return "否"
    if text == "1":
        return "是"
    return text


def build_doc_text(item: dict, doc: dict) -> str:
    """Reconstruct readable detail text in the same style as the old raw files."""
    list_title = str(item.get("p_goods_name") or "").strip()
    title = clean_field(doc.get("title"))
    if not title or title == "1":
        title = list_title

    lines: list[str] = [title, "商品详情"]
    copy_title = clean_field(doc.get("copy_title"))
    copy_details = clean_field(doc.get("copy_details"))
    details = html_to_text(doc.get("details"))
    if copy_title:
        lines.extend(["产品特色", copy_title])
    if copy_details:
        lines.extend(["原套餐", copy_details])
    if details:
        lines.extend(["优惠详情", details])

    fields = [
        ("办卡年龄", doc.get("agent")),
        ("归属地", doc.get("top_level")),
        ("合约期", doc.get("contract_period")),
        ("快递方式", doc.get("delivery_method")),
        ("是否支持 5G", normalize_5g(doc.get("support_5G"))),
        ("激活方式", doc.get("activation_method")),
        ("充值链接", doc.get("recharge_link")),
        ("定向范围", doc.get("orientation_range")),
        ("激活流程", doc.get("activation")),
        ("温馨提示", doc.get("tips")),
        ("复机及注销方式", doc.get("restore")),
        ("不发货地区", doc.get("disable_address")),
    ]
    for label, value in fields:
        text = clean_field(value)
        if text:
            lines.extend([label, text])
    return "\n".join(lines).strip()


def placeholder_text(item: dict) -> str:
    cfg = item.get("config") or {}
    age = ""
    if item.get("age_min") is not None and item.get("age_max") is not None:
        age = f"{item.get('age_min')}-{item.get('age_max')}"
    return "\n".join([
        "商品名称",
        "商品详情",
        "产品特色",
        "暂无产品特色",
        "原套餐",
        "暂无原套餐信息",
        "优惠详情",
        "暂无优惠详情",
        "办卡年龄",
        age,
        "归属地",
        "收货地",
        "合约期",
        "无合约",
        "是否支持 5G",
        "-",
        "激活方式",
        "-",
        "定向范围",
        cfg.get("directional") and f"{cfg.get('directional')}G定向" or "全通用，无定向流量",
        "激活流程",
        "上门激活,请携带身份证遵循上门人员指导",
        "不发货地区",
    ])


def normalize_title(value: object) -> str:
    s = str(value or "")
    s = re.sub(r"【.*$", "", s)
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = s.replace(" ", "").replace("+会员权益", "").replace("会员权益", "")
    s = re.sub(r"^(G1|G2|N1|N2|N3|N)", "", s)
    s = re.sub(r"^(中国)?(移动|联通|电信|广电)", "", s)
    return s


def infer_operator(title: str) -> tuple[str, str]:
    if "移动" in title:
        return "中国移动", "yidong"
    if "联通" in title:
        return "中国联通", "liantong"
    if "电信" in title:
        return "中国电信", "telecom"
    if "广电" in title:
        return "中国广电", "guangdian"
    # 广电系套餐名经常不带“广电”两个字，例如“奔赴卡”“奔马卡”
    return "中国广电", "guangdian"


def derive_short_name(title: str) -> str:
    s = re.sub(r"【.*$", "", title).strip()
    s = re.sub(r"^(G1|G2|N1|N2|N3|N)", "", s)
    s = re.sub(r"^(中国)?(移动|联通|电信|广电)", "", s)
    m = re.match(r"([^\d+（(]+?卡)", s)
    if m:
        return m.group(1).strip()[:12]
    s = re.sub(r"\d.*$", "", s).strip()
    return s[:12] or title[:12]


def derive_region(shipping: str) -> str:
    s = re.sub(r"^(只发|发)", "", shipping or "").strip()
    s = re.split(r"[（(]", s)[0]
    s = s.split("/")[0]
    return s.strip() or "全国"


def format_num(value: object) -> str:
    num = float(value)
    return str(int(num)) if num.is_integer() else f"{num:g}"


def numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text or ""))


def charge_numbers(text: str) -> set[str]:
    """Normalize phrases like '2个100元' -> 200 before comparing amounts."""
    normalized = re.sub(
        r"(\d+)个(\d+)元",
        lambda m: str(int(m.group(1)) * int(m.group(2))),
        text or "",
    )
    return numbers_in(normalized)


def build_data_text(cfg: dict) -> str:
    current = str(cfg.get("current") or "").strip()
    directional = str(cfg.get("directional") or "").strip()
    if not current:
        return ""
    try:
        cur_n = float(current)
        dir_n = float(directional or 0)
    except ValueError:
        return ""
    parts = [f"{format_num(cur_n)}G通用"]
    if dir_n > 0:
        parts.append(f"{format_num(dir_n)}G定向（合计{format_num(cur_n + dir_n)}G）")
    return "+".join(parts) if len(parts) == 1 else f"{parts[0]}+{parts[1]}"


def extract_contract(doc: dict, text: str) -> str:
    value = str(doc.get("contract_period") or "").strip()
    if value and value not in {"-", "暂无"}:
        return value
    m = re.search(r"合约期\s*\n?\s*([^\n]+)", text)
    return m.group(1).strip() if m else "以原页面为准"


def extract_first_charge(cfg: dict, item: dict) -> str:
    return str(cfg.get("charge_description") or item.get("charge_description") or "").strip()


def doc_state(doc: dict) -> tuple[str, str]:
    """Return (detail_status, raw_status)."""
    details = doc.get("details")
    if isinstance(details, str) and details.strip():
        return "ok", "ok"
    if doc.get("msg") == "暂无数据":
        return "no_detail", "no_document"
    return "empty", "placeholder_empty"


def shipping_notes(text: str) -> str:
    """Keep only operationally important parenthetical notes (首充/上门/激活/物流/偏远/禁发)."""
    notes: list[str] = []
    for seg in re.findall(r"[（(]([^）)]+)[）)]", text or ""):
        for part in re.split(r"[；;]", seg):
            part = part.strip()
            if part and any(k in part for k in ("首充", "上门", "激活", "物流", "偏远", "禁发", "停发", "不发货", "新疆", "西藏")):
                if part not in notes:
                    notes.append(part)
    return f"（{'；'.join(notes)}）" if notes else ""


def merge_shipping(old: str, new: str) -> str:
    """Merge list shorthand with reviewed shipping notes without losing caveats."""
    old = (old or "").strip()
    new = (new or "").strip()
    if not old:
        return new
    if not new or old == new:
        return old
    if new in old:
        # Old text already includes the list region and often extra caveats.
        return old
    old_base = re.split(r"[（(]", old)[0].strip()
    notes = shipping_notes(old)
    if old_base and (new.startswith(old_base) or old_base in new):
        return new + notes
    if old.startswith(new):
        suffix = old[len(new):]
        if "（" in suffix or "(" in suffix or any(k in suffix for k in ("禁发", "停发", "偏远", "首充", "上门", "激活", "物流")):
            return old
        return new
    # Old text admits it lacks exact cities, or the list changed; use new + caveats.
    return new + notes


def update_existing_card(card: dict, item: dict, doc: dict, raw_item: dict, today: str,
                         changes: list[str], warnings: list[str]) -> None:
    """Sync what can be safely automated: original detail link, raw detail text,
    detail status, and empty summary fields. Human-reviewed summaries (promo
    price, traffic breakdown, shipping caveats, first-charge tiers) are kept
    intact because the shop's config fields frequently conflict with the
    product title/promo text.
    """
    cfg = item.get("config") or {}
    status, raw_status = doc_state(doc)
    old_status = card.get("detail_status")
    old_detail_url = card.get("detail_url") or ""
    new_detail_url = str(item.get("copy") or "").strip()
    if new_detail_url and old_detail_url != new_detail_url:
        changes.append(f"{card['id']}: 原详情页地址更新")
        card["detail_url"] = new_detail_url
    elif new_detail_url:
        card["detail_url"] = new_detail_url
    card["crawl_status"] = "ok"

    # 年龄：列表结构化字段，口径稳定
    if item.get("age_min") is not None and item.get("age_max") is not None:
        new_age = f"{item['age_min']}-{item['age_max']}岁"
        if not card.get("age"):
            card["age"] = new_age
        elif str(card.get("age")) != new_age:
            changes.append(f"{card['id']}: 年龄 {card.get('age')} -> {new_age}")
            card["age"] = new_age

    # 只在旧字段为空时用列表配置补齐，避免覆盖人工核实过的优惠口径
    if not card.get("shipping"):
        new_shipping = str(cfg.get("goods_subtitle") or "").strip()
        if new_shipping:
            card["shipping"] = new_shipping
            card["shipping_region"] = derive_region(new_shipping)
            changes.append(f"{card['id']}: 发货地区补全 -> {new_shipping}")
    if not card.get("shipping_region") and card.get("shipping"):
        card["shipping_region"] = derive_region(str(card["shipping"]))
    if not card.get("first_charge"):
        new_charge = extract_first_charge(cfg, item)
        if new_charge:
            card["first_charge"] = new_charge
            changes.append(f"{card['id']}: 首充说明补全")
    if not card.get("contract") and status == "ok":
        new_contract = extract_contract(doc, build_doc_text(item, doc))
        if new_contract and new_contract != "以原页面为准":
            card["contract"] = new_contract
            changes.append(f"{card['id']}: 合约期补全 -> {new_contract}")

    # 详情状态与原始详情文本
    raw_item["name"] = str(card.get("name") or "").replace(" ", "")
    raw_item["list_title"] = str(item.get("p_goods_name") or "").strip()
    raw_item["status"] = raw_status
    if status == "ok":
        raw_item["text"] = build_doc_text(item, doc)
    elif status == "no_detail":
        raw_item["text"] = ""
    else:
        if not raw_item.get("text"):
            raw_item["text"] = placeholder_text(item)
    if status != old_status:
        warnings.append(f"{card['id']}: 详情状态 {old_status} -> {status}")
    card["detail_status"] = status

def make_new_card(item: dict, doc: dict, raw_files: dict[str, list[dict]], today: str) -> tuple[dict, dict]:
    title = str(item.get("p_goods_name") or "").strip()
    operator, source = infer_operator(title)
    cfg = item.get("config") or {}
    status, raw_status = doc_state(doc)
    raw_list = raw_files[source]
    next_index = max([int(x.get("index", 0)) for x in raw_list] + [0]) + 1
    raw_text = build_doc_text(item, doc) if status == "ok" else ("" if status == "no_detail" else placeholder_text(item))
    raw_item = {
        "index": next_index,
        "name": title.replace(" ", ""),
        "list_title": title,
        "status": raw_status,
        "text": raw_text,
        "screenshots": [],
    }
    raw_list.append(raw_item)

    price_raw = cfg.get("current_monthly") or 0
    try:
        price = float(price_raw)
    except (TypeError, ValueError):
        price = 0
    current = str(cfg.get("current") or "").strip()
    directional = str(cfg.get("directional") or "0").strip()
    tel = str(cfg.get("telephone") or "0").strip()
    data_text = build_data_text(cfg) or (f"{current}G通用" if current else "以原页面为准")
    voice = "0分钟" if tel in {"", "0"} else f"{tel}分钟"
    shipping = str(cfg.get("goods_subtitle") or "").strip() or "以原页面为准"
    age = (
        f"{item.get('age_min')}-{item.get('age_max')}岁"
        if item.get("age_min") is not None and item.get("age_max") is not None
        else "以原页面为准"
    )
    first_charge = extract_first_charge(cfg, item) or "以原页面为准"
    highlight_bits = []
    if current:
        highlight_bits.append(f"{current}G通用流量")
    if directional and directional not in {"0", "0.0"}:
        highlight_bits.append(f"{directional}G定向流量")
    if tel not in {"", "0"}:
        highlight_bits.append(f"{tel}分钟通话")
    highlight = "，".join(highlight_bits) or "自动抓取收录，具体以原页面为准"
    card = {
        "id": f"{source}-auto-{item.get('goods_id')}",
        "operator": operator,
        "name": title,
        "short_name": derive_short_name(title),
        "monthly_fee": f"{format_num(price)}元/月" if price else "以原页面为准",
        "monthly_price": int(price) if price.is_integer() else price,
        "data": data_text,
        "voice": voice,
        "shipping": shipping,
        "shipping_region": derive_region(shipping),
        "age": age,
        "contract": extract_contract(doc, raw_text),
        "first_charge": first_charge,
        "highlight": highlight,
        "notes": ["信息由每日抓取脚本自动整理，具体资费、合约和发货范围以原商品详情页为准。"],
        "tags": ["自动收录"] + (["含定向流量"] if directional not in {"", "0", "0.0"} else []),
        "source": source,
        "source_index": next_index,
        "detail_status": status,
        "detail_url": str(item.get("copy") or "").strip(),
        "crawl_status": "ok",
    }
    return card, raw_item


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取店铺套餐并同步本地数据")
    parser.add_argument("--dry-run", action="store_true", help="只打印结果，不写入文件")
    args = parser.parse_args()

    today = today_cn()
    data = load_json(DATA / "cards.json")
    site = data["site"]
    cards: list[dict] = data["cards"]
    raw_files = {source: load_json(RAW_DIR / meta["file"]) for source, meta in SOURCES.items()}

    all_items = fetch_all_goods()
    active_items = [
        x for x in all_items
        if x.get("category_name") == "号卡"
        and str(x.get("micro_store_status", "1")) == "1"
        and x.get("p_goods_name")
        and not any(word in str(x.get("p_goods_name")) for word in SKIP_TITLE_WORDS)
    ]
    item_by_goods = {int(x["goods_id"]): x for x in active_items if x.get("goods_id")}

    # Match existing cards by their saved detail_url goods_id first.
    matched_item_ids: set[int] = set()
    card_to_item: dict[str, dict] = {}
    for card in cards:
        url = str(card.get("detail_url") or "")
        m = re.search(r"goods_id=(\d+)", url)
        if m and int(m.group(1)) in item_by_goods:
            item = item_by_goods[int(m.group(1))]
            card_to_item[card["id"]] = item
            matched_item_ids.add(int(item["goods_id"]))

    # Fallback matching by normalized title for cards whose link is missing/old.
    by_norm: dict[str, list[dict]] = {}
    for item in active_items:
        by_norm.setdefault(normalize_title(item.get("p_goods_name")), []).append(item)
    for card in cards:
        if card["id"] in card_to_item:
            continue
        raw_list = raw_files[card.get("source", "")]
        raw_item = next((x for x in raw_list if x.get("index") == card.get("source_index")), {})
        candidates_titles = [card.get("name"), raw_item.get("list_title"), raw_item.get("name")]
        found = None
        for title in candidates_titles:
            if not title:
                continue
            cand = [x for x in by_norm.get(normalize_title(title), []) if int(x["goods_id"]) not in matched_item_ids]
            if cand:
                found = cand[0]
                break
        if found:
            card_to_item[card["id"]] = found
            matched_item_ids.add(int(found["goods_id"]))

    changes: list[str] = []
    warnings: list[str] = []
    missing_cards: list[str] = []

    # Fetch detail documents only once per parent id.
    doc_cache: dict[int, dict] = {}
    def get_doc(item: dict) -> dict:
        parent_id = int(item.get("parent_goods_id") or item.get("goods_id"))
        if parent_id not in doc_cache:
            doc_cache[parent_id] = fetch_document(parent_id)
            time.sleep(0.12)
        return doc_cache[parent_id]

    # Update existing cards.
    # 规则：店铺里还能找到的 → 保留并更新；新出现的 → 按最新抓取值新增；
    # 店铺里已经没有的（下架/删除）→ 从 data/cards.json 里移除，网站对应页面随之消失。
    prune_missing = len(active_items) >= MIN_ACTIVE_FOR_PRUNE
    removed_cards: list[dict] = []
    removed_ids: set[str] = set()
    for card in cards:
        source = card.get("source", "")
        raw_list = raw_files.get(source, [])
        raw_item = next((x for x in raw_list if x.get("index") == card.get("source_index")), None)
        if raw_item is None:
            warnings.append(f"{card['id']}: 找不到 raw 记录，创建新记录")
            next_index = max([int(x.get("index", 0)) for x in raw_list] + [0]) + 1
            raw_item = {"index": next_index, "name": card.get("name", ""), "text": "", "screenshots": []}
            raw_list.append(raw_item)
            card["source_index"] = next_index
        item = card_to_item.get(card["id"])
        if not item:
            missing_cards.append(card["id"])
            if prune_missing:
                removed_ids.add(card["id"])
                removed_cards.append({"id": card["id"], "name": card.get("name", "")})
                raw_list[:] = [x for x in raw_list if x.get("index") != card.get("source_index")]
                changes.append(f"下架移除: {card.get('name', '')} ({card['id']})")
            else:
                card["crawl_status"] = "missing"
                card["detail_url"] = ""
                raw_item["status"] = raw_item.get("status") or "no_document"
                warnings.append(
                    f"{card['id']}: 在售号卡仅 {len(active_items)} 条（<{MIN_ACTIVE_FOR_PRUNE}），疑似接口异常，本轮暂不移除"
                )
            continue
        doc = get_doc(item)
        update_existing_card(card, item, doc, raw_item, today, changes, warnings)

    if removed_ids:
        cards = [c for c in cards if c["id"] not in removed_ids]
        data["cards"] = cards

    # Add genuinely new cards (skip duplicate base names and internal links).
    existing_base = {normalize_title(c.get("name")) for c in cards}
    new_cards: list[dict] = []
    for item in active_items:
        if int(item["goods_id"]) in matched_item_ids:
            continue
        title = str(item.get("p_goods_name") or "")
        base = normalize_title(title)
        if not base or base in existing_base:
            continue
        # Skip G1/G2/N variants that duplicate each other: prefer the first encountered.
        doc = get_doc(item)
        card, _ = make_new_card(item, doc, raw_files, today)
        cards.append(card)
        existing_base.add(base)
        matched_item_ids.add(int(item["goods_id"]))
        new_cards.append(card)
        changes.append(f"新增套餐: {card['name']} ({card['id']})")

    # Update site metadata.
    old_updated = site.get("updated_at")
    site["updated_at"] = today
    site["store_url"] = STORE_URL
    site["source_note"] = (
        f"信息整理自公开商品详情页（每日自动抓取更新，最近更新 {today}），"
        "仅供信息参考；领取、办理和交易请以原商品详情页及运营商说明为准。"
    )
    if old_updated != today:
        changes.append(f"数据更新日期: {old_updated} -> {today}")

    report = {
        "checked_at": today,
        "list_total": len(all_items),
        "active_haoka": len(active_items),
        "matched_cards": len(card_to_item),
        "cards_total": len(cards),
        "missing_cards": missing_cards,
        "removed_cards": [c["id"] for c in removed_cards],
        "new_cards": [c["id"] for c in new_cards],
        "changes_count": len(changes),
        "changes": changes[:200],
        "warnings": warnings[:100],
    }

    if not args.dry_run:
        save_json(DATA / "cards.json", data)
        for source, meta in SOURCES.items():
            save_json(RAW_DIR / meta["file"], raw_files[source])
        save_json(DATA / "crawl_report.json", report)
        print(
            f"Updated data: {len(changes)} changes, {len(new_cards)} new cards, "
            f"{len(removed_cards)} removed cards, {len(cards)} cards on site"
        )
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))

    if missing_cards:
        print("Missing cards:", ", ".join(missing_cards))


if __name__ == "__main__":
    main()