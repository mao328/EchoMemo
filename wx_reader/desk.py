import tkinter as tk
from tkinter import ttk
import json
import hashlib
import os
import time
from threading import Thread, Event
from queue import Queue, Empty
from sync_ui import OUTPUT, ensure_service, update, save

INK, GRAY, GREEN, MINT = "#153831", "#637873", "#08785e", "#ddf4ea"
WHITE, BG = "#ffffff", "#f2f6f5"
FONT = "Microsoft YaHei UI"


def label(parent, text, size=10, color=INK, bold=False, **kw):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color,
                    font=(FONT, size, "bold" if bold else "normal"), **kw)


def button(parent, title, action, primary=False):
    return tk.Button(parent, text=title, command=action, font=(FONT, 10, "bold"),
                     bg=GREEN if primary else BG, fg=WHITE if primary else GREEN,
                     activebackground=MINT, activeforeground=INK, relief="flat",
                     bd=0, padx=14, pady=8, cursor="hand2")


def key_for(chat):
    return hashlib.sha256(chat.encode()).hexdigest()[:20]


def archive(folder):
    file = folder / "messages.json"
    meta = folder / "summary.json"
    if meta.exists() and meta.stat().st_mtime_ns >= file.stat().st_mtime_ns:
        return json.loads(meta.read_text(encoding="utf8"))
    records = json.loads(file.read_text(encoding="utf8"))
    if not records:
        return None
    return summary(records, file.stat().st_mtime)


def summary(rows, stamp):
    return dict(name=rows[-1].get("chat") or "本地记录", count=len(rows),
                start=rows[0]["time"][:10], end=rows[-1]["time"][:10],
                saved=time.strftime("%m-%d %H:%M", time.localtime(stamp)),
                preview=[[r["sender"], r["time"], (r["content"] or "［非文本消息］")[:160]]
                         for r in rows[-6:]])


class Desk:
    def __init__(self, win):
        self.win = win
        win.title("微信记录  /  本地会话库")
        win.geometry("1080x730")
        win.minsize(920, 640)
        win.configure(bg=BG)
        self.events, self.stop = Queue(), Event()
        self.online, self.saved, self.keys = {}, {}, []
        self.active = self.selected = None
        self.mode = 0
        self.state = ""
        top = tk.Frame(win, bg="#103b34", padx=24, pady=14)
        top.pack(fill="x")
        label(top, "◉   微信记录", 15, WHITE, True).pack(side="left")
        label(top, "   /   本地会话库", 10, "#b4d6c9").pack(side="left")
        self.signal = label(top, "●  连接中", 10, "#9ae6c2")
        self.signal.pack(side="right")
        left = tk.Frame(win, bg=WHITE, width=324)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        row = tk.Frame(left, bg=WHITE)
        row.pack(fill="x", padx=16, pady=(16, 10))
        self.refresh = button(row, "刷新", self.connect)
        self.refresh.pack(side="right")
        self.total = label(row, "会话", 14, INK, True)
        self.total.pack(side="left")
        search = tk.Frame(left, bg=BG, padx=10, pady=9)
        search.pack(fill="x", padx=16)
        label(search, "搜索  ", 10, GRAY).pack(side="left")
        self.query = tk.StringVar()
        tk.Entry(search, textvariable=self.query, bg=BG, fg=INK, bd=0,
                 font=(FONT, 11)).pack(fill="x")
        self.query.trace_add("write", lambda *_: self.filter())
        tabs = tk.Frame(left, bg=WHITE)
        tabs.pack(fill="x", padx=16, pady=12)
        self.tabs = []
        for i, name in enumerate(("全部", "群聊", "已保存")):
            b = button(tabs, name, lambda n=i: self.filter(n))
            b.pack(side="left", expand=True, fill="x", padx=1)
            self.tabs.append(b)
        scroll = ttk.Scrollbar(left)
        scroll.pack(side="right", fill="y")
        self.list = tk.Canvas(left, bg=WHITE, highlightthickness=0, yscrollcommand=scroll.set)
        self.list.pack(fill="both", expand=True)
        scroll.config(command=self.scroll)
        self.list.bind("<Configure>", lambda e: self.draw())
        self.list.bind("<MouseWheel>", lambda e: self.scroll("scroll", -int(e.delta/120), "units"))
        self.list.bind("<Button-1>", self.pick)
        self.list.configure(yscrollincrement=34, cursor="hand2")
        self.panel = tk.Frame(win, bg=BG)
        self.panel.pack(fill="both", expand=True, padx=26, pady=20)
        self.filter()
        self.connect()
        self.poll()

    def connect(self):
        self.refresh.config(state="disabled")
        self.signal.config(text="●  正在连接本地服务")
        def load():
            data = {}
            for folder in OUTPUT.glob("*/messages.json"):
                try:
                    item = archive(folder.parent)
                    if item:
                        data[folder.parent.name] = item
                except (OSError, ValueError, TypeError, KeyError, IndexError):
                    continue
            self.events.put(("archives", data))
            try:
                sessions = ensure_service(lambda s: self.events.put(("signal", s)))
                self.events.put(("sessions", sessions))
            except Exception as exc:
                self.events.put(("offline", str(exc)))
        Thread(target=load, daemon=True).start()

    def name(self, key):
        return self.online.get(key, {}).get("chat") or self.saved.get(key, {}).get("name") or "未命名会话"

    def filter(self, mode=None):
        if mode is not None:
            self.mode = mode
        for i, b in enumerate(self.tabs):
            b.configure(bg=MINT if i == self.mode else WHITE, fg=GREEN if i == self.mode else GRAY)
        term = self.query.get().strip().casefold()
        self.keys = [k for k in dict.fromkeys([*self.online, *self.saved])
                     if (self.mode != 1 or self.online.get(k, {}).get("is_group"))
                     and (self.mode != 2 or k in self.saved)
                     and term in (self.name(k) + self.online.get(k, {}).get("username", "")).casefold()]
        self.total.config(text=f"会话  {len(self.keys)}")
        self.list.config(scrollregion=(0, 0, 1, 68*len(self.keys)))
        self.list.yview_moveto(0)
        if self.selected not in self.keys:
            self.selected = self.keys[0] if self.keys else None
        self.draw()
        self.detail()

    def scroll(self, *args):
        self.list.yview(*args)
        self.draw()

    def draw(self):
        c = self.list
        c.delete("all")
        start = max(0, int(c.canvasy(0)//68))
        if not self.keys:
            c.create_text(145, 45, text="暂无匹配会话", fill=GRAY, font=(FONT, 11))
        for i in range(start, min(len(self.keys), start + c.winfo_height()//68 + 2)):
            k, y = self.keys[i], i*68
            title = self.name(k)
            if k == self.selected:
                c.create_rectangle(0, y, 330, y+68, fill="#e8f6f0", outline="")
                c.create_rectangle(0, y, 4, y+68, fill=GREEN, outline="")
            color = ["#c8ebdc", "#dce6fa", "#fae5ce", "#e9dff7"][int(k[0],16)%4]
            c.create_oval(16,y+13,58,y+55,fill=color,outline="")
            c.create_text(37,y+34,text=title[0],font=(FONT,13,"bold"),fill=INK)
            c.create_text(70,y+22,anchor="w",text=title[:11]+("…" if len(title)>11 else ""),
                          fill=INK,font=(FONT,10,"bold"))
            kind = "群聊" if self.online.get(k, {}).get("is_group") else "私聊"
            desc = kind if k in self.online else "本地存档"
            if k in self.saved:
                desc += f"   ·   {self.saved[k]['count']:,} 条已保存"
            c.create_text(70,y+46,anchor="w",text=desc,fill=GRAY,font=(FONT,9))
            if k == self.active:
                c.create_text(283,y+32,text="●",fill=GREEN)

    def pick(self, e):
        i = int(self.list.canvasy(e.y)//68)
        if 0 <= i < len(self.keys):
            self.selected = self.keys[i]
            self.draw()
            self.detail()

    def detail(self):
        for w in self.panel.winfo_children():
            w.destroy()
        k = self.selected
        if self.active:
            bar = tk.Frame(self.panel, bg=MINT, padx=12, pady=6)
            bar.pack(fill="x", pady=(0,10))
            button(bar, "停止同步", self.stop.set).pack(side="right")
            self.progress = label(bar, self.name(self.active)[:10]+"  ·  "+self.state, 10, GREEN)
            self.progress.pack(side="left")
        if not k:
            label(self.panel, "选择一个会话", 19, INK, True).pack(pady=(135,12))
            label(self.panel, "可搜索联系人或群聊，也可查看已保存的记录。", 11, GRAY).pack()
            return
        meta = self.saved.get(k)
        head = tk.Frame(self.panel, bg=WHITE, padx=20, pady=18)
        head.pack(fill="x")
        action = button(head, "同步最新记录" if meta else "解析并保存", self.begin, True)
        action.pack(side="right")
        if self.active or k not in self.online:
            action.configure(state="disabled")
        label(head, self.name(k)[:18], 15, INK, True).pack(anchor="w")
        label(head, "保存在本机  ·  JSON 和网页" if k in self.online else "离线存档", 10, GRAY).pack(anchor="w")
        if not meta:
            label(self.panel, "尚未保存记录", 16, INK, True).pack(pady=(105,10))
            label(self.panel, "点击「解析并保存」后，记录会自动写入本机。", 11, GRAY).pack()
            label(self.panel, "更新记录时，请手动重新解析。", 10, GRAY).pack(pady=8)
            return
        stats = tk.Frame(self.panel, bg=BG)
        stats.pack(fill="x", pady=14)
        for title, value in [("已保存消息", f"{meta['count']:,} 条"), ("最早消息",meta["start"]),
                             ("最新消息",meta["end"])]:
            box = tk.Frame(stats,bg=WHITE,padx=14,pady=10)
            box.pack(side="left",expand=True,fill="both",padx=2)
            label(box,title,9,GRAY).pack(anchor="w")
            label(box,value,12,INK,True).pack(anchor="w")
        folder = OUTPUT / k
        footer = tk.Frame(self.panel, bg=BG)
        footer.pack(side="bottom",fill="x",pady=(12,0))
        button(footer,"查看全部",lambda: os.startfile(folder/"index.html"),True).pack(side="right")
        button(footer,"打开文件夹",lambda: os.startfile(folder)).pack(side="right",padx=5)
        label(footer,"已保存  "+meta["saved"],9,GREEN).pack(side="left")
        preview = tk.Frame(self.panel,bg=WHITE,padx=18,pady=12)
        preview.pack(fill="both",expand=True)
        label(preview,"最近消息",12,INK,True).pack(anchor="w")
        text = tk.Text(preview,wrap="word",bd=0,highlightthickness=0,bg=WHITE,fg=INK,
                       font=(FONT,11),spacing3=5,width=1,height=1)
        text.pack(fill="both",expand=True)
        text.tag_config("by",foreground=GREEN,font=(FONT,9,"bold"),spacing1=9)
        for sender, date, body in reversed(meta["preview"]):
            text.insert("end",f"{sender}    {date}\n","by")
            text.insert("end",body+"\n")
        text.config(state="disabled")

    def begin(self):
        key = self.active = self.selected
        uid = self.online[key]["username"]
        self.stop.clear()
        self.state = "正在读取…"
        self.refresh.config(state="disabled")
        self.detail()
        self.draw()
        def work():
            folder = OUTPUT / key
            try:
                file = folder / "messages.json"
                rows = json.loads(file.read_text(encoding="utf8")) if file.exists() else []
                while not self.stop.is_set():
                    new = update(uid, rows, self.stop, lambda s:self.events.put(("progress",s)))
                    if self.stop.is_set():
                        break
                    if new != rows:
                        save(folder,new)
                        rows = new
                        data = summary(rows,time.time())
                        tmp = folder / f"summary.{os.getpid()}.tmp"
                        tmp.write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")
                        tmp.replace(folder/"summary.json")
                        self.events.put(("saved",(key,data)))
                    msg = f"已保存 {len(rows):,} 条" if rows else "暂无消息"
                    self.events.put(("progress",msg))
                    break
                self.events.put(("done","●  已停止同步"))
            except Exception as exc:
                self.events.put(("done","同步失败  "+str(exc)[:45]))
        Thread(target=work,daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "progress":
                    self.state = value
                    self.progress.config(text=self.name(self.active)[:10]+"  ·  "+value)
                elif kind == "signal":
                    self.signal.config(text=value)
                elif kind == "archives":
                    self.saved = value
                    self.filter()
                elif kind == "saved":
                    k, item = value
                    self.saved[k] = item
                    if k == self.selected:
                        self.detail()
                    self.draw()
                else:
                    self.refresh.config(state="normal")
                    if kind == "done":
                        self.active = None
                        self.signal.config(text=value)
                        self.detail()
                        self.draw()
                    else:
                        self.online = {key_for(s["username"]):s for s in value} if kind=="sessions" else {}
                        self.signal.config(text="●  本地服务已连接" if kind=="sessions" else "服务未连接 · 可查看本地存档或刷新")
                        self.filter()
        except Empty:
            self.win.after(120,self.poll)


def run():
    win = tk.Tk()
    Desk(win)
    win.mainloop()


if __name__ == "__main__":
    run()

