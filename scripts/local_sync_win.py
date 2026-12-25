#!/usr/bin/env python3
"""Windows 本地每日同步：抓取套餐 → 生成静态站 → IndexNow / 百度推送 → 通过 GitHub API 提交。

为什么不用 git push：本机到 github.com:443 经常被重置，但 api.github.com 可以直连，
所以拉取（Git Data API 读 blob）和提交（blobs → tree → commit → ref）都走 REST API。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OWNER, REPO, BRANCH = "LiuQi-wbe", "card-summary", "main"
API = "https://api.github.com"
HOME = Path.home()
TOKEN_FILE = HOME / ".config" / "card-summary" / "github_token"
STATE_DIR = HOME / ".local" / "state" / "card-summary-sync"
LOG_FILE = STATE_DIR / "sync.log"
REMOTE_STATE = STATE_DIR / "remote_state.json"

EXCLUDE_DIRS = {"__pycache__", ".git"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}


def log(msg: str) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line)
    with LOG_FILE.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def api(method: str, path: str, payload=None, token: str | None = None, timeout: int = 90, ok=(200, 201)):
    url = path if path.startswith("http") else API + path
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "card-summary-local-sync",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                return resp.status, (json.loads(body) if body else None)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            if exc.code in ok:
                return exc.code, (json.loads(body) if body else None)
            last = f"HTTP {exc.code} {body[:300]}"
            if exc.code in (401, 403, 404, 422):
                break
        except Exception as exc:  # 网络抖动
            last = repr(exc)
        time.sleep(2 + attempt * 2)
    raise RuntimeError(f"API {method} {path} 失败: {last}")


def get_head(token: str) -> tuple[str, str, dict]:
    _, ref = api("GET", f"/repos/{OWNER}/{REPO}/git/ref/heads/{BRANCH}", token=token)
    commit = ref["object"]["sha"]
    _, c = api("GET", f"/repos/{OWNER}/{REPO}/git/commits/{commit}", token=token)
    tree_sha = c["tree"]["sha"]
    _, t = api("GET", f"/repos/{OWNER}/{REPO}/git/trees/{tree_sha}?recursive=1", token=token)
    blobs = {e["path"]: e["sha"] for e in t.get("tree", []) if e.get("type") == "blob"}
    return commit, tree_sha, blobs


def fetch_blob(sha: str, token: str) -> bytes:
    _, b = api("GET", f"/repos/{OWNER}/{REPO}/git/blobs/{sha}", token=token)
    return base64.b64decode(b["content"])


def load_state() -> dict:
    if REMOTE_STATE.exists():
        try:
            return json.loads(REMOTE_STATE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"commit": None, "blobs": {}}


def save_state(commit: str, blobs: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    REMOTE_STATE.write_text(
        json.dumps({"commit": commit, "blobs": blobs}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def sync_down(token: str) -> tuple[str, str, dict]:
    """把远端 main 的最新文件拉到本地；只下载变化过的 blob。"""
    commit, tree_sha, blobs = get_head(token)
    state = load_state()
    old = state.get("blobs", {})
    changed = [p for p, s in blobs.items() if old.get(p) != s]
    removed = [p for p in old if p not in blobs]

    if changed:
        with ThreadPoolExecutor(max_workers=8) as ex:
            contents = list(ex.map(lambda p: fetch_blob(blobs[p], token), changed))
        for p, data in zip(changed, contents):
            dest = ROOT / p
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    for p in removed:
        f = ROOT / p
        if f.exists():
            f.unlink()

    save_state(commit, blobs)
    log(f"同步远端完成: commit={commit[:7]} 新下载 {len(changed)} 个文件, 删除 {len(removed)} 个")
    return commit, tree_sha, blobs


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def scan_local() -> dict:
    out = {}
    for f in ROOT.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(ROOT)
        if set(rel.parts) & EXCLUDE_DIRS:
            continue
        if f.suffix.lower() in EXCLUDE_SUFFIX:
            continue
        out[rel.as_posix()] = git_blob_sha(f.read_bytes())
    return out


def run_script(name: str, allow_fail: bool = False) -> None:
    exe = sys.executable
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        r = subprocess.run(
            [exe, str(ROOT / "scripts" / name)],
            cwd=str(ROOT),
            capture_output=True,
            timeout=600,
            env=env,
        )
        out = (r.stdout or b"").decode("utf-8", "replace").strip()
        err = (r.stderr or b"").decode("utf-8", "replace").strip()
        tail = (out or err)[-600:].replace("\n", " | ")
        log(f"{name} exit={r.returncode} {tail}")
        if r.returncode != 0 and not allow_fail:
            raise RuntimeError(f"{name} 失败 exit={r.returncode}")
    except subprocess.TimeoutExpired:
        log(f"{name} 超时(600s)")
        if not allow_fail:
            raise


def push(token: str, local: dict) -> tuple[str, int, int] | None:
    """把本地和远端不同的文件打包成一次 commit 提交。冲突时重试（重读远端）。"""
    for attempt in range(3):
        commit, tree_sha, remote = get_head(token)
        to_add = sorted(p for p, s in local.items() if remote.get(p) != s)
        to_del = sorted(p for p in remote if p not in local)
        if not to_add and not to_del:
            log("无改动，不需要提交")
            return None

        def make_blob(p: str) -> tuple[str, str]:
            data = (ROOT / p).read_bytes()
            _, r = api(
                "POST",
                f"/repos/{OWNER}/{REPO}/git/blobs",
                {"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"},
                token=token,
            )
            return p, r["sha"]

        with ThreadPoolExecutor(max_workers=4) as ex:
            new = dict(ex.map(make_blob, to_add))

        entries = [{"path": p, "mode": "100644", "type": "blob", "sha": s} for p, s in new.items()]
        entries += [{"path": p, "mode": "100644", "type": "blob", "sha": None} for p in to_del]

        _, nt = api(
            "POST",
            f"/repos/{OWNER}/{REPO}/git/trees",
            {"base_tree": tree_sha, "tree": entries},
            token=token,
        )
        msg = f"chore: local crawl sync {datetime.now():%Y-%m-%d} (windows)"
        _, nc = api(
            "POST",
            f"/repos/{OWNER}/{REPO}/git/commits",
            {"message": msg, "tree": nt["sha"], "parents": [commit]},
            token=token,
        )
        try:
            api(
                "PATCH",
                f"/repos/{OWNER}/{REPO}/git/refs/heads/{BRANCH}",
                {"sha": nc["sha"], "force": False},
                token=token,
            )
        except RuntimeError as exc:
            log(f"更新 ref 失败(第{attempt + 1}次): {exc}")
            time.sleep(3)
            continue

        merged = {p: s for p, s in remote.items() if p not in to_del}
        merged.update(new)
        save_state(nc["sha"], merged)
        log(f"已提交 {nc['sha'][:7]}: 新增/修改 {len(to_add)} 个, 删除 {len(to_del)} 个")
        return nc["sha"], len(to_add), len(to_del)
    raise RuntimeError("提交多次冲突失败")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    log("=== 开始本地同步 (Windows) ===")
    if not TOKEN_FILE.exists():
        log(f"缺少 GitHub token 文件: {TOKEN_FILE}")
        return 1
    token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    if not token:
        log("GitHub token 为空")
        return 1

    try:
        sync_down(token)
        run_script("crawl.py")
        run_script("generate.py")
        run_script("indexnow_push.py", allow_fail=True)
        run_script("baidu_push.py", allow_fail=True)
        local = scan_local()
        result = push(token, local)
        log("=== 同步结束: " + ("推送完成 " + str(result[0][:7]) if result else "无改动") + " ===")
        return 0
    except Exception as exc:
        log(f"!!! 失败: {exc!r}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())