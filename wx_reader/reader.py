"""Offline reader for chatlog exports and plaintext WeChat 4 SQLite files."""
import argparse
from collections import defaultdict, deque
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from contextlib import closing

HEADER = re.compile(r'^(?:(\[)|【)(\d{4}-\d\d-\d\d \d\d:\d\d(?::\d\d)?)'
                    r'(?(1)\] |】 ?)([^\n]*?)(?(1): |： ?)', re.M)


def read_text(path):
    text = path.read_text(encoding="utf-8-sig")
    headers = list(HEADER.finditer(text))
    if not headers or headers[0].start():
        raise ValueError("无法识别 TXT 消息头")
    for i, h in enumerate(headers):
        end = headers[i+1].start() if i+1 < len(headers) else len(text)
        yield dict(time=h[2], sender=h[3], content=text[h.end():end].removesuffix("\n"),
                   source="TXT")


def read_json(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, dict):
        data = data["messages"]
    for row in data:
        yield {**{k: row[k] for k in ("time", "sender", "content")},
               **{k: row[k] for k in ("username", "chat", "type", "local_id", "timestamp")
                  if k in row}, "source": "JSON"}


def combine(rows, extra):
    # Match individual occurrences, retaining intentional repeated messages.
    def key(row):
        return row["time"], row["sender"], row["content"].replace("\r\n", "\n")
    index = defaultdict(deque)
    for i, row in enumerate(rows):
        index[key(row)].append(i)
    for row in extra:
        candidates = index[key(row)]
        if candidates:
            rows[candidates.popleft()] = dict(row, source="TXT+JSON")
        else:
            rows.append(row)
    return rows


def read_db(path):
    with path.open("rb") as f:
        if f.read(16) != b"SQLite format 3\x00":
            raise ValueError("需要已解密的 SQLite 消息库")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        tables = [t for t, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
                  if re.fullmatch(r"Msg_[0-9a-f]{32}", t, re.I)]
        if not tables:
            raise ValueError("没有找到微信 4.x 消息表")
        names = dict(db.execute("SELECT rowid,user_name FROM Name2Id"))
        chats = {hashlib.md5(n.encode()).hexdigest(): n for n in names.values() if n}
        for table in tables:
            chat = chats.get(table[4:].lower(), table)
            query = f"""SELECT local_id, server_id, local_type, real_sender_id,
                        create_time, CAST(message_content AS BLOB)
                        FROM [{table}] ORDER BY sort_seq,local_id"""
            for lid, sid, kind, uid, ts, raw in db.execute(query):
                raw = raw or b""
                if raw.startswith(b"\x28\xb5\x2f\xfd"):
                    import zstandard
                    raw = zstandard.ZstdDecompressor().decompress(raw, max_output_size=33554432)
                content = raw.decode("utf8", errors="replace")
                sender = names.get(uid) or str(uid)
                if chat.endswith("@chatroom") and ":\n" in content:
                    sender, content = content.split(":\n", 1)
                yield dict(time=datetime.fromtimestamp(ts, timezone(timedelta(hours=8))).isoformat(" "),
                           sender=sender, chat=chat, local_id=lid, server_id=str(sid),
                           timestamp=ts, type=kind, content=content, source=path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="TXT / JSON / SQLite")
    parser.add_argument("--merge-json", type=Path, help="同一会话的 JSON 补充数据")
    parser.add_argument("-o", type=Path, default=Path("parsed"))
    args = parser.parse_args()
    reader = {".txt": read_text, ".json": read_json}.get(args.input.suffix.lower(), read_db)
    rows = list(reader(args.input))
    if args.merge_json:
        if reader != read_text:
            parser.error("--merge-json 仅适用于 TXT")
        combine(rows, read_json(args.merge_json))
    rows.sort(key=lambda row: row["time"])
    payload = json.dumps(rows, ensure_ascii=False, indent=2)
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf8")
    args.o.mkdir(parents=True, exist_ok=True)
    for name, value in [("messages.json", payload),
                        ("index.html", template.replace("__DATA__", payload.replace("<", r"\u003c")))]:
        target = args.o / name
        if target.resolve() in [p.resolve() for p in (args.input, args.merge_json) if p]:
            parser.error("禁止覆盖输入文件")
        target.write_text(value, encoding="utf8")
    print("消息数", len(rows), "跨文件匹配", sum(r["source"] == "TXT+JSON" for r in rows))


if __name__ == "__main__":
    main()
