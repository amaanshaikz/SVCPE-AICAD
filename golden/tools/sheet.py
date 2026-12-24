import sys, os, glob
from PIL import Image, ImageDraw
import pypdfium2 as pdfium
root, out = sys.argv[1], sys.argv[2]
tiles=[]
for d in sorted(os.listdir(root)):
    fs=sorted(glob.glob(os.path.join(root,d,"drawing*")))
    if not fs: continue
    f=fs[0]
    try:
        if f.lower().endswith(".pdf"):
            doc=pdfium.PdfDocument(f); im=doc[0].render(scale=1.0).to_pil(); n=len(doc)
        else: im=Image.open(f).convert("RGB"); n=1
        im.thumbnail((560,400)); t=Image.new("RGB",(560,430),"white"); t.paste(im,(0,30))
        ImageDraw.Draw(t).text((5,5),f"{d[:40]}  pages={n}",fill="red"); tiles.append(t)
    except Exception as e: print("ERR",d,e)
for k in range(0,len(tiles),10):
    grp=tiles[k:k+10]; sheet=Image.new("RGB",(560*5,430*2),"gray")
    for i,t in enumerate(grp): sheet.paste(t,((i%5)*560,(i//5)*430))
    sheet.save(f"{out}/sheet_{k//10+1}.png"); print(f"{out}/sheet_{k//10+1}.png")
