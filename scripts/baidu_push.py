#!/usr/bin/env python3
"""把 sitemap 里的网址按配额推送给百度普通收录接口。

- 只推送尚未成功推送过的网址（状态记在 data/baidu_pushed.json）
- 每次最多尝试 BATCH 条，遇到 over quota 立即停止
- 结果追加写入 data/baidu_push.log，并打印一句摘要供定时任务汇报
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITEMAP = ROOT / "sitemap.xml"
STATE = ROOT / "data" / "baidu_pushed.json"
LOG = ROOT / "data" / "baidu_push.log"
TOKEN_FILE = Path.home() / ".config" / "card-summary" / "baidu_token"

SITE = "https://taocanmao.pw"
BATCH = 10


def load_state() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"pushed": [], "last_run": None, "last_result": None}


def save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sitemap_urls() -> list[str]:
    xml = SITEMAP.read_text(encoding="utf-8")
    return re.findall(r"<loc>(.*?)</loc>", xml)


def push(urls: list[str], token: str) -> tuple[int, dict | str]:
    endpoint = f"http://data.zz.baidu.com/urls?site={SITE}&token={token}"
    data = "\n".join(urls).encode("utf-8")
    req = urllib.request.Request(endpoint, data=data, headers={"Content-Type": "text/plain"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(body)
            except json.JSONDecodeError:
                return resp.status, body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, body
    except Exception as exc:  # 网络异常
        return 0, repr(exc)


def main() -> int:
    token = TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.exists() else ""
    if not token:
        print("缺少百度推送 token，跳过")
        return 1

    state = load_state()
    done = set(state.get("pushed", []))
    all_urls = sitemap_urls()
    pending = [u for u in all_urls if u not in done]

    if not pending:
        state["last_run"] = time.strftime("%Y-%m-%d %H:%M:%S")
        state["last_result"] = "全部已推送"
        save_state(state)
        print(f"百度推送：{len(all_urls)} 条网址此前已全部推送成功，今天无需再推")
        return 0

    todo = pending[:BATCH]
    status, result = push(todo, token)

    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} status={status} result={json.dumps(result, ensure_ascii=False) if isinstance(result, dict) else result}"
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")

    success = result.get("success") if isinstance(result, dict) else None
    if success:
        state["pushed"] = sorted(done | set(todo[:success]))
        state["last_result"] = f"成功 {success} 条，剩余待推 {len(all_urls) - len(state['pushed'])} 条"
        print(f"百度推送：本次成功 {success} 条，累计已推 {len(state['pushed'])}/{len(all_urls)} 条")
    else:
        msg = result.get("message") if isinstance(result, dict) else str(result)
        state["last_result"] = f"未成功（{msg}）"
        print(f"百度推送：本次未成功，接口返回 {msg}；待推 {len(pending)} 条，明天再试")

    state["last_run"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_state(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
