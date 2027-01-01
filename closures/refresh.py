"""Closure update. Runs by itself four times a day, because GitHub can start a scheduled job hours late or skip it. Everything counts in days, so extra runs change nothing.
- New closures go live the same day.
- A lane reopens by itself once its order has been missing from a healthy source for 14 days in a row.
- A source that fails keeps its last good copy. Only a fault that lasts 7 days, or a change too big to trust, asks for a person.
  python3 refresh.py            normal daily run
  python3 refresh.py --approve  accept everything that is waiting, now"""
import json,os,sys,subprocess,urllib.request,datetime
import hampshire,dtro
H=os.path.dirname(os.path.abspath(__file__));P=lambda *a:os.path.join(H,*a)
BASE=os.environ.get('SRC','https://raw.githubusercontent.com/LPSD-1/trailblazer-datasets/main/tro/')
FILES={f'{n}.json':f'council/{n}.json' for n in 'bracknell-prow-tros ceredigion-closures devon-closures dorset-closures essex-prow-tros hertfordshire-ptros lancashire-closures northumberland-closures order-register somerset-closures suffolk-prow-tros suffolk-ttros wiltshire-closures'.split()}
HANTS=os.environ.get('HANTS','https://maps.hants.gov.uk/maps/rest/services/WebsiteApplications/rightsofway_definitive/MapServer/0/query')
APPROVE='--approve' in sys.argv;T=datetime.date.fromisoformat(os.environ.get('TODAY') or datetime.date.today().isoformat());today=T.isoformat()
WAIT,FAULT,MANY=14,7,10
flags=[];notes=[];age=lambda d:(T-datetime.date.fromisoformat(d)).days
load=lambda p,d:json.load(open(p)) if os.path.exists(p) else d
def get(u): return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'unsurfaced-closures/1.0 (+https://github.com/alanparmenter-ui/unsurfaced-closures)'}),timeout=40).read()
dates=load(P('dates.json'),{});state=load(P('state.json'),{});bad=state.setdefault('bad',{});gone=state.setdefault('gone',{});old=load(P('closures.json'),{'lanes':{},'src':[],'on':[],'url':[],'lists':{}});got=0
def fault(k,msg):
    first=bad.setdefault(k,today);(flags if age(first)>=FAULT else notes).append(f'{k}: {msg} Since {first}. Using the last good copy.')
try:
    made=json.loads(get(BASE+'index.json'))['generated'];bad.pop('Shared register date',None)
    if age(made)>7: flags.append(f'The shared register has not been rebuilt for {age(made)} days. Dates are held back until it is.')
except Exception as e: made=None;fault('Shared register date',f'could not be read ({type(e).__name__}).')
for f,u in FILES.items():
    try: d=json.loads(get(BASE+u));n=len(d['items']);d['source']['name']
    except Exception as e: fault(f,f'could not be read ({type(e).__name__} {getattr(e,"code","")}).');continue
    was=len(load(P('cache',f),{'items':[]})['items'])
    if was>=5 and n<was*.7 and not APPROVE: fault(f,f'dropped from {was} orders to {n}.');continue
    bad.pop(f,None);json.dump(d,open(P('cache',f),'w'));got+=1
    if made: dates[f]=min(made,today)
if not got: sys.exit('Nothing could be read, so nothing was changed.')
# Hampshire: the council's map service, one polite request a day. Its website turns automated readers away until the council lets us in,
# so a refusal is expected and is not a fault. The day it is allowed, this starts working by itself.
if state.get('hants_asked')==today: HANTS=None
state['hants_asked']=today
try:
    if not HANTS: raise LookupError('already asked today')
    r=json.loads(get(HANTS+'?where=1%3D1&outFields=*&outSR=4326&geometryPrecision=6&f=geojson'))
    if r.get('exceededTransferLimit') or len(r['features'])<100: raise ValueError('short answer')
    json.dump(hampshire.convert(r,today),open(P('cache','hampshire-map.json'),'w'));state['hants']='open'
except Exception as e:
  if HANTS:
    since=load(P('cache','hampshire-map.json'),{'source':{'supplied':'?'}})['source']['supplied'].split()[-1]
    if state.get('hants')=='open': fault('Hampshire map service',f'stopped answering ({type(e).__name__} {getattr(e,"code","")}).')
    else: notes.append(f'Hampshire: the council site still turns automated readers away ({getattr(e,"code","") or type(e).__name__}). Using the copy read on {since}.')
else: bad.pop('Hampshire map service',None)
# England's national register of digital orders. Silent until the two secrets are set, then read once a day.
if os.environ.get('DTRO_ID') and os.environ.get('DTRO_KEY') and state.get('dtro_read')!=today:
    try:
        d,c=dtro.fetch(os.environ['DTRO_ID'],os.environ['DTRO_KEY'],[o['c'] for o in json.load(open(P('..','out.json'))) if o['T']!='X'],today)
        was=state.get('dtro_orders',0)
        if c['orders']<max(1,was*.7) and not APPROVE: raise ValueError(f'dropped from {was} orders to {c["orders"]}')
        json.dump(d,open(P('cache','dtro.json'),'w'));state['dtro_read']=today;state['dtro_orders']=c['orders'];bad.pop('National register',None)
        notes.append(f'National register: {c["orders"]} orders read, {c["closures"]} closures, {len(d["items"])} on or beside a lane.')
    except Exception as e: fault('National register',f'could not be used ({type(e).__name__} {getattr(e,"code","") or (str(e)[:120] if isinstance(e,ValueError) else "")}).')
json.dump(dates,open(P('dates.json'),'w'),indent=1)
subprocess.run([sys.executable,P('build.py'),today],check=True,stdout=subprocess.DEVNULL)
new=load(P('closures.json'),{});O,N=old['lanes'],new['lanes']
def ix(L,v):
    if v not in L: L.append(v)
    return L.index(v)
added=[i for i in N if i not in O];more=[];looser=[]
for i,o in O.items():
    if o[6] and o[6]<today or len(o)>8 and o[8]<today: gone.pop(i,None);continue   # ran out on its own date
    n=N.get(i)
    if n and not(o[0]&~n[0] or o[1]&~n[1] or(o[2] and not n[2] and not(n[0]|n[1]))):
        gone.pop(i,None)
        if n[:3]!=o[:3]: more.append(i)
        continue
    gone.setdefault(i,today);looser.append(i)
for i in list(gone):
    if i not in O: del gone[i]
ripe=[i for i in looser if age(gone[i])>=WAIT];stuck=len(ripe)>MANY and not APPROVE
if stuck: flags.append(f'{len(ripe)} lanes are due to reopen together, which looks wrong. Still marked closed.')
opened=looser if APPROVE else [] if stuck else ripe;held=[i for i in looser if i not in opened]
for i in opened: gone.pop(i,None)
for i in held:
    o=O[i];n=N.get(i);k=list(o);s=old['src'][o[3]];fresh=s not in new['src'];k[3]=ix(new['src'],s);k[4]=ix(new['url'],old['url'][o[4]])
    if fresh: new['on'].append(old['on'][o[3]])
    if n: k[0]|=n[0];k[1]|=n[1]
    N[i]=k
big=len(added)>60 and O and not APPROVE
if big: flags.append(f'{len(added)} lanes closed in one go, which looks wrong. Nothing was published.');added=[];new=old
json.dump(new,open(P('closures.json'),'w'),ensure_ascii=False,separators=(',',':'));json.dump(state,open(P('state.json'),'w'),indent=1)
row=lambda i,L,J,x='':f'- `{i}` ({J["src"][L[i][3]]}, {L[i][5] or "no ref"}){x}'
R=[f'# Closures, {today}','',f'{len(new["lanes"])} lanes carry an official order. {len(added)} newly closed, {len(more)} changed, {len(opened)} reopened, {len(held)} waiting to reopen.']
if flags: R+=['','## Needs a person']+['- '+f for f in flags]
if opened: R+=['','## Reopened today']+[row(i,O,old) for i in opened]
if held: R+=['','## No longer on the council list. Still shown closed until the wait is over']+[row(i,O,old,f', since {gone[i]}') for i in held]
if added: R+=['','## New closures, live']+[row(i,N,new) for i in added if i in N]
if notes: R+=['','## For information']+['- '+f for f in notes]
open(P('review.md'),'w').write('\n'.join(R)+'\n');open(P('needs_review'),'w').write('1' if flags else '0');print('\n'.join(R))
