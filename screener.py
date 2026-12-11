#!/usr/bin/env python3
"""Screener alarm beli saham BEI -> Telegram. Jadwalkan tiap hari bursa 10:00 WIB."""
import os, json, sys, datetime, urllib.request, urllib.parse, random

TG_TOKEN = os.environ.get("TG_TOKEN","").strip()
TG_CHAT  = os.environ.get("TG_CHAT","").strip()
MODAL    = float(os.environ.get("MODAL","600000"))
RISK     = float(os.environ.get("RISK_PCT","1"))/100
MINVAL   = float(os.environ.get("MIN_VAL_M","3"))*1e9
STATE    = "state.json"
DRY      = "--dry-run" in sys.argv

UNIVERSE = ["BBCA","BBRI","BMRI","BBNI","BRIS","BBTN","BJTM","BJBR","BTPS","ARTO",
"TLKM","ISAT","EXCL","ASII","UNTR","AUTO","SMSM","AMRT","ICBP","INDF","MYOR","UNVR","CPIN","JPFA",
"ADRO","PTBA","ITMG","HRUM","ANTM","INCO","MDKA","TINS","NCKL","BRPT","TPIA","INKP","TKIM",
"SMGR","INTP","PGAS","AKRA","ESSA","LSIP","AALI","GOTO","BUKA","EMTK","SCMA","ACES","MAPI",
"ERAA","SIDO","KLBF","MIKA","HEAL","BSDE","CTRA","PWON","JSMR"]

def sma(a,p):
    out=[None]*len(a); s=0.0
    for i,x in enumerate(a):
        s+=x
        if i>=p: s-=a[i-p]
        if i>=p-1: out[i]=s/p
    return out

def rsi(a,p=14):
    out=[None]*len(a); g=l=0.0
    for i in range(1,len(a)):
        d=a[i]-a[i-1]; up=max(d,0.0); dn=max(-d,0.0)
        if i<=p:
            g+=up; l+=dn
            if i==p: g/=p; l/=p; out[i]=100-100/(1+(999 if l==0 else g/l))
        else:
            g=(g*(p-1)+up)/p; l=(l*(p-1)+dn)/p
            out[i]=100 if l==0 else 100-100/(1+g/l)
    return out

def atr(h,l,c,p=14):
    tr=[h[i]-l[i] if i==0 else max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1])) for i in range(len(c))]
    return sma(tr,p)

def obv_slope(c,v,n=20):
    o=0.0; arr=[]
    for i in range(1,len(c)):
        o += v[i] if c[i]>c[i-1] else (-v[i] if c[i]<c[i-1] else 0)
        arr.append(o)
    if len(arr)<n+1: return 0.0
    avg=sum(v[-n:])/n or 1
    return (arr[-1]-arr[-1-n])/(avg*n)

def tick(p): return 1 if p<200 else 2 if p<500 else 5 if p<2000 else 10 if p<5000 else 25
def rt(p):
    t=tick(p); return round(p/t)*t
def pct(a,b): return (a-b)/b*100

def score_fund(f):
    if not f: return None
    s=0.0; w=0.0
    if f.get("roe") is not None:
        s+=max(0,min(f["roe"],30))/30*30; w+=30
    if f.get("per") is not None:
        x=f["per"]; s+= 0 if x<=0 else 25 if x<=8 else 20 if x<=15 else 12 if x<=25 else 6 if x<=35 else 2; w+=25
    if f.get("pbv") is not None:
        x=f["pbv"]; s+= 0 if x<=0 else 20 if x<=1 else 16 if x<=2 else 11 if x<=3.5 else 6 if x<=6 else 2; w+=20
    if f.get("der") is not None:
        x=f["der"]; s+= 15 if x<=0.5 else 12 if x<=1 else 8 if x<=2 else 4 if x<=3 else 1; w+=15
    if f.get("dy") is not None:
        s+=max(0,min(f["dy"],8))/8*10; w+=10
    return None if w==0 else round(s/w*100,2)

def analyze(code,c,h,l,v,fund=None):
    n=len(c)
    if n<120: return None
    last=c[-1]
    ma20=sma(c,20); ma50=sma(c,50); ma100=sma(c,100); ma200=sma(c,200) if n>=200 else [None]*n
    rs=rsi(c); A=(atr(h,l,c)[-1]) or last*0.02
    rvol=v[-1]/((sum(v[-21:-1])/20) or 1); valT=last*v[-1]; slope=obv_slope(c,v)
    m20,m50,m100,m200=ma20[-1],ma50[-1],ma100[-1],ma200[-1]; r=rs[-1]

    te=0.0
    if r is not None:
        te += 22 if 45<=r<=62 else 14 if 62<r<=72 else 10 if 32<r<45 else 2 if r>72 else 4
    if m20 and m50: te += 22 if (last>m20 and m20>m50) else 14 if last>m20 else 5 if last>m50 else 0
    if m200: te += 18 if last>m200 else 3
    if m50 and m100: te += 10 if m50>m100 else 2
    distHi=pct(max(h[-20:]),last)
    te += 11 if -1.5<=distHi<=2.5 else 7 if 2.5<distHi<=7 else 3 if 7<distHi<=14 else 0
    te += min(max(rvol-0.8,0),2)*7
    te += 10 if slope>0.02 else 6 if slope>0 else 0
    te=max(0,min(100,te))

    ch5=pct(last,c[max(0,n-6)]); ch20=pct(last,c[max(0,n-21)])
    mo=min(max(rvol,0),3)/3*22
    mo += 24 if slope>0.05 else 19 if slope>0.02 else 12 if slope>0 else 2
    mo += 16 if ch5>4 else 13 if ch5>1 else 9 if ch5>0 else 5 if ch5>-3 else 1
    mo += 14 if ch20>10 else 11 if ch20>3 else 7 if ch20>0 else 4 if ch20>-5 else 1
    mo += 16 if valT>1e10 else 11 if valT>1e9 else 6 if valT>2e8 else 2
    mo=max(0,min(100,mo))

    va=50.0; fs=score_fund(fund)
    if fs is not None: va=fs
    score=int(max(0,min(100,round(te*0.55+mo*0.28+va*0.17))))

    entry=rt(last-A*0.35); emax=rt(last+A*0.15)
    sl=rt(min(last-A*1.8,(m20 or last)-A*0.3))
    risk_ps=max(entry-sl,last*0.02)
    tp1=rt(entry+risk_ps*2); tp2=rt(entry+risk_ps*3.5)
    rr=(tp1-entry)/max(entry-sl,1)
    lot=max(0,min(int(MODAL*RISK/(risk_ps*100)),int((MODAL/entry)/100)))
    est=entry*100*lot*1.0015
    net=((tp1*0.9975-entry*1.0015)/(entry*1.0015))*100

    why=[]; status="AVOID"
    if score>=85: status="STRONG_BUY"
    elif score>=75: status="BUY"
    elif score>=65: status="WATCH"
    if status!="AVOID":
        if valT<MINVAL*0.4: status="AVOID"; why.append("likuiditas rendah")
        elif last>emax: status="WAIT"; why.append("harga > entry maks")
        elif rr<2: status="WAIT"; why.append("R/R < 1:2")
        elif lot<1: status="WAIT"; why.append("modal < 1 lot")
        elif r and r>=78: status="WAIT"; why.append("RSI overbought")
    if status=="AVOID" and not why: why.append("skor < 65")

    return dict(code=code,last=last,score=score,te=round(te),mo=round(mo),va=round(va),fs=fs,
        status=status,entry=entry,emax=emax,sl=sl,tp1=tp1,tp2=tp2,rr=round(rr,2),lot=lot,
        est=round(est),net=round(net,2),rsi=None if r is None else round(r),
        rvol=round(rvol,2),dist=pct(last,m20) if m20 else 0,valT=valT,why=why)

def fetch(code,dry=False):
    if dry:
        random.seed(abs(hash(code))%99999)
        p=1000+random.random()*4000; c=[];h=[];l=[];v=[]
        drift=random.gauss(0.0006,0.0016); vol=abs(random.gauss(0.018,0.008))
        for _ in range(300):
            p*=(1+random.gauss(drift,vol))
            c.append(p); h.append(p*(1+abs(random.gauss(0,0.008)))); l.append(p*(1-abs(random.gauss(0,0.008))))
            v.append(int(abs(random.gauss(6e6,2e6))))
        return c,h,l,v
    url=f"https://query1.finance.yahoo.com/v8/finance/chart/{code}.JK?range=2y&interval=1d"
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
    with urllib.request.urlopen(req,timeout=25) as r: j=json.load(r)
    res=j["chart"]["result"][0]; q=res["indicators"]["quote"][0]
    c=[];h=[];l=[];v=[]
    for i in range(len(res["timestamp"])):
        if q["close"][i] is None: continue
        c.append(q["close"][i]); h.append(q["high"][i]); l.append(q["low"][i]); v.append(q["volume"][i] or 0)
    return c,h,l,v

def send(text):
    if DRY or not TG_TOKEN:
        print("[DRY-RUN OUTPUT]\n"+text); return
    data=urllib.parse.urlencode({"chat_id":TG_CHAT,"text":text,"disable_web_page_preview":"true"}).encode()
    req=urllib.request.Request(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",data=data)
    with urllib.request.urlopen(req,timeout=25) as r: print(r.read().decode()[:200])

def rp(x): return "Rp"+f"{round(x):,}".replace(",",".")

def main():
    fund=json.load(open("fundamental.json")) if os.path.exists("fundamental.json") else {}
    state=json.load(open(STATE)) if os.path.exists(STATE) else {}
    today=datetime.date.today().isoformat()
    results=[]
    for code in UNIVERSE:
        try:
            c,h,l,v=fetch(code,DRY)
            r=analyze(code,c,h,l,v,fund.get(code))
            if r: results.append(r)
        except Exception as e: print("ERR",code,e)
    results.sort(key=lambda x:-x["score"])
    buys=[r for r in results if r["status"] in ("STRONG_BUY","BUY")]
    watch=[r for r in results if r["status"] in ("WATCH","WAIT")][:5]

    if buys:
        lines=[f"ALARM SAHAM BEI - {today}",""]
        for r in buys:
            key=f"{today}:{r['code']}"
            if state.get(key): continue
            state[key]=True
            lines += [f"{r['code']} - {r['status'].replace('_',' ')}",
                      f"Harga {rp(r['last'])} | Skor {r['score']}/100",
                      f"Entry {rp(r['entry'])} (maks {rp(r['emax'])})",
                      f"SL {rp(r['sl'])}",
                      f"TP1 {rp(r['tp1'])} | TP2 {rp(r['tp2'])}",
                      f"R/R 1:{r['rr']:.2f} | {r['lot']} lot (~{rp(r['est'])})",
                      f"Potensi bersih {r['net']:+.1f}% | RSI {r['rsi']} | Vol {r['rvol']}x",""]
        lines.append("Bukan ajakan membeli. Verifikasi harga di Stockbit.")
        send("\n".join(lines))
    else:
        msg=f"NO BUY SIGNAL - {today}\nTidak ada saham yang lolos semua filter hari ini."
        if watch: msg+="\nPantauan: "+", ".join(f"{r['code']}({r['score']})" for r in watch)
        send(msg)

    if not DRY: json.dump(state,open(STATE,"w"))
    print("selesai:",len(results),"dianalisis,",len(buys),"sinyal beli")

if __name__=="__main__": main()
