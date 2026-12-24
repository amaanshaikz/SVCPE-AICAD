import json, os, csv, sys
G=sys.argv[1]
# Read from drawings (contact sheets); width from estimate where drawing has none (ft converted).
V={
"02":dict(structure="cc_road_with_cutoff_walls",width_m=3.048,width_src="estimate 10 ft",cc124_mm=100,cc136_mm=100,sand_mm=200,cutoff_w_mm=225,cutoff_d_mm=400,cutoff_sand_mm=50,note="name says road+drain; drawing shows CC road between CC 1:3:6 cutoff walls"),
"04":dict(structure="cc_road_with_cutoff_walls",width_m=3.65,cc124_mm=75,cc136_mm=75,cutoff_cc136_mm=225,sand_inner_mm=100,sand_outer_mm=75,camber_pct=3,shoulder_earth_m=0.6,note="drawing has layer summary table and 3D view"),
"11":dict(structure="rect_drain_open",clear_w_mm=610,clear_h_mm=610,wall_t_mm=152,base_rcc_m20_mm=76,base_pcc136_mm=102,sand_mm=102,overall_w_mm=1219,note="drawing in feet/inches: 2'x2' clear, 6\" walls, 3\" RCC M20, 4\" PCC, 4\" sand, 4' overall"),
"14":dict(structure="rect_drain_rcc_open",clear_w_mm=800,clear_h_mm=700,wall_t_mm=150,base_t_mm=150,blinding_mm=50,rebar="Y10@300 both faces",note="clean CAD detail with reinforcement"),
"16":dict(structure="cc_road_with_cutoff_walls",width_m=3.0,width_src="estimate",cc124_mm=100,cc136_mm=100,sand_mm=100,cutoff_w_mm=225,cutoff_d_mm=200,cutoff_sand_mm=50),
"17":dict(structure="cc_road",width_m=3.66,width_src="estimate 12 ft",cc124_mm=100,cc136_mm=100,sand_mm=50,shoulder="earth filling both sides"),
"21":dict(structure="cc_road",width_m=2.74,width_src="drawing 9 ft",cc124_mm=102,cc136_mm=102,sand_mm=102,shoulder="side berm + earth filling"),
"22":dict(structure="cc_road",width_m=2.74,width_src="drawing 9 ft",cc124_mm=102,cc136_mm=102,sand_mm=102,shoulder="side berm + earth filling",note="same template drawing as #21"),
"29":dict(structure="cc_road_with_cutoff_walls",width_m=3.0,width_src="estimate",cc124_mm=100,cc136_mm=100,sand_mm=100,cutoff_w_mm=225,cutoff_d_mm=300,shoulder_earth_mm=200),
"30":dict(structure="cc_road_with_cutoff_walls",width_m=3.0,width_src="assumed same template as #29",cc124_mm=100,cc136_mm=100,sand_mm=100,cutoff_w_mm=225,cutoff_d_mm=300,shoulder_earth_mm=200,note="same template drawing as #29"),
"03":dict(structure="cc_road_with_cutoff_walls",width_m=3.5,width_src="drawing",cc124_mm=100,cc136_mm=100,cutoff_w_mm=225,cutoff_sand_mm=75,cutoff_below_gl_mm=300,camber_pct=3,note="clean printed CAD section; sand thickness not dimensioned"),
"24":dict(structure="cc_road_with_cutoff_walls",width_m=3.6,width_src="drawing",cc124_mm=75,cc136_mm=100,sand_mm=100,cutoff_w_mm=150,cutoff_d_mm=150,note="thin-line CAD section; estimate gives totals only"),
"31":dict(structure="cc_road_with_cutoff_walls",width_m=3.65,inner_w_m=3.15,cc124_mm=75,cc136_mm=100,sand_mm=100,cutoff_w_mm=250,cutoff_d_mm=250,cutoff_sand_mm=50,shoulder="earth slopes both sides",conflicts={"cc124_mm":"drawing 100, estimate 75"}),
"32":dict(structure="cc_road_with_cutoff_walls",width_m=3.65,width_src="drawing; estimate 12 ft",inner_w_m=3.19,cc124_mm=100,cc136_mm=100,sand_mm=76,cutoff_w_mm=230,cutoff_d_mm=253,cutoff_sand_mm=76,conflicts={"cutoff_d_mm":"drawing 330, estimate 0.83 ft","cutoff_sand_mm":"drawing 100, estimate 0.25 ft"}),
"33":dict(structure="cc_road_with_cutoff_walls",width_m=3.65,width_src="estimate",cc124_mm=100,cc136_mm=100,sand_mm=75,cutoff_w_mm=200,cutoff_d_mm=200,cutoff_sand_mm=75,conflicts={"width_m":"drawing 3.05","cc136_mm":"drawing 75","sand_mm":"drawing 100","cutoff_w_mm":"drawing 250"},note="drawing looks like a block-level standard sheet; estimate is project-specific"),
"34":dict(structure="cc_road_with_cutoff_walls",width_m=3.66,width_src="estimate 12 ft; drawing 3600",cc124_mm=75,cc136_mm=100,sand_mm=100,cutoff_w_mm=300,cutoff_d_mm=150,conflicts={"cutoff":"drawing 200 x 200, estimate 1.0 ft x 0.5 ft"}),
"35":dict(structure="cc_road_with_cutoff_walls",width_m=3.05,width_src="estimate; drawing 3000",cc124_mm=100,cc136_mm=100,sand_mm=100,cutoff_w_mm=225,cutoff_d_mm=200,camber_pct=3,shoulder_earth_mm=200,conflicts={"cutoff_d_mm":"drawing 300"},note="Odisha standard hard-soil template, same as #29/#30; sheet also shows black-cotton-soil variant (200 sand, 400 edge)"),
"36":dict(structure="cc_road_with_cutoff_walls",width_m=3.05,width_src="estimate",cc124_mm=100,cc136_mm=100,sand_mm=75,cutoff_w_mm=200,cutoff_d_mm=150,cutoff_sand_mm=65,conflicts={"width_m":"drawing 3.65","sand_mm":"drawing 200","cutoff_w_mm":"drawing 225"}),
"37":dict(structure="rect_drain_open_mass_concrete",clear_w_mm=600,clear_h_mm=600,wall_t_mm=300,wall_material="CC 1:3:6",coping_cc124_mm=75,base_cc136_mm=100,sand_mm=100,overall_w_mm=1350,note="estimate totals agree with drawing at ~93 m length"),
"38":dict(structure="rect_drain_open_mass_concrete",clear_w_mm=550,wall_t_mm=250,wall_h_mm=600,base_cc136_mm=100,sand_mm=100,bed_coat_cc124_mm=50,overall_w_mm=1050,plaster="6 mm CM 1:4 inside",width_src="estimate",conflicts={"overall_w_mm":"drawing 1200","wall_t_mm":"drawing 300","clear_w_mm":"drawing 600","wall_h_mm":"drawing 750 incl. 62.5 wearing coat"}),
"39":dict(structure="rect_drain_open_mass_concrete",clear_w_mm=610,clear_h_mm=610,wall_t_mm=305,base_cc136_mm=152,sand_mm=152,bed_coat_cc124_mm=50,overall_w_mm=1219,plaster="12 mm CM 1:6",note="drawing in feet: 2' clear, 1' walls, 4' overall; matches estimate"),
}
GOLD=["02","03","04","11","14","16","17","21","22","24","29","30","31","32","33","34","35","36","37","38","39"]
rows=[]
for sub,d in sorted(((b,x) for b in ("ppms_odisha","reserve") if os.path.isdir(os.path.join(G,b)) for x in os.listdir(os.path.join(G,b))),key=lambda t:t[1]):
    k=d[:2]; f=os.path.join(G,sub,d,"golden.json"); g=json.load(open(f))
    if k in V: g["truth"]["params_verified"]=V[k]; g["truth"]["status"]="verified from drawing (+estimate for width); engineer sign-off pending; where drawing and estimate disagree the estimate value is used and the drawing value is kept under conflicts"
    g["in_golden_set"]=k in GOLD; json.dump(g,open(f,"w"),indent=1)
    p=g["params_auto"]
    rows.append([d,"yes" if k in GOLD else "reserve",g["tier"],g["kind"],g["district"],g["block"],g["lat"],g["lng"],g["drawing_grade"],g["estimate_quality"],
                 "verified" if k in V else "auto",json.dumps(V.get(k,p)),g["name"],g["note"],g["source"]])
# client (SVCPE, Telangana) projects: golden.json is written by hand / svcpe build script, only listed here
SV=os.path.join(G,"svcpe_telangana")
for d in (sorted(os.listdir(SV),reverse=True) if os.path.isdir(SV) else []):
    g=json.load(open(os.path.join(SV,d,"golden.json")))
    rows.insert(0,[d,"yes","A",g["kind"],g["district"],g["block"],g["lat"],g["lng"],g["drawing_grade"],g["estimate_quality"],
                 "verified",json.dumps(g["truth"]["params_verified"]),g["name"],g["note"],g["source"]])
with open(os.path.join(G,"golden_index.csv"),"w",newline="") as fh:
    w=csv.writer(fh,quoting=csv.QUOTE_MINIMAL)
    w.writerow(["id","in_golden_set","tier","kind","district","block","lat","lng","drawing_grade","estimate_quality","truth_status","truth_params","name","note","source_page"])
    w.writerows(rows)
print(sum(1 for r in rows if r[1]=="yes"),"in golden set;",sum(1 for r in rows if r[10]=="verified"),"verified")

# keep golden projects in ppms_odisha/ and everything else in reserve/
import shutil
for sub,d in [(b,x) for b in ("ppms_odisha","reserve") if os.path.isdir(os.path.join(G,b)) for x in os.listdir(os.path.join(G,b))]:
    dest="ppms_odisha" if d[:2] in GOLD else "reserve"
    if dest!=sub: os.makedirs(os.path.join(G,dest),exist_ok=True); shutil.move(os.path.join(G,sub,d),os.path.join(G,dest,d))
