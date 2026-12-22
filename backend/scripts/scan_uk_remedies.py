"""Scan the official UK Trade Tariff API for anti-dumping and countervailing measures (the TRA publishes no bulk file).

    uv run python -m scripts.scan_uk_remedies remedies.jsonl [workers]     # about 17,000 requests: allow 2-3 hours
    uv run python -m scripts.ingest_trade_remedies --uk-scan remedies.jsonl

Reads every declarable commodity once through the public API (Open Government Licence) with a few parallel workers and
retries, and appends one JSON line per measure of type 551-554. Use 4-6 workers; do not raise it much.
"""
import httpx,json,time,sys,threading
from concurrent.futures import ThreadPoolExecutor
B="https://www.trade-tariff.service.gov.uk/api/v2"
OUT=sys.argv[1]; WORKERS=int(sys.argv[2])
cl=httpx.Client(timeout=60,headers={"User-Agent":"tradebridge-research/1.0"})
def get(path):
    for i in range(6):
        try:
            r=cl.get(B+path)
            if r.status_code==200: return r.json()
            if r.status_code==404: return None
            time.sleep(2*(i+1))
        except httpx.HTTPError: time.sleep(2*(i+1))
    return None
def headings(ch):
    d=get(f"/chapters/{ch:02d}")
    return [x["attributes"]["goods_nomenclature_item_id"][:4] for x in (d or {}).get("included",[]) if x["type"]=="heading"]
def leaves(h):
    d=get(f"/headings/{h}")
    return [x["attributes"]["goods_nomenclature_item_id"] for x in (d or {}).get("included",[]) if x["type"]=="commodity" and x["attributes"].get("leaf")]
REM={"551","552","553","554"}
lock=threading.Lock(); f=open(OUT,"a",encoding="utf-8"); done=0
def scan(code):
    global done
    d=get(f"/commodities/{code}")
    res=[]
    if d:
        inc=d.get("included",[]); ex={x["id"]:x["attributes"].get("base") for x in inc if x["type"]=="duty_expression"}
        for m in (x for x in inc if x["type"]=="measure"):
            rel=m.get("relationships",{}); mt=((rel.get("measure_type") or {}).get("data") or {}).get("id")
            if mt in REM:
                g=((rel.get("geographical_area") or {}).get("data") or {}).get("id"); de=((rel.get("duty_expression") or {}).get("data") or {}).get("id")
                a=m["attributes"]; res.append({"code":code,"type":mt,"area":g,"duty":ex.get(de),"start":a.get("effective_start_date"),"end":a.get("effective_end_date"),"legal":a.get("legal_acts") or a.get("regulation") or None})
    with lock:
        for r in res: f.write(json.dumps(r)+"\n")
        done+=1
        if done%200==0: f.flush(); print("scanned",done,flush=True)
    return len(res)
with ThreadPoolExecutor(WORKERS) as ex:
    hs=[h for hh in ex.map(headings,range(1,98)) for h in hh]; print("headings",len(hs),flush=True)
    codes=[c for cc in ex.map(leaves,hs) for c in cc]; print("commodities",len(codes),flush=True)
    n=sum(ex.map(scan,codes))
f.flush(); print("DONE remedy rows",n,flush=True)
