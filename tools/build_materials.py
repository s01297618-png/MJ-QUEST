"""Build an additive material catalog and mobile previews for GitHub Pages."""
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path
import fitz

LEVELS = {"SELFSTUDY": "beginner", "STANDARD": "standard", "EXPERT": "expert"}
ROOT = "data/materials"
TYPE = re.compile(r"(?i)(?:^|[_\s])(?:SELF[_\s-]*STUDY|STANDARD|EXPERT|BEGINNER)(?=$|[_\s])")
PAGE = re.compile(r"(?i)(?:^|[_\s])p\.?\s*(\d{1,4})(?:\s*[-–—~〜～]\s*(\d{1,4}))?")
REV = re.compile(r"(?i)(?:[_\s-]*(?:修正版|改訂版|完成版|draft|revised|v\d+(?:\.\d+)*|\(\d+\)))+$")
def norm(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s).casefold())

def chapter_ranges(root):
    ranges = {}
    for path in sorted((root / "data").glob("c[0-9][0-9]/B.json")):
        chapter = int(path.parent.name[1:])
        pages = []
        for q in json.loads(path.read_text(encoding="utf-8-sig")).get("questions", []):
            pages.extend(int(x) for x in q.get("reference_pages", []) if str(x).isdigit())
            match = re.match(r"\d+-(\d+)-\d+", q.get("id", ""))
            if match:
                p = int(match[1]); pages.extend([p, p+1])
        if pages:
            ranges[chapter] = (min(pages), max(pages))
    for path in sorted((root / "data").glob("toc-c*.json")):
        b = json.loads(path.read_text(encoding="utf-8-sig"))
        s = b.get("source", {})
        if s.get("printed_page_start") and s.get("printed_page_end"):
            ranges[int(b["chapter"])] = (int(s["printed_page_start"]), int(s["printed_page_end"]))
    return ranges

def parse(path, ranges):
    name = unicodedata.normalize("NFKC", path.stem)
    name = REV.sub("", name)
    ch = re.match(r"(?i)^(?:c|第)?(0?[1-9]|1[01])(?:章)?[_\s-]+", name)
    chapter = int(ch[1]) if ch else None
    if ch: name = name[ch.end():]
    p = PAGE.search(name)
    if not p:
        raise ValueError("印刷ページがありません（例：09_疾患名_p604-605.pdf）")
    lo, hi = int(p[1]), int(p[2] or p[1])
    if not 1 <= lo <= hi <= 9999: raise ValueError("ページ範囲が不正")
    title = TYPE.sub("", name[:p.start()] + "_" + name[p.end():]).strip("_ -")
    title = REV.sub("", title).strip("_ -").replace("_", " ")
    if not title: raise ValueError("疾患名がありません")
    if chapter is None:
        candidates = [c for c, (a,b) in ranges.items() if a <= lo <= hi <= b]
        if len(candidates) != 1:
            raise ValueError("章を特定できません。ファイル名の先頭に章番号を追加してください")
        chapter = candidates[0]
    # An explicit chapter is accepted even if no questions have been published.
    if chapter in ranges and not (ranges[chapter][0] <= lo <= hi <= ranges[chapter][1]):
        print(f"注意: {path.name}: 章の収録済みページ範囲外。問題未収録の可能性")
    return chapter, lo, hi, title

def build(root):
    ranges = chapter_ranges(root)
    groups, errors = {}, []
    for dirname, level in LEVELS.items():
        folder = root / ROOT / dirname
        for pdf in sorted(folder.glob("*")):
            if not pdf.is_file() or pdf.suffix.lower() != ".pdf": continue
            try:
                ch, lo, hi, title = parse(pdf, ranges)
                key = (ch, lo, hi, norm(title))
                g = groups.setdefault(key, {"id": "auto-"+hashlib.sha256(repr(key).encode()).hexdigest()[:16],
                    "chapter": ch, "start": lo, "end": hi, "title": title, "levels": {}, "auto": True})
                if level in g["levels"]: raise ValueError("同じ教材・同じ種類のPDFが複数あります。旧版を削除してください")
                with fitz.open(pdf) as doc:
                    if doc.needs_pass or not doc.page_count: raise ValueError("PDFを開けません")
                    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()[:20]
                    out = root / ROOT / "_generated" / digest
                    out.mkdir(parents=True, exist_ok=True)
                    pages = []
                    for i, page in enumerate(doc, 1):
                        image = out / f"{i}.jpg"
                        pix = page.get_pixmap(matrix=fitz.Matrix(1500/max(page.rect.width,1),1500/max(page.rect.width,1)),alpha=False)
                        pix.save(image, jpg_quality=87)
                        pages.append(image.relative_to(root).as_posix())
                g["levels"][level] = {"path": pdf.relative_to(root).as_posix(), "pages": pages}
            except Exception as e:
                errors.append(f"{pdf.name}: {e}")
    if errors:
        raise SystemExit("教材登録エラー（公開は更新しません）:\n"+"\n".join(errors))
    items = sorted(groups.values(),key=lambda g:(g["chapter"],g["start"],g["end"],g["title"]))
    output = root / "data/materials-auto.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"schema_version":1,"items":items},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"教材 {len(items)}項目 / PDF {sum(len(g['levels']) for g in items)}件")
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=Path("."))
    build(parser.parse_args().root.resolve())
