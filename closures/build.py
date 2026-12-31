"""Turns councils' own closure lists into one small file, closures.json, that the site reads.
Usage: python3 build.py [YYYY-MM-DD]. Sources live in cache/ (see refresh.py). Orders are matched to lanes by the line on the map."""
import json,glob,math,re,sys,os,datetime,collections
from pyproj import Transformer
H=os.path.dirname(os.path.abspath(__file__));ROOT=os.path.dirname(H);sys.path.insert(0,ROOT)
AT=H+'/dates.json';DATES=json.load(open(AT)) if os.path.exists(AT) else {}  # when each list was last read
ONS={}
def seen(src,d):
    if d: ONS[src]=min(ONS.get(src,d),d)
TODAY=datetime.date.fromisoformat(sys.argv[1]) if len(sys.argv)>1 else datetime.date.today()
ALL=4095;KX=lambda la:111320*math.cos(math.radians(la));KY=111200
# These sources hold the council's whole list of byway orders, so a lane that is not on the list can say so.
FULL={'Suffolk':'Suffolk County Council','Essex':'Essex County Council','Northumberland':'Northumberland County Council','Hertfordshire':'Hertfordshire County Council','Hampshire':'Hampshire County Council','East Sussex':'East Sussex County Council','Surrey':'Surrey County Council','Central Bedfordshire':'Central Bedfordshire Council','West Northamptonshire':'West Northamptonshire Council','North Northamptonshire':'North Northamptonshire Council','Bracknell Forest':'Bracknell Forest Council'}
def months(a,b):
    """months with any closed day in them, from mm-dd to mm-dd"""
    a=int(a[:2]);b=int(b[:2]) if b[3:5]!='01' or b[:2]==a else (int(b[:2])-2)%12+1
    m=0;i=a
    while 1:
        m|=1<<(i-1)
        if i==b: return m
        i=i%12+1
def flat(g): return [g['coordinates']] if g['type']=='LineString' else g['coordinates'] if g['type']=='MultiLineString' else []
def dens(c,step=20):
    o=[]
    for a,b in zip(c,c[1:]):
        d=math.hypot((b[0]-a[0])*KX(a[1]),(b[1]-a[1])*KY);n=max(1,int(d/step))
        o+=[(a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n) for i in range(n)]
    return o+[tuple(c[-1][:2])]
out=json.load(open(ROOT+'/out.json'));lanes=[o for o in out if o['T']!='X']
for o in lanes:
    o['d']=dens(o['c']);xs=[p[0] for p in o['c']];ys=[p[1] for p in o['c']];o['bb']=(min(xs)-.0006,min(ys)-.0004,max(xs)+.0006,max(ys)+.0004)
cell=collections.defaultdict(list)
for o in lanes:
    for k in {(int(p[0]*50//1),int(p[1]*50//1)) for p in o['d']}: cell[k].append(o)
orders=[];skipped=collections.Counter()
def add(**k): orders.append(k)
def rule(x):
    """-> car months, bike months, note. note set means: applies in part, or only to some vehicles, so check"""
    t=x.get('title','');v=x['vehicles'];w=x.get('width_m');lab=x.get('label') or ''
    m=re.search(r'(\d(?:\.\d+)?)\s?m',t) if re.search('width',t,re.I) else None
    if m: v,w='vehicles_over_width',float(m[1])
    mask=months(x['season']['from'],x['season']['to']) if x.get('season') else ALL
    if v in('motor_vehicles','all_vehicles','all_users'): return mask,mask,None
    if v=='motor_vehicles_except_motorcycles': return mask,0,None
    if v=='vehicles_over_width' and w: return (mask,0,None) if w<1.75 else (0,0,f'Width limit {w:g} m')
    return 0,0,(lab or 'Some vehicles are banned').split(' - ')[0]
for f in sorted(glob.glob(H+'/cache/*.json')):
    d=json.load(open(f));sd=re.search(r'20\d\d-\d\d-\d\d',d['source'].get('supplied') or '');day=sd[0] if sd else DATES.get(os.path.basename(f),'2026-12-30')
    for n in [d['source']['name']]+[x.get('source_name') or '' for x in d['items']]:
        if n: seen(n.split(' - ')[0],day)
    for x in d['items']:
        if x.get('end') and x['end']<TODAY.isoformat(): skipped['expired']+=1;continue
        if x.get('start') and x['start']>TODAY.isoformat(): skipped['not started']+=1;continue
        c,b,n=rule(x);G=[l for l in flat(x['geometry']) if len(l)>1]
        if not G: skipped['no line']+=1;continue
        end=x.get('end');add(area=x['authority'],src=(x.get('source_name') or d['source']['name']).split(' - ')[0],ref=x['ref'],car=c,bike=b,note=n,url=(x.get('url') or '').strip(),until=end if end and end<'2090' else None,temp=x['form']=='temporary' and not(end and end>'2090'),geo=G,late=os.path.basename(f)=='hampshire-map.json',tol=40 if os.path.basename(f)=='hampshire-map.json' else 22)
T=Transformer.from_crs(27700,4326,always_xy=True)
def en(s):
    e,n=s.split();e,n=(int(e),int(n)) if len(e)==6 else (int(e)*10+400000,int(n)*10+100000);return T.transform(e,n)
hants=[]
for l in open(H+'/hampshire.txt'):
    p,num,v,s,a,b=l.rstrip('\n').split('|');mask=ALL
    if s: mask=months(s[:2]+'-'+s[2:4],s[5:7]+'-'+s[7:9]) if s!='0831-0531' else ALL&~(1<<5|1<<6)
    hants.append(dict(p=p,num=num,car=mask,bike=mask if v=='mv' else 0,a=en(a),b=en(b)))
res={};report=collections.Counter();unm=[]
def put(o,r):
    q=res.get(o['id'])
    if q:
        adds=r['car']&~q['car'] or r['bike']&~q['bike'] or r['note'] and not q['note']
        if r['until'] and not q['until']:       # a temporary closure on top of a lasting order: remember when it ends
            if not adds: return
            q['after']=max(r['until'],q.get('after') or '')
        elif q['until'] and not r['until']: q.update(after=q['until'],until=None,temp=False,src=r['src'],ref=r['ref'],url=r['url'])
        elif q['until']: q['until']=max(q['until'],r['until'])
        q['car']|=r['car'];q['bike']|=r['bike'];q['note']=q['note'] or r['note']
    else: res[o['id']]=dict(r)
table=set()
def match(r):
    near=collections.defaultdict(list)
    for l in r['geo']:
        for p in dens(l,12): near[(int(p[0]*KX(52)//40),int(p[1]*KY//40))].append(p)
    cand={id(o):o for l in r['geo'] for p in dens(l,400) for i in(-1,0,1) for j in(-1,0,1) for o in cell.get((int(p[0]*50//1)+i,int(p[1]*50//1)+j),())}
    hit=0
    for o in cand.values():
        n=0
        for p in o['d']:
            k=(int(p[0]*KX(52)//40),int(p[1]*KY//40));kx=KX(p[1])
            if any(math.hypot((p[0]-q[0])*kx,(p[1]-q[1])*KY)<r['tol'] for i in(-1,0,1) for j in(-1,0,1) for q in near.get((k[0]+i,k[1]+j),())): n+=1
        s=n/len(o['d']);cov=s*o['L']
        if s<.1 or cov<40 and s<.6: continue
        if r['late'] and not o['id'].startswith('HP-'): continue
        hit=1
        if r['late'] and not r['temp'] and o['id'] in table: continue  # the council's order table has the exact dates
        base=dict(src=r['src'],ref=r['ref'],url=r['url'],until=r['until'],temp=r['temp'])
        if s>=.6: put(o,dict(base,car=r['car'],bike=r['bike'],note=r['note']))
        elif cov>=40: put(o,dict(base,car=0,bike=0,note=r['note'] or 'Part of this lane is closed'))
    report[(r['area'],'matched' if hit else 'unmatched')]+=1
    if not hit: unm.append((r['area'],r['ref']))
for r in orders:
    if not r['late']: match(r)
for r in hants:
    mid=((r['a'][0]+r['b'][0])/2,(r['a'][1]+r['b'][1])/2);best=[]
    L0=math.hypot((r['a'][0]-r['b'][0])*KX(51),(r['a'][1]-r['b'][1])*KY)
    for o in lanes:
        if not o['id'].startswith('HP-'): continue
        m=re.match(r'HP-\d+-(\w+)-',o['id'])
        if not m or m[1].lower()!=r['num'].lower(): continue
        q=[math.hypot((p[0]-mid[0])*KX(51),(p[1]-mid[1])*KY) for p in o['d']]
        if max(q)<L0*.62+350: best.append(o)
    for o in best: table.add(o['id']);put(o,dict(src='Hampshire County Council',ref=f"{r['p']} byway {r['num']}",url='https://www.hants.gov.uk/landplanningandenvironment/rightsofway/vehicles/tro',until=None,temp=False,car=r['car'],bike=r['bike'],note=None))
    report[('Hampshire','matched' if best else 'unmatched')]+=1
    if not best: unm.append(('Hampshire',r['p']+' '+r['num']))
for r in orders:
    if r['late']: match(r)
import official
for o in out: o.pop('off',None)
base={o['id']:list(o['a']) for o in out}
for o in official.apply(out):
    q=res.get(o['id'])
    if 'off' in o and q and o['a'][2]!=1 and (o['a'][0]|q['car'],o['a'][1]|q['bike'])!=(q['car'],q['bike']):  # the stricter order wins
        q.update(car=o['a'][0]|q['car'],bike=o['a'][1]|q['bike'],note=None,src=o['off'],until=None,temp=False)
    if 'off' in o and not q:
        a=o['a'];b=base[o['id']];u=a[2]==1;res[o['id']]=dict(src=o['off'],ref='',url='',until=None,temp=False,car=0 if u else a[0],bike=0 if u else a[1],note='A traffic order may apply' if u else None)
MAN=DATES.get('manual','2026-12-30');S=sorted({r['src'] for r in res.values()});U=sorted({r['url'] for r in res.values()})
js=dict(v=1,at=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),date=TODAY.isoformat(),src=S,on=[MAN if s=='Hampshire County Council' or s not in ONS else ONS[s] for s in S],url=U,lists={k:[v,MAN if k=='Hampshire' or 'Northamptonshire' in k else ONS.get(v) or DATES.get('order-register.json','2026-12-30')] for k,v in FULL.items()},lanes={i:[r['car'],r['bike'],r['note'] or 0,S.index(r['src']),U.index(r['url']),r['ref'],r['until'] or 0,1 if r['temp'] else 0]+([r['after']] if r.get('after') else []) for i,r in sorted(res.items())})
json.dump(js,open(H+'/closures.json','w'),ensure_ascii=False,separators=(',',':'))
if __name__=='__main__':
    print('lanes with an official order:',len(res),'| skipped',dict(skipped),'| size KB',os.path.getsize(H+'/closures.json')//1024)
    for k,v in sorted(report.items()): print('  ',*k,v)
    print('not on our map:',unm)
