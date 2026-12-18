"""Read-only comparison of existing local archives with the loopback API."""
import hashlib
import threading
import time
from app import Library
from sync_ui import request, update


def check():
    lib = Library()
    sessions = request("sessions", limit=5000)["sessions"]
    ids = {hashlib.sha256(s["username"].encode()).hexdigest()[:20]:s["username"] for s in sessions}
    for item in lib.archives():
        uid = ids.get(item["key"])
        if not uid:
            continue
        old = lib._rows(item["key"])
        new = update(uid, [], threading.Event(), lambda _:None)
        def keys(rows):
            return {(r["timestamp"],r["local_id"]) for r in rows}
        print("local", len(old), "API", len(new), "missing",len(keys(new)-keys(old)),
              "local_only",len(keys(old)-keys(new)), flush=True)
        if len(new)>2500:
            end = int(time.time())
            a,b = [request("history",chat=uid,since=1,until=end,offset=n,limit=500)["messages"]
                   for n in (0,500)]
            print("old paging reversed", b[-1]["timestamp"]<a[0]["timestamp"], flush=True)


if __name__ == "__main__":
    check()
