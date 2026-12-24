import json, os, csv, sys
G=sys.argv[1]; est=json.load(open(sys.argv[2]))
DRG={  # visual grade from contact sheets: A clean+dimensioned, B legible sketch, C unusable
"01":"C","02":"A","03":"A","04":"A","05":"C","06":"B","07":"B","08":"B","09":"B","10":"B","11":"A","12":"B","13":"B","14":"A","15":"C",
"16":"A","17":"A","18":"A","19":"B","20":"B","21":"A","22":"A","23":"C","24":"A","25":"A","26":"B","27":"C","28":"C","29":"A","30":"A",
"31":"A","32":"A","33":"A","34":"A","35":"A","36":"A","37":"A","38":"A","39":"A","40":"C"}
NOTE={"01":"drawing is a generic crop shared with #23","23":"drawing is a generic crop shared with #01","19":"same sketch reused in #20","20":"same sketch reused in #19",
"29":"same template drawing as #30","30":"same template drawing as #29","18":"estimate rows copy identical dims across items - check","15":"estimate has no measurement rows","07":"no item totals in estimate","12":"no item totals; dims in feet","24":"estimate rows not machine-readable (totals only)","35":"same Odisha standard template drawing as #29/#30","40":"drawing is a generic letter-labelled RCC drain (a, b, e, f) with no dimensions; name says repair work"}
def m(v,unit): return round(v*0.3048,3) if unit in ("Cft","Sft","Rft","ft") else v
def rows(items,codes):
    out=[]
    for it in items:
        if any(it["code"].startswith(c) for c in codes):
            u=(it["total"] or (0,""))[1]
            for r in it["rows"]: out.append(dict(r,unit=u,code=it["code"]))
    return out
recs=[]
for sub,d in sorted(((b,x) for b in ("ppms_odisha","reserve") if os.path.isdir(os.path.join(G,b)) for x in os.listdir(os.path.join(G,b))),key=lambda t:t[1]):
    meta=json.load(open(os.path.join(G,sub,d,"meta.json"))); items=est.get(d,[]); k=d[:2]
    feet=any((i["total"] or (0,""))[1] in ("Cft","Sft") for i in items)
    top=rows(items,["AR0307"]); base=rows(items,["AR0303"]); sand=rows(items,["AR0115"]); rcc=rows(items,["AR0404"]); shut=rows(items,["AR0410"]); steel=rows(items,["AR0409"])
    def big(rs): return max(rs,key=lambda r:r["B"]*r["L"]) if rs else None
    t=big(top); b=big(base); s=big(sand)
    p=dict(units="feet" if feet else "metre")
    if meta["kind"] in ("cc_road","road_drain") and t:
        p.update(length_m=m(t["L"],"ft" if feet else ""), width_m=m(t["B"],"ft" if feet else ""), cc124_mm=round(m(t["D"],"ft" if feet else "")*1000))
    if b: p["cc136_mm"]=round(m(b["D"],"ft" if feet else "")*1000); p["cc136_width_m"]=m(b["B"],"ft" if feet else "")
    if s: p["sand_mm"]=round(m(s["D"],"ft" if feet else "")*1000)
    if meta["kind"]=="drain":
        L=max([r["L"] for r in (base+rcc+sand+top) if r["L"]] or [0]); p["length_m"]=m(L,"ft" if feet else "")
        if rcc: p["rcc_bed_width_m"]=m(big(rcc)["B"],"ft" if feet else ""); p["rcc_bed_mm"]=round(m(big(rcc)["D"],"ft" if feet else "")*1000)
        if shut: p["wall_height_m"]=m(max(r["D"] for r in shut),"ft" if feet else "")
        p["rcc"]=bool(rcc or steel)
    photos=[f for f in os.listdir(os.path.join(G,sub,d)) if f.startswith(("worksite_photo","statusimage"))]
    drg=DRG[k]; eq="poor" if k in ("15","18") or len(items)<3 else ("ok" if k in ("07","12") else "good")
    tier="A" if drg=="A" and eq=="good" else ("B" if drg in ("A","B") and eq!="poor" else "C")
    rec=dict(id=d,kind=meta["kind"],name=meta["name"],district=meta["district"],block=meta["block"],gp=meta["gp"],lat=meta["lat"],lng=meta["lng"],
             sanctioned_inr=meta["sanctioned"],scheme=meta["scheme"],drawing_grade=drg,estimate_quality=eq,tier=tier,photos=len(photos),
             params_auto=p,note=NOTE.get(k,""),source=meta["source_page"])
    recs.append(rec)
    json.dump(dict(rec,inputs=dict(text=meta["name"],place=f"{meta['gp']}, {meta['block']}, {meta['district']}, Odisha",lat=meta["lat"],lng=meta["lng"],photos=sorted(photos),location_map="location_map.jpeg"),
                   truth=dict(drawing=[f for f in os.listdir(os.path.join(G,sub,d)) if f.startswith('drawing')],estimate="estimate_doc.pdf",params=p,status="auto-extracted, needs engineer check"),
                   items=items),open(os.path.join(G,sub,d,"golden.json"),"w"),indent=1)
with open(os.path.join(G,"golden_index.csv"),"w",newline="") as f:
    w=csv.writer(f); w.writerow(["id","tier","kind","district","block","drawing","estimate","photos","length_m","width_m","cc124_mm","cc136_mm","sand_mm","drain_bed_w_m","wall_h_m","rcc","name","note"])
    for r in recs:
        p=r["params_auto"]; w.writerow([r["id"],r["tier"],r["kind"],r["district"],r["block"],r["drawing_grade"],r["estimate_quality"],r["photos"],p.get("length_m"),p.get("width_m"),p.get("cc124_mm"),p.get("cc136_mm"),p.get("sand_mm"),p.get("rcc_bed_width_m") or p.get("cc136_width_m") if r["kind"]=="drain" else "",p.get("wall_height_m",""),p.get("rcc",""),r["name"][:70],r["note"]])
import collections; print(collections.Counter((r["tier"],r["kind"]) for r in recs))
