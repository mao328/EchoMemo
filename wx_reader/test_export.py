import csv
import json
import tempfile
import unittest
from pathlib import Path
from exporter import FORMATS, matching, write_export, filename


class ExportTests(unittest.TestCase):
    def test_formats(self):
        rows = [dict(sender="甲", chat="示例", time="2026-01-01 00:00", type="文本",
                     content="=1,2\n中文</script>"), dict(sender="乙", time="2026-01-02", content="", type="图片")]
        with tempfile.TemporaryDirectory() as tmp:
            for fmt in FORMATS:
                p = Path(tmp)/filename("示例:/?", fmt)
                write_export(p, rows, fmt)
                data = p.read_text(encoding="utf-8-sig")
                if fmt == "json":
                    self.assertEqual(json.loads(data),rows)
                elif fmt == "csv":
                    self.assertEqual(list(csv.reader(data.splitlines(True)))[1][-1], "'"+rows[0]["content"])
                elif fmt == "html":
                    self.assertNotIn("中文</script>",data)
                    self.assertNotIn("__DATA__",data)
                else:
                    self.assertIn("中文",data)
                    self.assertIn("［图片］",data)

    def test_search_all_pages(self):
        rows = [dict(sender="demo", time="2026", content=str(i)) for i in range(185)]
        self.assertEqual(len(matching(rows,"DEMO")),185)
        self.assertEqual(matching(rows,"184"),rows[-1:])
