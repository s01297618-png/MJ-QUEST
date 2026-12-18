"""Build catalog and bounded-viewer previews. A bad PDF never blocks other PDFs."""
import argparse, hashlib, json, re, unicodedata, shutil, subprocess
from pathlib import Path
import fitz

LEVELS = {"STANDARD": "standard", "SELFSTUDY": "beginner", "EXPERT": "expert"}
ROOT = "data/materials"
TYPE = re.compile(r"(?i)(?:^|[_\s])(?:SELF[_\s-]*STUDY|STANDARD|EXPERT|BEGINNER)(?=$|[_\s])")
REV = re.compile(r"(?i)(?:[_\s-]*(?:修正版|改訂版|完成版|draft|revised|v\d+(?:\.\d+)*|\(\d+\)))+$")
PAGE = re.compile(r"(?i)(?:^|[_\s])p\.?\s*(\d{1,4}(?:\s*[-–—−~〜～]\s*\d{1,4})?(?:\s*[,、・+]\s*p?\.?\s*\d{1,4}(?:\s*[-–—−~〜～]\s*\d{1,4})?)*)")
def norm(s):
    s = unicodedata.normalize("NFKC",s).casefold().replace("胆囊","胆嚢").replace("イレウス","腸閉塞").replace("尿路結石症","尿路結石")
    return re.sub(r"[\W_]+","",s)
def parts(s):
    return {norm(x) for x in re.split(r"[・、／/,，+＋;；]",s)}-{""}
def score(a,b):
    if norm(a)==norm(b): return 100
    def match(x,y):
        if x==y and len(x)>=2: return 85
        if min(len(x),len(y))>=3 and (x in y or y in x): return 60
        return 0
    x,y=parts(a),parts(b)
    if not x or not y: return 0
    # A compound title may include a shorter title, but not a conflicting compound.
    scores=[min(max(match(i,j) for j in y) for i in x),min(max(match(i,j) for i in x) for j in y)]
    return max(scores)
def union(spans):
    out=[]
    for a,b in sorted(spans):
        if out and a<=out[-1][1]+1: out[-1][1]=max(b,out[-1][1])
        else: out.append([a,b])
    return out
def overlap(a,b):
    return any(x<=v and y>=u for x,y in a for u,v in b)
def nearby(a,b):
    return any(x<=v+1 and y>=u-1 for x,y in a for u,v in b)
def chapter_ranges(root):
    ranges={}
    for path in sorted((root/"data").glob("c[0-9][0-9]/B.json")):
        try:
            pages=[]
            for q in json.loads(path.read_text(encoding="utf-8-sig")).get("questions",[]):
                pages.extend(int(x) for x in q.get("reference_pages",[]) if str(x).isdigit())
                m=re.match(r"\d+-(\d+)-\d+",q.get("id",""))
                if m: pages.extend([int(m[1]),int(m[1])+1])
            if pages: ranges[int(path.parent.name[1:])]=(min(pages),max(pages))
        except Exception as e: print(f"章のページ範囲確認: {path.name}: {e}")
    for path in sorted((root/"data").glob("toc-c*.json")):
        try:
            b=json.loads(path.read_text(encoding="utf-8-sig")); s=b.get("source",{})
            if s.get("printed_page_start") and s.get("printed_page_end"): ranges[int(b["chapter"])]=(int(s["printed_page_start"]),int(s["printed_page_end"]))
        except Exception as e: print(f"目次のページ範囲確認: {path.name}: {e}")
    return ranges
def parse(path,ranges):
    name=REV.sub("",unicodedata.normalize("NFKC",path.stem))
    ch=re.match(r"(?i)^(?:c|第)?(0?[1-9]|1[01])(?:章)?[_\s-]+",name)
    chapter=int(ch[1]) if ch else None
    if ch: name=name[ch.end():]
    p=PAGE.search(name)
    if not p: raise ValueError("印刷ページがありません（例：09_疾患名_STANDARD_p604-605.pdf）")
    spans=[]
    for s in re.split(r"[,、・+]",p[1]):
        ns=list(map(int,re.findall(r"\d+",s))); a,b=ns[0],ns[-1]
        if not 1<=a<=b<=9999: raise ValueError("ページ範囲が不正")
        spans.append([a,b])
    spans=union(spans)
    title=REV.sub("",TYPE.sub("",name[:p.start()]+"_"+name[p.end():]).strip("_ -")).strip("_ -").replace("_"," ")
    if not title: raise ValueError("疾患名がありません")
    if chapter is None:
        candidates=[c for c,(a,b) in ranges.items() if all(a<=lo<=hi<=b for lo,hi in spans)]
        if len(candidates)!=1: raise ValueError("章を特定できません。先頭に章番号を追加してください")
        chapter=candidates[0]
    return chapter,spans,title
def previews(root,pdf):
    warnings=[]
    with fitz.open(pdf) as doc:
        if doc.needs_pass or not doc.page_count: raise ValueError("PDFを開けません（暗号化・空ファイル等）")
        digest=hashlib.sha256(pdf.read_bytes()+b"V020").hexdigest()[:20]
        out=root/ROOT/"_generated"/digest
        out.mkdir(parents=True,exist_ok=True)
        pages=[]
        for i,page in enumerate(doc,1):
            image=out/f"{i}.jpg"
            rendered=False
            if shutil.which("pdftoppm"):
                try:
                    subprocess.run(["pdftoppm","-f",str(i),"-l",str(i),"-singlefile","-scale-to-x","1800","-scale-to-y","-1","-jpeg","-jpegopt","quality=90",str(pdf),str(image.with_suffix(""))],check=True,capture_output=True,timeout=120)
                    rendered=image.is_file() and image.stat().st_size>0
                except Exception: rendered=False
            if not rendered:
                try:
                    scale=min(1800/max(page.rect.width,1),3600/max(page.rect.height,1))
                    page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).save(image,jpg_quality=90)
                    rendered=True
                except Exception as e: warnings.append(f"{i}ページの画像化失敗: {e}")
            if rendered: pages.append(image.relative_to(root).as_posix())
        # Do not silently display a partial document as the whole PDF.
        if len(pages)!=doc.page_count: pages=[]; warnings.append("全ページは画像化できませんでした。原本PDFをご利用ください")
        if shutil.which("pdffonts"):
            try:
                rows=subprocess.run(["pdffonts",str(pdf)],capture_output=True,text=True,timeout=30,check=True).stdout.splitlines()[2:]
                if any(re.search(r"\bno\s+(?:yes|no)\s+(?:yes|no)\s+\d+\s+\d+\s*$",row) for row in rows):
                    warnings.append("未埋め込みフォントあり。原本と表示を確認してください")
            except Exception: pass
        return pages,warnings

def build(root):
    ranges=chapter_ranges(root); groups=[]; diagnostics=[]; detected=0
    for dirname,level in LEVELS.items():
        folder=root/ROOT/dirname
        for pdf in sorted(folder.rglob("*")):
            if not pdf.is_file() or pdf.suffix.lower()!=".pdf": continue
            detected+=1; rel=pdf.relative_to(root).as_posix()
            try:
                ch,spans,title=parse(pdf,ranges)
            except Exception as e:
                diagnostics.append({"path":rel,"status":"held","message":str(e)}); continue
            try: pages,warnings=previews(root,pdf)
            except Exception as e: pages=[]; warnings=[f"プレビュー生成不可: {e}"]
            if ch in ranges and not all(ranges[ch][0]<=a<=b<=ranges[ch][1] for a,b in spans):
                warnings.append("収録済みの章ページ範囲外。問題未収録の可能性")
            entry={"path":rel,"pages":pages,"title":title,"ranges":spans}
            # Anchor to the first (normally STANDARD) title/range, not transitive overlap.
            matches=[(score(title,g["title"]),g) for g in groups if g["chapter"]==ch and (overlap(spans,g["_anchor"]) or (norm(title)==norm(g["title"]) and nearby(spans,g["_anchor"]))) and score(title,g["title"])>0]
            matches.sort(key=lambda x:x[0],reverse=True)
            g=None
            if matches:
                best=matches[0][0]; same=[z for s,z in matches if s==best]
                if len(same)==1 and level not in same[0]["levels"]:
                    g=same[0]
                    if not overlap(spans,g["_anchor"]): warnings.append("同一疾患名・隣接ページで統合。参照ページをご確認ください")
                else: warnings.append("同種教材の重複または紐づけ候補が複数。独立教材として登録")
            if g is None:
                key=(ch,spans,norm(title),rel)
                g={"id":"auto-"+hashlib.sha256(repr(key).encode()).hexdigest()[:16],"chapter":ch,"title":title,"ranges":spans,"_anchor":spans,"levels":{},"auto":True}
                groups.append(g)
            g["levels"][level]=entry
            g["ranges"]=union(g["ranges"]+spans)
            for w in warnings: diagnostics.append({"path":rel,"status":"warning","message":w})
    for g in groups:
        g.pop("_anchor"); g["start"]=g["ranges"][0][0]; g["end"]=g["ranges"][-1][1]
    groups.sort(key=lambda g:(g["chapter"],g["start"],g["end"],g["title"],g["id"]))
    registered=sum(len(g["levels"]) for g in groups)
    output=root/"data/materials-auto.json"; output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({"schema_version":2,"detected":detected,"registered":registered,"diagnostics":diagnostics,"items":groups},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"教材 {len(groups)}項目 / PDF {registered}/{detected}件 / 注意・保留 {len(diagnostics)}件")
    for d in diagnostics: print(f"{d['status']}: {d['path']}: {d['message']}")
if __name__=="__main__":
    parser=argparse.ArgumentParser(); parser.add_argument("--root",type=Path,default=Path("."))
    build(parser.parse_args().root.resolve())
