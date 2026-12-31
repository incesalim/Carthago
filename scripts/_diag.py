import os,sys,time
sys.path.insert(0,'.')
from src.tuik.sdmx import TuikSdmx,BASE
api=TuikSdmx(os.environ['TUIK_API_KEY'],timeout=60,attempts=1,pause=0.3); api.login()
H={"Authorization":f"Bearer {api._token}"}
def t(label,path,params=None,accept=None):
    h=dict(H); 
    if accept: h["Accept"]=accept
    t0=time.monotonic()
    try: r=api.s.get(BASE+path,params=params,headers=h,timeout=60)
    except Exception as e: print("##",label,type(e).__name__,flush=True); return
    print("##",label,r.status_code,r.headers.get("content-type"),len(r.content),f"{time.monotonic()-t0:.1f}s",repr(r.content[:420].decode('utf8','replace')),flush=True)
C2="application/vnd.sdmx.data+csv;version=2.0"; C1="application/vnd.sdmx.data+csv;version=1.0.0"
f="data/TR,DF_TUFE_SDMX_TT10,1.0"
P={"startPeriod":"2026-10"}
t("fmt-csv",f,{**P,"format":"SDMX-CSV"})
t("fmt-csv lower",f,{**P,"format":"csv"})
t("acc2",f,P,C2)
t("acc2 all",f+"/all",P,C2)
t("acc2 id only","data/DF_TUFE_SDMX_TT10/all",P,C2)
t("acc1",f,P,C1)
t("json",f,{**P,"format":"JSON"})
t("xml",f,P)
t("2025-10",f,{"startPeriod":"2025-10"},C2)
t("year",f,{"startPeriod":"2026"},C2)
t("no start",f,None,C2)
t("tt01 acc2","data/TR,DF_TUFE_SDMX_TT01,1.0",P,C2)
t("isgucu acc2","data/TR,DF_ISGUCU_AYLIK_TEMEL_ISGUCU_C,1.0",P,C2)
t("isgucu partial","data/TR,DF_ISGUCU_AYLIK_TEMEL_ISGUCU_C,1.0/M..",P,C2)
