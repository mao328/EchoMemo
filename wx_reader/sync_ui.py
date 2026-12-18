import hashlib
import http.client
import json
import os
import sys
import subprocess
from pathlib import Path
from queue import Queue, Empty
from threading import Thread, Event
import time


from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
OUTPUT = (Path(sys.executable).parent / "wx_reader" if getattr(sys, "frozen", False) else ROOT) / "parsed"
PAGE = 500
CHATLOG = OUTPUT.parent.parent / "chatlog_alpha" / "bin" / "chatlog-alpha.exe"


def ensure_service(progress):
    def sessions():
        return request("sessions", limit=5000)["sessions"] or []

    try:
        return sessions()
    except ConnectionRefusedError:
        pass
    processes = subprocess.check_output(
        [str(Path(os.environ["SystemRoot"]) / "System32" / "tasklist.exe"),
         "/FI", "IMAGENAME eq chatlog-alpha.exe", "/FO", "CSV", "/NH"],
        creationflags=subprocess.CREATE_NO_WINDOW)
    if b'"chatlog-alpha.exe"' not in processes.lower():
        if not CHATLOG.is_file():
            raise FileNotFoundError(f"找不到 {CHATLOG}，请保留项目目录结构")
        progress("正在启动 Chatlog Alpha…")
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        # The console UI requires console handles even when only using its HTTP API.
        info.wShowWindow = subprocess.SW_HIDE
        subprocess.Popen([str(CHATLOG)], cwd=CHATLOG.parent, startupinfo=info,
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
    progress("正在等待 Chatlog Alpha 的本地 HTTP 服务…")
    for _ in range(30):
        time.sleep(1)
        try:
            return sessions()
        except ConnectionRefusedError:
            continue
    raise ConnectionRefusedError()


def request(endpoint, **params):
    client = http.client.HTTPConnection("127.0.0.1", 5030, timeout=60)
    try:
        client.request("GET", "/api/v1/" + endpoint + "?" + urlencode(dict(params, format="json")))
        reply = client.getresponse()
        if reply.status != 200:
            raise ValueError(f"本地服务返回 HTTP {reply.status}")
        return json.load(reply)
    finally:
        client.close()


def update(chat, rows, stop, progress, checkpoint=None):
    # Re-read the boundary second to catch messages with identical timestamps.
    since = max((r["timestamp"] for r in rows), default=1)
    until = int(time.time())
    # The server selects the newest N rows before sorting ascending.
    # Only trust a complete time interval, never page across a moving prefix.
    merged = {(r["timestamp"], r["local_id"]): r for r in rows}
    count = 0
    if checkpoint is not None:
        checkpoint.execute("CREATE TABLE IF NOT EXISTS chunks (last_second INTEGER PRIMARY KEY, data TEXT)")
        for last, data in checkpoint.execute("SELECT last_second,data FROM chunks ORDER BY last_second"):
            for item in json.loads(data):
                merged[item["timestamp"],item["local_id"]] = item
            since = last + 1
        count = len(merged)
        if count:
            progress(f"从断点继续 · 已核对 {count:,} 条")
    pending = [(since, until, 1500)] if since <= until else []
    while pending and not stop.is_set():
        start, end, limit = pending.pop()
        for attempt in range(4):
            try:
                page = request("history", chat=chat, since=start, until=end, offset=0, limit=limit)
                break
            except (ConnectionError, TimeoutError, http.client.IncompleteRead):
                if attempt == 3:
                    raise ConnectionError("本地服务中断，请恢复服务后重新加入队列")
                progress(f"连接中断，重试 {attempt+1}/3")
                if stop.wait(2**attempt):
                    return rows
        if page.get("username") and page["username"] != chat:
            raise ValueError("返回的会话与选择不一致")
        batch = page["messages"] or []
        if len(batch) >= min(page.get("limit") or limit, limit):
            if start == end:
                if limit >= 50000:
                    raise ValueError("单秒消息超出接口限制，已保留原存档")
                pending.append((start, end, min(limit * 2, 50000)))
            else:
                mid = (start + end) // 2
                pending.extend([(mid+1, end, limit), (start, mid, limit)])
            progress(f"正在分段读取 · 已核对 {count:,} 条")
            continue
        occurrences = {}
        chunk = []
        for r in batch:
            if not start <= r["timestamp"] <= end:
                raise ValueError("服务返回了时间范围以外的消息")
            stamp = r["timestamp"]
            row = dict(timestamp=stamp, sender=r.get("sender") or "未知发送人",
                       time=r.get("time") or time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp)),
                       content=r.get("content") or "", type=r.get("type") or r.get("media_type") or "非文本消息")
            lid = r.get("local_id")
            if lid is None:
                # Stable fallback for records where the API omits a zero ID.
                identity = json.dumps(row, sort_keys=True)
                occurrences[identity] = occurrences.get(identity, 0) + 1
                lid = -int(hashlib.sha256((identity+str(occurrences[identity])).encode()).hexdigest()[:13],16)
            row["local_id"] = lid
            row.update(chat=page.get("chat") or chat, source="chatlog_alpha")
            merged[(stamp, lid)] = row
            chunk.append(row)
        if checkpoint is not None:
            # Intervals are consumed oldest first. Commit data and cursor together.
            with checkpoint:
                checkpoint.execute("INSERT OR REPLACE INTO chunks VALUES (?,?)",
                                   (end, json.dumps(chunk, ensure_ascii=False)))
        count += len(batch)
        progress(f"已核对 {count:,} 条")
    if stop.is_set():
        return rows
    return sorted(merged.values(), key=lambda r: (r["timestamp"],r["local_id"]))


def save(folder, rows):
    folder.mkdir(parents=True, exist_ok=True)
    data = json.dumps(rows, ensure_ascii=False)
    html = (ROOT / "viewer.html").read_text(encoding="utf8").replace("__DATA__", data.replace("<", r"\u003c"))
    for name, body in (("index.html", html), ("messages.json", data)):
        tmp = folder / (name + f".{os.getpid()}.tmp")
        tmp.write_text(body, encoding="utf8")
        tmp.replace(folder / name)


if __name__ == "__main__":
    from desk import run
    run()


