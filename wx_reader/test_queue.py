import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import app
import sync_ui


def message(i):
    return dict(timestamp=1700000000+i//3, local_id=i, sender="sample",
                content=str(i), time="2024-01-01", type="text")


class Tests(unittest.TestCase):
    def test_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"progress.sqlite"
            stop = threading.Event()
            with app.closing(app.sqlite3.connect(path)) as db:
                def interrupted(endpoint, since, until, **kwargs):
                    if since > 1:
                        raise ConnectionResetError()
                    if until > 100:
                        return dict(messages=[{}]*1500)
                    return dict(messages=[dict(timestamp=1,local_id=1)])
                with patch.object(sync_ui,"request",interrupted), patch.object(stop,"wait",return_value=False):
                    with self.assertRaises(ConnectionError):
                        sync_ui.update("demo",[],stop,lambda _:None,db)
            with app.closing(app.sqlite3.connect(path)) as db:
                with patch.object(sync_ui,"request",side_effect=[ConnectionResetError(),dict(messages=[message(5)])]) as req, patch.object(stop,"wait",return_value=False):
                    rows = sync_ui.update("demo",[],stop,lambda _:None,db)
                    self.assertGreater(req.call_args.kwargs["since"],1)
                    self.assertEqual(len(rows),2)
                    self.assertEqual(req.call_count,2)

    def test_missing_fields(self):
        items = [dict(timestamp=100, media_type="image")]*2 + [dict(timestamp=100, local_id=7)]
        with patch.object(sync_ui, "request", return_value=dict(messages=items)):
            rows = sync_ui.update("demo", [], threading.Event(), lambda _:None)
            self.assertEqual(len(rows),3)
            self.assertEqual(rows[0]["type"], "image")
            self.assertEqual(sync_ui.update("demo", rows, threading.Event(), lambda _:None),rows)

    def test_range(self):
        rows = [message(i) for i in range(52001)]
        def history(endpoint, since, until, limit, offset, **kwargs):
            matching = [r for r in rows if since <= r["timestamp"] <= until]
            prefix = matching[-min(50000, (limit+offset)*5):]
            return dict(messages=prefix[offset:offset+limit], limit=limit)
        with patch.object(sync_ui,"request",history):
            result = sync_ui.update("demo", [], threading.Event(), lambda _:None)
            self.assertEqual([r["local_id"] for r in result], list(range(len(rows))))
            rows.append(message(len(rows)))
            self.assertEqual(len(sync_ui.update("demo", result, threading.Event(), lambda _:None)),len(rows))

    def test_queue(self):
        lib = app.Library()
        a,b,c,d = [ch*20 for ch in "abcd"]
        lib._online = {k:dict(username=k) for k in (a,b,c,d)}
        gate, started = threading.Event(), threading.Event()
        calls = []
        def update(uid, rows, stop, progress, checkpoint):
            calls.append(uid)
            if uid == a:
                started.set()
                gate.wait(3)
            if uid == b:
                raise ValueError("simulated")
            return [message(1)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,"OUTPUT",Path(tmp)), patch.object(app,"update",update):
            app.save(app.folder(a),[message(2)])
            lib.sync([a,b,b])
            self.assertTrue(started.wait(2))
            self.assertEqual(lib.sync([a,c,d])["queue"],[b,c,d])
            lib.cancel(c)
            gate.set()
            for _ in range(200):
                if d in lib.poll()["results"]:
                    break
                time.sleep(.01)
            self.assertEqual(calls,[a,b,d])
            self.assertIn("失败",lib.poll()["results"][b])
            self.assertEqual(lib.read(a)["count"],2)
            worker = lib._worker
            if worker:
                worker.join(1)
            self.assertIsNone(lib._worker)
            self.assertFalse(lib.poll()["queue"])
            lib.sync(d)
            worker = lib._worker
            if worker:
                worker.join(1)
            self.assertEqual(calls,[a,b,d,d])


if __name__ == "__main__":
    unittest.main()
