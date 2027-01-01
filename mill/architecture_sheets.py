"""GAI-015 deterministic sheet composition and drawing-set index."""
from __future__ import annotations
import hashlib,json,math,re,html
UNITS={"m","mm","cm","ft","in"}
def _text(v,n):
 if not isinstance(v,str) or not v.strip(): raise ValueError(n+" required")
 return v.strip()
def _num(v,n):
 if not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v): raise ValueError(n+" must be finite")
 return float(v)
def _code(v,n):
 v=_text(v,n)
 if not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]*",v): raise ValueError("invalid "+n)
 return v
def make_sheet(sheet_id,title,project,revision,date,scale,unit,page_width_mm,page_height_mm,viewports,title_block,grade="REFERENCE",basis="declared",drawing_refs=None):
 sid=_code(sheet_id,"sheet_id")
 scale=_num(scale,"scale"); w=_num(page_width_mm,"page_width_mm"); h=_num(page_height_mm,"page_height_mm")
 if scale<=0 or w<=0 or h<=0: raise ValueError("scale and page dimensions must be positive")
 if unit not in UNITS: raise ValueError("explicit supported unit required")
 if not isinstance(viewports,list) or not viewports: raise ValueError("at least one viewport required")
 clean=[]; seen=set()
 for v in viewports:
  vid=_code(v.get("viewport_id"),"viewport_id")
  if vid in seen: raise ValueError("duplicate viewport_id")
  seen.add(vid)
  x,y,vw,vh=[_num(v.get(k),k) for k in ("x_mm","y_mm","width_mm","height_mm")]
  if x<0 or y<0 or vw<=0 or vh<=0 or x+vw>w or y+vh>h: raise ValueError("viewport outside sheet")
  asset=_text(v.get("asset_ref"),"asset_ref")
  if not re.fullmatch(r"[A-Za-z0-9._/-]+",asset) or ".." in asset.split("/"): raise ValueError("unsafe asset_ref")
  clean.append({"viewport_id":vid,"view_name":_text(v.get("view_name"),"view_name"),"asset_ref":asset,"x_mm":x,"y_mm":y,"width_mm":vw,"height_mm":vh,"scale":_num(v.get("scale",scale),"viewport scale"),"source_geometry_id":_text(v.get("source_geometry_id"),"source_geometry_id")})
 if not isinstance(title_block,dict): raise ValueError("title_block object required")
 tb={k:_text(title_block.get(k),k) for k in ("drawing_number","drawing_name","format","author","basis")}
 tb.update({"grade":_text(grade,"grade"),"unit":unit,"scale":f"1:{scale:g}","project":_text(project,"project"),"revision":_text(revision,"revision"),"date":_text(date,"date")})
 if basis not in ("declared","inferred"): raise ValueError("basis must be declared or inferred")
 if basis=="inferred" and "inferred" not in tb["basis"].lower(): raise ValueError("inferred basis must be labelled")
 refs=list(drawing_refs or [])
 if any(not isinstance(x,str) or not x.strip() for x in refs): raise ValueError("invalid drawing_refs")
 return {"schema":"GAI-SheetIR-0.1","sheet_id":sid,"title":_text(title,"title"),"project":project,"revision":revision,"date":date,"scale":scale,"unit":unit,"page":{"width_mm":w,"height_mm":h,"orientation":"landscape" if w>=h else "portrait"},"viewports":clean,"title_block":tb,"grade":grade,"basis":basis,"drawing_refs":sorted(set(refs)),"status":"REFERENCE_LAYOUT_NOT_CONSTRUCTION_APPROVED"}
def validate_drawing_set(sheets,conventions):
 issues=[];sids=set();dns=set()
 if not conventions.get("numbering",{}).get("grammar"): issues.append({"code":"DRAWING_NUMBER_GRAMMAR_MISSING"})
 for i,s in enumerate(sheets):
  sid=s.get("sheet_id");dn=s.get("title_block",{}).get("drawing_number")
  if not sid or sid in sids: issues.append({"index":i,"code":"DUPLICATE_OR_MISSING_SHEET_ID"})
  sids.add(sid)
  if not dn or dn in dns: issues.append({"index":i,"code":"DUPLICATE_OR_MISSING_DRAWING_NUMBER"})
  dns.add(dn)
  tb=s.get("title_block",{})
  if any(not tb.get(k) for k in ("drawing_name","format","basis")): issues.append({"index":i,"code":"INCOMPLETE_TITLE_BLOCK"})
  if s.get("basis")=="inferred" and "inferred" not in str(tb.get("basis","")).lower(): issues.append({"index":i,"code":"INFERRED_BASIS_NOT_LABELLED"})
  for v in s.get("viewports",[]):
   if not v.get("asset_ref"): issues.append({"index":i,"code":"VIEWPORT_ASSET_MISSING"})
 return {"valid":not issues,"issues":issues,"sheet_count":len(sheets),"drawing_numbers":sorted(x for x in dns if isinstance(x,str))}
def render_sheet_svg(s):
 w=s["page"]["width_mm"];h=s["page"]["height_mm"];m=10;th=min(35,h*.18);body=[]
 for v in s["viewports"]:
  x,y,vw,vh=v["x_mm"],v["y_mm"],v["width_mm"],v["height_mm"]
  body += [f'<rect x="{x:g}" y="{h-y-vh:g}" width="{vw:g}" height="{vh:g}" fill="none" stroke="#333" stroke-width="0.35"/>',f'<text x="{x+2:g}" y="{h-y-3:g}" font-size="2.5">{html.escape(v["view_name"])}</text>',f'<text x="{x+2:g}" y="{h-y-vh+5:g}" font-size="1.8">ASSET: {html.escape(v["asset_ref"])}</text>']
 tb=s["title_block"];ty=m+(h-2*m-th)
 body.append(f'<rect x="{m}" y="{h-ty-th:g}" width="{w-2*m:g}" height="{th:g}" fill="none" stroke="#111" stroke-width="0.5"/>')
 lines=[tb["project"],tb["drawing_number"]+" | "+tb["drawing_name"],"Scale "+tb["scale"]+" | "+tb["unit"]+" | "+tb["format"],"Grade "+tb["grade"]+" | "+tb["basis"]+" | Rev "+tb["revision"]+" | "+tb["date"]]
 for i,line in enumerate(lines): body.append(f'<text x="{m+3}" y="{h-ty-5-i*5:g}" font-size="2.8">{html.escape(line)}</text>')
 return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" width="{w:g}mm" height="{h:g}mm">\n'+"\n".join(body)+"\n</svg>\n"
def build_drawing_set(sheets,conventions):
 audit=validate_drawing_set(sheets,conventions)
 if not audit["valid"]: raise ValueError("drawing set validation failed: "+json.dumps(audit["issues"]))
 files={};idx=[]
 for i,s in enumerate(sheets,1):
  name=s["sheet_id"]+".svg";files[name]=render_sheet_svg(s)
  idx.append({"page":i,"sheet_id":s["sheet_id"],"drawing_number":s["title_block"]["drawing_number"],"drawing_name":s["title_block"]["drawing_name"],"file":name,"grade":s["grade"],"status":s["status"]})
 files["drawing-set-index.json"]=json.dumps({"schema":"GAI-DrawingSetIndex-0.1","sheets":idx},ensure_ascii=False,sort_keys=True,indent=2)+"\n"
 manifest={"schema":"GAI-DrawingSetManifest-0.1","conventions_version":conventions.get("version"),"audit":audit,"files":{k:hashlib.sha256(v.encode()).hexdigest() for k,v in files.items()},"status":"REFERENCE_LAYOUT_NOT_CONSTRUCTION_APPROVED","limitations":["SVG pages contain frames, viewport boxes and asset references; they do not embed or rasterize view assets.","Scale is metadata only; this stage does not transform geometric linework to paper scale.","No PDF, hidden-line removal, automatic dimensions, tolerances, structural approval or fabrication release."]}
 files["drawing-set-manifest.json"]=json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+"\n"
 return files,manifest
