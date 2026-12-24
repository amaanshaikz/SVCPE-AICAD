import sys, os, re, json, pdfplumber
G=sys.argv[1]; out={}
import glob
DIRS=[p for b in ("ppms_odisha","reserve") for p in glob.glob(os.path.join(G,b,"*"))]
num=r"(-?\d+(?:\.\d+)?)"
for pth in sorted(DIRS,key=os.path.basename):
    d=os.path.basename(pth); f=os.path.join(pth,"estimate_doc.pdf")
    if not os.path.exists(f): continue
    with pdfplumber.open(f) as p: t="\n".join((pg.extract_text() or "") for pg in p.pages)
    items=[]; cur=None
    for line in t.splitlines():
        m=re.match(r"^\s*(\d+)\.\s+(.+?)\s*\(([A-Z0-9a-z\.\-/ ]+)\)\s*:\s*(.*)$",line)
        if m:
            cur=dict(no=int(m.group(1)),head=m.group(2).strip(),code=m.group(3).strip(),desc=m.group(4)[:90],rows=[],total=None); items.append(cur); continue
        if cur is None: continue
        r=re.match(r"^\s*([ivxl]+)\s+(.*?)\s+"+num+r"\s+"+num+r"\s+"+num+r"\s+"+num+r"\s+"+num+r"\s+"+num,line)
        if r: cur["rows"].append(dict(desc=r.group(2)[:40],no=float(r.group(3)),L=float(r.group(4)),B=float(r.group(5)),D=float(r.group(6)),qty=float(r.group(8)))); continue
        q=re.search(r"Total Quantity\s+"+num+r"\s*(\w+)",line)
        if q: cur["total"]=(float(q.group(1)),q.group(2))
    out[d]=items
json.dump(out,open(sys.argv[2],"w"),indent=1)
for d,items in out.items():
    nrows=sum(len(i["rows"]) for i in items)
    print(f"\n## {d}: {len(items)} items, {nrows} rows")
    for i in items[:9]:
        r=i["rows"][0] if i["rows"] else None
        print(f"  {i['no']}. {i['head'][:28]:28s} {i['code']:10s}", (f"| {r['desc'][:18]:18s} n={r['no']} L={r['L']} B={r['B']} D={r['D']}" if r else "| -"), i["total"])
