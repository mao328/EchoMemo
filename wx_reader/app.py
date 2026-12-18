import hashlib
import json
import os
import re
import sys
import threading
import sqlite3
from contextlib import closing
from collections import Counter
from exporter import FORMATS, filename, matching, write_export
from sync_ui import ROOT, OUTPUT, ensure_service, save, update


def folder(key):
    if not re.fullmatch("[0-9a-f]{20}", key):
        raise ValueError("会话标识无效")
    return OUTPUT / key


class Library:
    def __init__(self):
        self._online = {}
        self._lock = threading.RLock()
        self._queue = []
        self._active = None
        self._results = {}
        self._version = 0
        self._worker = None
        self._stop = threading.Event()
        self._status = {}
        self._cache = None

    def connect(self):
        sessions = ensure_service(lambda _: None)
        self._online = {hashlib.sha256(s["username"].encode()).hexdigest()[:20]: s for s in sessions}
        return [dict(key=k, name=s["chat"] or s["username"], group=s["is_group"],
                     date=s.get("time", ""), uid=s["username"]) for k, s in self._online.items()]

    def archives(self):
        result = []
        for path in OUTPUT.glob("*/messages.json"):
            key = path.parent.name
            if not re.fullmatch("[0-9a-f]{20}", key):
                continue
            try:
                with path.open(encoding="utf8") as file:
                    first, _ = json.JSONDecoder().raw_decode(file.read(65536).lstrip()[1:].lstrip())
                name = first.get("chat")
            except (ValueError, OSError, AttributeError):
                name = None
            result.append(dict(key=key, name=name or "本地会话 "+key[:6]))
        return result

    def _rows(self, key):
        path = folder(key) / "messages.json"
        if not path.is_file():
            return []
        stamp = (key, path.stat().st_mtime_ns)
        cache = self._cache
        if cache and cache[0] == stamp:
            return cache[1]
        rows = json.loads(path.read_text(encoding="utf8"))
        self._cache = stamp, rows
        return rows

    def read(self, key, term="", page=0):
        rows = self._rows(key)
        hits = matching(rows, term)
        end = max(0, len(hits)-page*60)
        months = Counter(r["time"][:7] for r in rows)
        return dict(count=len(rows), total=len(hits), start=rows[0]["time"][:10] if rows else "",
                    end=rows[-1]["time"][:10] if rows else "", months=sorted(months.items())[-24:],
                    messages=[{k:r[k] for k in ("sender","time","content","type")} for r in reversed(hits[max(0,end-60):end])])

    def export(self, key, fmt, term=""):
        import webview
        if fmt not in FORMATS:
            raise ValueError("不支持的格式")
        rows = matching(self._rows(key), term)
        if not rows:
            raise ValueError("没有可导出的消息")
        selected = window.create_file_dialog(webview.FileDialog.SAVE,
            save_filename=filename(rows[0].get("chat") or key, fmt),
            file_types=(f"{fmt.upper()} (*.{fmt})",))
        if not selected:
            return None
        path = Path(selected[0]).resolve()
        if path.is_relative_to(OUTPUT.resolve()):
            raise ValueError("请选择存档目录以外的位置，避免覆盖原记录")
        write_export(path, rows, fmt)
        return dict(count=len(rows), path=str(path))

    def open_folder(self, key):
        path = folder(key) if key else OUTPUT
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(path)

    def sync(self, keys):
        with self._lock:
            for key in ([keys] if isinstance(keys, str) else keys):
                if key in self._online and key != self._active and key not in self._queue:
                    self._queue.append(key)
                    self._results.pop(key, None)
            if self._worker is None:
                self._worker = threading.Thread(target=self._run, daemon=True)
                self._worker.start()
            return self.poll()

    def cancel(self, key):
        with self._lock:
            if key == self._active:
                self._stop.set()
            else:
                if key in self._queue:
                    self._queue.remove(key)
                self._results[key] = "已停止"
            return self.poll()

    def poll(self):
        with self._lock:
            return dict(key=self._active, queue=self._queue.copy(),
                        results=self._results.copy(), version=self._version,
                        text=self._status.get("text",""))

    def _run(self):
        while True:
            with self._lock:
                if not self._queue:
                    self._worker = None
                    return
                key = self._queue.pop(0)
                self._active = key
                self._stop.clear()
                self._status = dict(text="正在核对历史记录")
            changed = False
            try:
                uid = self._online[key]["username"]
                rows = self._rows(key)
                # Manual runs also repair older archives produced by offset paging.
                db = folder(key) / "progress.sqlite"
                db.parent.mkdir(exist_ok=True, parents=True)
                with closing(sqlite3.connect(db)) as checkpoint:
                    new = update(uid, [], self._stop,
                                 lambda text: self._status.update(text=text), checkpoint)
                if rows and not self._stop.is_set():
                    known = {(r["timestamp"],r["local_id"]):r for r in rows}
                    known.update({(r["timestamp"],r["local_id"]):r for r in new})
                    new = [known[k] for k in sorted(known)]
                if not self._stop.is_set():
                    if new != rows:
                        save(folder(key),new)
                        changed = True
                    db.unlink(missing_ok=True)
                    result = f"已保存 {len(new):,} 条" if new else "暂无消息"
            except Exception as exc:
                result = "失败 · " + str(exc)[:85]
            with self._lock:
                if changed:
                    self._version += 1
                if self._stop.is_set():
                    result = "已停止"
                self._results[key] = result
                self._active = None
                self._status = {}


if __name__ == "__main__":
    if not getattr(sys, "frozen", False):
        sys.path.insert(0, str(ROOT / ".deps"))
    import webview
    api = Library()
    window = webview.create_window("拾语 · EchoMemo", str(ROOT / "dist/index.html"),
                                   js_api=api, width=1220, height=810, min_size=(940,640),
                                   background_color="#f6f8f7")
    webview.start(gui="edgechromium")


