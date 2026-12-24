import json, os, re, sys, time, urllib.request
UA={"User-Agent":"Mozilla/5.0"}
KEEP=["drawing","estimate_doc","abstract_doc","analysis_doc","est_dpr","lead_doc","location_map","worksite_photo","statusimage","ts_doc","msrmt_doc"]
sel=json.load(open(sys.argv[1])); root=sys.argv[2]
for i,c in enumerate(sel,1):
    slug=f"{i:02d}_{c['kind']}_{re.sub(r'[^A-Za-z0-9]+','-',c['district'])}_{c['code'].split('/')[-1]}"
    d=os.path.join(root,slug); os.makedirs(d,exist_ok=True)
    meta={k:c[k] for k in ["name","code","district","block","gp","kind","lat","lng","sanctioned","scheme"]}
    meta["source_page"]=f"https://ppms.odisha.gov.in/asset-view/{c['asset']}"; meta["files"]={}
    for typ in KEEP:
        urls=c["docs"].get(typ,[])[: (3 if typ=="statusimage" else 2)]
        for j,u in enumerate(urls):
            ext=u.rsplit(".",1)[1].lower(); fn=f"{typ}{'_'+str(j+1) if len(urls)>1 else ''}.{ext}"
            p=os.path.join(d,fn)
            if not os.path.exists(p):
                try:
                    with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=90) as r: b=r.read()
                    open(p,"wb").write(b)
                except Exception as e: print("FAIL",u,e); continue
                time.sleep(1.0)
            meta["files"][fn]=u
    json.dump(meta,open(os.path.join(d,"meta.json"),"w"),indent=1)
    print(slug, len(meta["files"]), "files")
