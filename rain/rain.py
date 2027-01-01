"""How wet the ground is likely to be at each lane, from rain that has already fallen.
England: Environment Agency rain gauges (Open Government Licence v3). Where no gauge is close, which is most of Wales:
hourly rain from MET Norway's weather model (CC BY 4.0), kept hour by hour so a late or missed run leaves no gap.
Output rain.json: {v, at, d (day it runs up to), c:{"x,y":[mm last 3 days, mm last 7 days, band 0-3, 0 gauges / 1 model]}}, squares of .15 by .1 degrees."""
import csv,io,json,os,sys,math,time,urllib.request,datetime as D,statistics as S,collections
H=os.path.dirname(os.path.abspath(__file__));OUT=os.environ.get('OUT',H);P=lambda *a:os.path.join(H,*a);Q=lambda f:os.path.join(OUT,f)   # code and saved data live on different branches
EA=os.environ.get('EA','https://environment.data.gov.uk/flood-monitoring');MET=os.environ.get('MET','https://api.met.no/weatherapi/locationforecast/2.0/compact')
UA='gone-laning/1.0 (https://gonelaning.co.uk; hello@gonelaning.co.uk)'
DAYS,NEAR,DX,DY=7,20000,.15,.1;PAUSE=float(os.environ.get('PAUSE','.15'))
def get(u,t=180): return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=t)
load=lambda p,d:json.load(open(p)) if os.path.exists(p) else d
def totals(lines):
    """15 minute readings -> {gauge: [mm, readings, biggest]}. Takes the fullest 15 minute series at each gauge."""
    R=csv.reader(lines);h=next(R);it=h.index('dateTime');im=h.index('measure');iv=h.index('value');T={}
    for r in R:
        if len(r)<=max(it,im,iv) or '-rainfall-' not in r[im] or '-t-15_min-mm' not in r[im]: continue
        try: v=float(r[iv].split('|')[0])
        except ValueError: continue
        q=T.setdefault(r[im].rsplit('/',1)[-1],[0,0,0]);q[1]+=1
        if v<0 or v>45: q[2]=999    # impossible: the heaviest 15 minutes ever seen in Britain is not much over this
        else: q[0]+=v;q[2]=max(q[2],v)
    G={}
    for k,q in T.items():
        g=k.split('-rainfall-')[0]
        if g not in G or q[1]>G[g][1]: G[g]=q
    return G
def good(G,hours):
    """gauges that reported at least four fifths of the time"""
    return {g:round(q[0],1) for g,q in G.items() if q[2]<999 and q[1]>=hours*4*.8 and q[0]<300}
def pages(day):
    out=[]
    for n in range(0,200000,10000):
        t=get(f'{EA}/data/readings.csv?parameter=rainfall&date={day}&_limit=10000&_offset={n}').read().decode().splitlines()
        out+=t if not out else t[1:]
        if len(t)<10001: break
    return out
def whole(day):
    try: return totals(io.TextIOWrapper(get(f'{EA}/archive/readings-{day}.csv'),encoding='utf8'))
    except Exception as e: print('archive',day,type(e).__name__,getattr(e,'code',''));return totals(pages(day))
def gauges():
    try:
        J=json.load(get(EA+'/id/stations?parameter=rainfall&_limit=5000'));G={s['stationReference']:[round(s['lat'],4),round(s['long'],4)] for s in J['items'] if isinstance(s.get('lat'),(int,float)) and s.get('stationReference')}
        if len(G)>700: json.dump(G,open(Q('gauges.json'),'w'),separators=(',',':'));return G
    except Exception as e: print('gauge list',type(e).__name__)
    return load(Q('gauges.json'),{})
def cells(lanes):
    C=collections.defaultdict(list)
    for o in lanes:
        for m in(o['c'][0],o['c'][len(o['c'])//2],o['c'][-1]): C[(math.floor(m[0]/DX),math.floor(m[1]/DY))].append(m)
    return {k:(S.fmean(p[0] for p in v),S.fmean(p[1] for p in v)) for k,v in C.items()}
far=lambda a,b:math.hypot((a[0]-b[0])*math.cos(math.radians((a[1]+b[1])/2)),a[1]-b[1])*111200
def band(days,month):
    """rain fades from the ground slowly in winter and faster in summer. days: newest first, mm"""
    k=.9 if month in(11,12,1,2,3) else .85 if month in(4,10) else .75
    s=sum(v*k**i for i,v in enumerate(days));return 3 if s>=32 else 2 if s>=16 else 1 if s>=6 else 0
def run(now=None):
    now=now or D.datetime.now(D.timezone.utc);today=now.date();st=load(Q('state.json'),{'days':{},'hours':{}});days=st['days'];hrs=st['hours']
    want=[(today-D.timedelta(i)).isoformat() for i in range(1,DAYS+1)]
    for d in want:
        if d in days: continue
        try:
            g=good(whole(d),24)
            if len(g)<500: raise ValueError(f'only {len(g)} gauges')
            days[d]=g
        except Exception as e: print(d,'not read',type(e).__name__,e)
    for d in list(days):
        if d not in want: del days[d]
    t={}
    if now.hour>=3:
        try: t=good(totals(pages(today.isoformat())),now.hour-2)
        except Exception as e: raise SystemExit(f'today’s readings could not be read ({type(e).__name__}), so the last good file stays')   # leaving today out would make wet ground look dry
        if len(t)<500: raise SystemExit(f'only {len(t)} gauges reporting today, so the last good file stays')
    G=gauges();lanes=[o for o in json.load(open(P('..','out.json'))) if o['T']!='X'];C=cells(lanes);out={};model={}
    line=[t]+[days.get(d,{}) for d in want]
    whole_enough=lambda v:(v[0] is not None or now.hour<3) and None not in v[1:3] and sum(x is None for x in v[3:])<2   # the newest days must all be there
    for k,p in C.items():
        nr=sorted((far(p,(g[1],g[0])),r) for r,g in G.items() if abs(g[0]-p[1])<.2 and abs(g[1]-p[0])<.33);nr=[r for d,r in nr if d<NEAR];v=[]
        for i,L in enumerate(line):
            q=[L[r] for r in nr if r in L][:3];v.append(S.median(q) if len(q)>1 else None)
        if whole_enough(v): out[k]=(v,0)
        else: model[k]=p
    fresh=0
    for k,p in model.items():
        q=hrs.setdefault(f'{k[0]},{k[1]}',{})
        try:
            for s in json.load(get(f'{MET}?lat={p[1]:.3f}&lon={p[0]:.3f}',40))['properties']['timeseries']:
                n=s['data'].get('next_1_hours')
                if n: q.setdefault(s['time'][:10],[None]*24)[int(s['time'][11:13])]=round(n['details']['precipitation_amount']*10)
            fresh+=1
        except Exception as e: print('model',k,type(e).__name__,getattr(e,'code',''))
        for d in list(q):
            if d<want[-1]: del q[d]
        time.sleep(PAUSE)
        v=[]
        for i in range(DAYS+1):
            d=(today-D.timedelta(i)).isoformat();u=[x for x in q.get(d,[])[:24 if i else now.hour] if x is not None];v.append(sum(u)/10 if len(u)>=(20 if i else max(1,now.hour*.8)) else None)
        if whole_enough(v): out[k]=(v,1)
    for k in list(hrs):
        if tuple(map(int,k.split(','))) not in model: del hrs[k]
    c={}
    for k,(v,src) in sorted(out.items()):
        a=[x or 0 for x in v];c[f'{k[0]},{k[1]}']=[round(sum(a[:3])),round(sum(a[:7])),band(a,today.month),src]
    if sum(1 for v in c.values() if not v[3])<300: raise SystemExit(f'only {len(c)} squares worked out, so nothing was changed')
    json.dump(st,open(Q('state.json'),'w'),separators=(',',':'),sort_keys=True)
    json.dump(dict(v=1,at=now.strftime('%Y-%m-%dT%H:%MZ'),c=c),open(Q('rain.json'),'w'),separators=(',',':'))
    print(len(C),'squares,',len(c),'known,',len(model),'without gauges,',fresh,'from the model, bands',dict(collections.Counter(v[2] for v in c.values())),os.path.getsize(Q('rain.json')),'bytes')
if __name__=='__main__': run()
