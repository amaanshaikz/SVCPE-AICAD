import re, html, json, time, sys, urllib.request
BASE="https://ppms.odisha.gov.in"
UA={"User-Agent":"Mozilla/5.0"}
def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=60) as r: return r.read().decode("utf-8","ignore")
        except Exception as e: err=e; time.sleep(3)
    print("FAIL",url,err,file=sys.stderr); return ""
def clean(s): return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",s))).strip()
out=sys.argv[1]; pages=range(int(sys.argv[2]),int(sys.argv[3])+1)
rows=[]
for p in pages:
    t=get(f"{BASE}/assets?page={p}"); time.sleep(1.5)
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>",t,re.S):
        tds=[clean(x) for x in re.findall(r"<td[^>]*>(.*?)</td>",tr,re.S)]
        m=re.search(r"asset-view/([A-Za-z0-9=%]+)",tr)
        if m and len(tds)>=6: rows.append(dict(name=tds[1],code=tds[2],district=tds[3],block=tds[4],gp=tds[5],asset=m.group(1)))
print("rows",len(rows),file=sys.stderr)
def kind(n):
    n=n.lower()
    if re.search(r"repair|maint|renov|building|school|anganwadi|awc build|toilet|bridge|culvert|pond|tank|well",n) and "drain" not in n and "road" not in n: return None
    road=bool(re.search(r"\b(cc|c\.c\.?|cement concrete)\b.*\broad|\broad\b.*\b(cc|cement concrete)\b",n))
    drain=("drain" in n)
    if road and drain: return "road_drain"
    if drain: return "drain"
    if road: return "cc_road"
    return None
cands=[dict(r,kind=kind(r["name"])) for r in rows if kind(r["name"])]
print("candidates",len(cands),{k:sum(1 for c in cands if c['kind']==k) for k in ['cc_road','drain','road_drain']},file=sys.stderr)
for c in cands:
    t=get(f"{BASE}/asset-view/{c['asset']}"); time.sleep(1.5)
    links=sorted(set(re.findall(r"https?://ppms\.odisha\.gov\.in/(?:public/)?upload/([a-z_]+)/([^\"' )<>]+\.(?:pdf|jpe?g|png|dwg|dxf|xlsx?))",t,re.I)))
    docs={}
    for typ,f in links: docs.setdefault(typ,[]).append(f"{BASE}/upload/{typ}/{f}")
    lat=re.findall(r"Latitude:\s*([\d.]+)",t); lng=re.findall(r"Longitude:\s*([\d.]+)",t)
    txt=clean(t)
    amt=re.search(r"Total Sanctioned Amount\s*([\d,\.]+)",txt); sch=re.search(r"Scheme Name\s*(.{0,80}?)\s*Scheme Component",txt)
    c.update(docs=docs,lat=lat[0] if lat else None,lng=lng[0] if lng else None,sanctioned=amt.group(1) if amt else None,scheme=sch.group(1) if sch else None)
    c["complete"]=all(k in docs for k in ["drawing","estimate_doc"]) and any(k in docs for k in ["worksite_photo","statusimage"])
json.dump(cands,open(out,"w"),indent=1)
print("complete",sum(c["complete"] for c in cands),file=sys.stderr)
