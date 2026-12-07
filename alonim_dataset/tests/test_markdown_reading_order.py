"""Regression tests for the Hebrew Docling-to-Markdown entry point."""
from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def doc(blocks, top_left=False):
    items=[]
    for i, (name,l,r,t,b,*label) in enumerate(blocks):
        top,bottom = (800-t,800-b) if top_left else (t,b)
        items.append({"self_ref": f"#/texts/{i}", "label": label[0] if label else "text", "text": name,
                      "prov": [{"page_no": 1,"bbox":{"l":l,"r":r,"t":top,"b":bottom,
                      "coord_origin":"TOPLEFT" if top_left else "BOTTOMLEFT"}}]})
    return {"body":{"children":[{"$ref": x["self_ref"]} for x in items]},
            "pages":{"1":{"size":{"width":600,"height":800}}},"texts":items}

two_blocks = [
("TITLE",30,570,780,751,"section_header"),
("RIGHT1",340,570,720,684),("LEFT1",30,260,700,665),("RIGHT2",340,570,665,615),
("DIVIDER",30,570,600,579,"section_header"),
("LEFT2",30,260,545,514),("RIGHT3",340,570,535,500)]
expected="TITLE RIGHT1 RIGHT2 LEFT1 DIVIDER RIGHT3 LEFT2"
simple_rtl=[("LEFT1",30,250,760,730),("RIGHT1",343,561,740,700),
            ("LEFT2",30,250,590,555),("RIGHT2",344,570,560,520)]
cases = [
    ("Two bands",doc(two_blocks),expected),
    ("Top-left geometry",doc(two_blocks,True),expected),
    ("Single column",doc([("AA",340,570,750,710),("BB",350,560,710,680),("CC",340,570,620,600)]),"AA BB CC"),
    ("Footnote and running headers",doc([
        ("RUNNING",10,580,797,780,"page_header"),*simple_rtl,
        ("NOTE",30,570,510,490,"footnote"),("FOOTER",15,580,10,1,"page_footer")]),
        "RIGHT1 RIGHT2 LEFT1 LEFT2 NOTE"),
    ("Tight columns",doc([("LEFT1",45,293,790,778),("RIGHT1",305,555,760,750),
                           ("LEFT2",45,294,740,720),("RIGHT2",306,555,730,710)]),
        "RIGHT1 RIGHT2 LEFT1 LEFT2"),
    ("Wide heading before a single-column section",doc([*two_blocks,("WIDE3",32,570,475,434),
         ("ONE",32,260,411,371),("TWO",32,260,370,350)]), expected+" WIDE3 ONE TWO"),
]


class ReadingOrderTests(unittest.TestCase):
    def test_markdown_reading_order(self):
        for name, data, expected in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as work:
                source = Path(work) / "doc.json"
                result = Path(work) / "out.md"
                source.write_text(json.dumps(data), encoding="utf-8")
                subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "json_to_md.py"),
                     str(source), "-o", str(result)],
                    check=True, capture_output=True, text=True,
                )
                markdown = re.sub(r"<!--.*?-->", "", result.read_text(encoding="utf-8"))
                self.assertEqual(" ".join(re.findall(r"\b[A-Z][A-Z0-9]+\b", markdown)), expected)


if __name__ == "__main__":
    unittest.main()
