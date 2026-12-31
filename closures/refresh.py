"""Daily closure update. Safe by default: new closures go live by themselves, but a lane only REOPENS once a person has approved it.
  python3 refresh.py            fetch, compare, publish what is safe, write review.md for the rest
  python3 refresh.py --approve  same, and accept the reopened lanes
Exit code 0 always unless nothing could be fetched, so one council's outage never takes the feed down."""
import json,os,sys,subprocess,urllib.request,hashlib,re,datetime
H=os.path.dirname(os.path.abspath(__file__));P=lambda *a:os.path.join(H,*a)
BASE=os.environ.get('SRC','https://raw.githubusercontent.com/LPSD-1/trailblazer-datasets/main/tro/')
FILES={f'{n}.json':f'council/{n}.json' for n in 'bracknell-prow-tros ceredigion-closures devon-closures dorset-closures essex-prow-tros hertfordshire-ptros lancashire-closures northumberland-closures order-register somerset-closures suffolk-prow-tros suffolk-ttros wiltshire-closures'.split()}
HANTS=os.environ.get('HANTS','https://maps.hants.gov.uk/maps/rest/services/WebsiteApplications/rightsofway_definitive/MapServer/0/query')
APPROVE='--approve' in sys.argv;today=datetime.date.today().isoformat();flags=[]
load=lambda p,d:json.load(open(p)) if os.path.exists(p) else d
def get(u): return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'unsurfaced-closures/1.0'}),timeout=40).read()
dates=load(P('dates.json'),{});old=load(P('closures.json'),{'lanes':{},'src':[],'on':[],'url':[],'lists':{}});got=0
try:
    made=json.loads(get(BASE+'index.json'))['generated'];age=(datetime.date.today()-datetime.date.fromisoformat(made)).days
    if age>7: flags.append(f'The shared register has not been rebuilt for {age} days. Dates below are held back until it is.')
except Exception as e: made=None;flags.append(f'Could not read the register date ({type(e).__name__}).')
for f,u in FILES.items():
    try: d=json.loads(get(BASE+u));n=len(d['items']);d['source']['name']
    except Exception as e: flags.append(f'{f}: could not be read ({type(e).__name__}). Kept the copy from {dates.get(f,"before")}.');continue
    was=len(load(P('cache',f),{'items':[]})['items'])
    if was>=5 and n<was*.7 and not APPROVE: flags.append(f'{f}: dropped from {was} orders to {n}. Kept the old copy.');continue
    json.dump(d,open(P('cache',f),'w'));got+=1
    if made: dates[f]=min(made,today)
if not got: sys.exit('Nothing could be read, so nothing was changed.')
for _u in ('https://www.hants.gov.uk/robots.txt','https://www.hants.gov.uk/landplanningandenvironment/rightsofway/vehicles/tro'):  # one-off: why is the old page refused?
    try: r=urllib.request.urlopen(urllib.request.Request(_u,headers={'User-Agent':'unsurfaced-closures/1.0'}),timeout=40);print('DIAG',_u,r.status,dict(r.headers).get('Server'))
    except Exception as e: print('DIAG',_u,getattr(e,'code',e),{k:v for k,v in dict(getattr(e,'headers',None) or {}).items() if k.lower() in('server','cf-mitigated','cf-ray','retry-after','content-type','x-azure-ref','via')},(e.read()[:300] if hasattr(e,'read') else ''))
# Hampshire: read the council's own map service, the one behind its public closures map. It holds permanent orders and temporary closures.
try:
    r=json.loads(get(HANTS+'?where=1%3D1&outFields=*&outSR=4326&geometryPrecision=6&returnGeometry=true&f=geojson'))
    if r.get('exceededTransferLimit') or len(r['features'])<50: raise ValueError('short answer')
    json.dump(r,open(P('hampshire-raw.json'),'w'));dates['hampshire-map.json']=today
    print('Hampshire map service:',len(r['features']),'closures')
except Exception as e: flags.append(f'Hampshire map service: could not be read ({type(e).__name__} {getattr(e,"code","")}). Kept the copy from {dates.get("hampshire-map.json","before")}.')
json.dump(dates,open(P('dates.json'),'w'),indent=1)
subprocess.run([sys.executable,P('build.py')],check=True,stdout=subprocess.DEVNULL)
new=load(P('closures.json'),{});O,N=old['lanes'],new['lanes']
def ix(L,v):
    if v not in L: L.append(v)
    return L.index(v)
added=[i for i in N if i not in O];held=[];more=[]
for i,o in O.items():
    if o[6] and o[6]<today: continue               # ran out on its own date
    n=N.get(i)
    if n and not(o[0]&~n[0] or o[1]&~n[1] or(o[2] and not n[2] and not(n[0]|n[1]))): 
        if n[:3]!=o[:3]: more.append(i)
        continue
    held.append(i)
    if not APPROVE:
        k=list(o);s=old['src'][o[3]];fresh=s not in new['src'];k[3]=ix(new['src'],s);k[4]=ix(new['url'],old['url'][o[4]])
        if fresh: new['on'].append(old['on'][o[3]])
        if n: k[0]|=n[0];k[1]|=n[1]
        N[i]=k
if len(added)>60 and O and not APPROVE:
    json.dump(old,open(P('closures.json'),'w'),ensure_ascii=False,separators=(',',':'));flags.append(f'{len(added)} lanes closed in one go, which looks wrong. Nothing was published.');added=[]
else: json.dump(new,open(P('closures.json'),'w'),ensure_ascii=False,separators=(',',':'))
row=lambda i,L,J:f'- `{i}` ({J["src"][L[i][3]]}, {L[i][5] or "no ref"})'
R=[f'# Closures, {today}','',f'{len(new["lanes"])} lanes carry an official order. {len(added)} newly closed, {len(more)} made stricter, {len(held)} '+('reopened with your approval.' if APPROVE else 'waiting for your approval to reopen.')]
if held: R+=['','## Reopened' if APPROVE else '## Council list no longer shows these. Still marked closed until approved']+[row(i,O,old) for i in held]
if flags: R+=['','## Needs a look']+['- '+f for f in flags]
if added: R+=['','## New closures, already live']+[row(i,N,new) for i in added if i in N]
open(P('review.md'),'w').write('\n'.join(R)+'\n');open(P('needs_review'),'w').write('1' if (held and not APPROVE) or flags else '0');print('\n'.join(R))
