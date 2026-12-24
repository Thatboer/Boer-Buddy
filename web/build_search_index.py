"""Build a static, local-only documentation search index from the published guides."""
import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path

WEB = Path(__file__).resolve().parent

class GuideParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts = []
        self.title_open = False
        self.in_guide = False
        self.div_depth = 0
        self.heading_open = False
        self.sections = [{"anchor": "", "heading": [], "text": []}]

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "h1":
            self.title_open = True
        if tag == "div":
            if self.in_guide:
                self.div_depth += 1
            elif "guide-body" in attrs.get("class", "").split():
                self.in_guide = True
                self.div_depth = 1
        if self.in_guide and tag == "h3" and attrs.get("id"):
            self.sections.append({"anchor": attrs["id"], "heading": [], "text": []})
            self.heading_open = True

    def handle_endtag(self, tag):
        if tag == "h1":
            self.title_open = False
        if tag == "h3":
            self.heading_open = False
        if tag == "div" and self.in_guide:
            self.div_depth -= 1
            if not self.div_depth:
                self.in_guide = False

    def handle_data(self, data):
        if self.title_open:
            self.title_parts.append(data)
        if self.in_guide:
            self.sections[-1]["heading" if self.heading_open else "text"].append(data)

def clean(parts):
    return re.sub(r"\s+", " ", " ".join(parts)).strip()

def build():
    entries = []
    for file in sorted((WEB / "guides").glob("*.html")):
        guide = GuideParser()
        guide.feed(file.read_text(encoding="utf-8"))
        title = clean(guide.title_parts)
        assert title and guide.sections, file
        for section in guide.sections:
            body = clean(section["text"])
            heading = clean(section["heading"])
            if not heading and not body:
                continue
            anchor = section["anchor"]
            entries.append({
                "title": title, "heading": heading or "Overview",
                "text": body, "url": "guides/" + file.name + ("#" + anchor if anchor else "")
            })
    return json.dumps(entries, ensure_ascii=False, separators=(",", ":")) + "\n"

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = WEB / "assets" / "guide-search.json"
    data = build()
    if args.check:
        assert output.read_text(encoding="utf-8") == data, "Search index is stale; run python web/build_search_index.py"
    else:
        output.write_text(data, encoding="utf-8")
    print(f"Indexed {len(json.loads(data))} documentation sections")
