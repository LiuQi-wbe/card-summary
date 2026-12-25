#!/usr/bin/env python3
"""IndexNow 主动推送：把 sitemap.xml 里的全部 URL 提交给 IndexNow 端点，
由它分发给 Bing / Yandex / Seznam 等接入方（ChatGPT 搜索、Copilot 走 Bing 索引）。

无需账号、无需备案，只要求站点根目录存在同名密钥文件：
    https://<host>/<key>.txt 内容即为 key 本身。

用法：
    python3 scripts/indexnow_push.py            # 推全量（单次最多 10000 条）
    python3 scripts/indexnow_push.py --dry-run  # 只看会推哪些
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from generate import INDEXNOW_KEY  # noqa: E402

ENDPOINT = "https://api.indexnow.org/indexnow"


def sitemap_urls() -> list[str]:
    xml = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    return re.findall(r"<loc>(.*?)</loc>", xml)


def site_base() -> str:
    data = json.loads((ROOT / "data" / "cards.json").read_text(encoding="utf-8"))
    return data["site"]["base_url"].rstrip("/")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    base = site_base()
    host = re.sub(r"^https?://", "", base)
    urls = [u.replace("&amp;", "&") for u in sitemap_urls()]
    print(f"host={host} urls={len(urls)} key_file={base}/{INDEXNOW_KEY}.txt")

    if args.dry_run:
        for u in urls[:5]:
            print("  ", u)
        return 0

    payload = {
        "host": host,
        "key": INDEXNOW_KEY,
        "keyLocation": f"{base}/{INDEXNOW_KEY}.txt",
        "urlList": urls[:10000],
    }
    req = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            code = resp.status
            body = resp.read().decode("utf-8", "replace")[:400]
    except urllib.error.HTTPError as e:
        code = e.code
        body = e.read().decode("utf-8", "replace")[:400]

    # 200/202 表示已接收；400 参数错误；403 key 校验失败；422 URL 与 host 不匹配；429 频率限制
    print(f"status={code} body={body.strip()}")
    with (ROOT / "data" / "indexnow_push.log").open("a", encoding="utf-8") as f:
        from datetime import datetime
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} status={code} count={len(urls)} body={body.strip()}\n")
    return 0 if code in (200, 202) else 1


if __name__ == "__main__":
    raise SystemExit(main())
