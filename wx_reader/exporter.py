"""Export a snapshot of one local conversation, independently of the UI page."""
import csv
import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

FORMATS = ("txt", "csv", "json", "html", "md")


def matching(rows, term):
    needle = term.strip().casefold()
    if not needle:
        return rows
    return [r for r in rows if needle in " ".join(
        r.get(k) or "" for k in ("sender", "time", "content")).casefold()]


def filename(name, fmt):
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")[:64]
    return f"聊天记录-{clean or '会话'}.{fmt}"


def cell(value):
    text = str(value or "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def write_export(path, rows, fmt):
    if fmt not in FORMATS or path.suffix.lower() != "." + fmt:
        raise ValueError("请使用所选格式的文件扩展名")
    tmp = NamedTemporaryFile(mode="w", encoding="utf-8-sig" if fmt=="csv" else "utf8",
                             newline="", dir=path.parent, delete=False)
    try:
        with tmp as out:
            if fmt == "json":
                json.dump(rows, out, ensure_ascii=False, indent=2)
            elif fmt == "html":
                template = Path(__file__).with_name("viewer.html").read_text(encoding="utf8")
                data = json.dumps(rows, ensure_ascii=False).replace("<", r"\u003c")
                out.write(template.replace("__DATA__", data))
            elif fmt == "csv":
                writer = csv.writer(out)
                writer.writerow(["会话", "时间", "发送人", "类型", "正文"])
                for r in rows:
                    writer.writerow([cell(r.get(k)) for k in ("chat","time","sender","type","content")])
            else:
                for r in rows:
                    body = r.get("content") or f"［{r.get('type') or '非文本消息'}］"
                    line = f"[{r['time']}] {r['sender']}: {body}"
                    if fmt == "md":
                        line = "    " + "\n    ".join(line.splitlines()) + "\n"
                    out.write(line + "\n")
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
