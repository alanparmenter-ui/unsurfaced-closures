"""The Department for Transport's national register of digital traffic orders (D-TRO) -> the same shape as every other council list.
England only. Does nothing until the DTRO_ID and DTRO_KEY secrets exist. Only orders that lie along a mapped lane are kept."""
import json,re,csv,io,os,sys,math,base64,datetime,urllib.request,urllib.parse,collections
API=os.environ.get('DTRO_API','https://dtro.dft.gov.uk/v1');UA='gone-laning/1.0 (+https://gonelaning.co.uk; hello@gonelaning.co.uk)'
TYPES={'miscRoadClosure','miscPROWClosure','motorVehiclesProhibited','movementOrderProhibitedAccess','dimensionMaximumWidth'}
WALK={'footpath','bridleway','cycleTrack','restrictedByway'}   # never open to motors, so closing one changes nothing here
NOTYET={'permanentNoticeOfProposal'}
BIKE={'motorcycle','soloMotorcycle','mopedSmallMotorcycle'};MOTOR={'motorVehicle','anyVehicle'}
def wkt(s):
    """SRID=27700;LINESTRING(...), POLYGON(...) and their MULTI forms -> [kind, [list of points, ...]]"""
    m=re.match(r'\s*(?:SRID=(\d+);)?\s*(MULTI)?(LINESTRING|POLYGON|POINT)\s*Z?\s*(\(.*\))\s*$',s or '',re.S|re.I)
    if not m or m[1] not in(None,'27700'): return None,[]
    rings=[[tuple(float(v) for v in p.split()[:2]) for p in r.split(',') if p.strip()] for r in re.findall(r'\(([^()]+)\)',m[4])]
    return m[3].upper(),[r for r in rings if r and all(len(p)==2 and 0<p[0]<700000 and 0<p[1]<1300000 for p in r)]
def hatch(rings,step=25,limit=4e6):
    """an area becomes lines across it plus its edge, so lanes inside it are found by the ordinary line matching"""
    xs=[p[0] for r in rings for p in r];ys=[p[1] for r in rings for p in r]
    if not xs or (max(xs)-min(xs))*(max(ys)-min(ys))>limit: return None
    o=[r for r in rings if len(r)>1];y=min(ys)+step/2
    while y<max(ys):
        c=sorted(a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]) for r in rings for a,b in zip(r,r[1:]+r[:1]) if (a[1]>y)!=(b[1]>y))
        o+=[[(c[i],y),(c[i+1],y)] for i in range(0,len(c)-1,2)];y+=step
    return o
def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)
def kind(reg):
    t=reg.get('regulationType')
    if t: return t
    for d in walk(reg):   # version 4 files keep it one level down
        if d.get('regulationType'): return d['regulationType']
def vehicles(reg,typ):
    """-> vehicles, width, label. Anything not understood becomes a 'check this one' note, never an 'open'."""
    yes,no,other,width=set(),set(),False,None
    for c in walk(reg):
        v=c.get('vehicleCharacteristics')
        if not isinstance(v,dict): continue
        t=v.get('vehicleType');t=set(t if isinstance(t,list) else [t] if t else [])
        for w in walk(v.get('maximumWidthCharacteristic') or {}):
            for k,n in w.items():
                if 'idth' in k and isinstance(n,(int,float)): width=n
        rest=set(v)-{'vehicleType','vehicleUsage','maximumWidthCharacteristic'}
        if t: (no if c.get('negate') else yes).update(t)
        if rest and not c.get('negate'): other=True
    if typ=='dimensionMaximumWidth' or width: return ('vehicles_over_width',width,None) if width else ('some',None,'A width limit applies')
    if other: return 'some',None,'Some vehicles are banned'
    if yes and not yes&MOTOR:
        if 'car' in yes and yes&BIKE: return 'motor_vehicles',None,None
        if 'car' in yes: return 'motor_vehicles_except_motorcycles',None,None
        return 'some',None,'Motorbikes are banned' if yes<=BIKE else 'Some vehicles are banned'
    if no&BIKE: return 'motor_vehicles_except_motorcycles',None,None
    return ('motor_vehicles' if typ in('motorVehiclesProhibited','movementOrderProhibitedAccess') else 'all_vehicles'),None,None
def times(reg):
    """-> first day, last day, whether it only applies at certain times. A placeholder record is not an order."""
    S,E,part,real,open_=[],[],False,False,False
    for d in walk(reg):
        t=d.get('timeValidity')
        if not isinstance(t,dict): continue
        if t.get('isPlaceholderTro'): continue
        real=True
        if t.get('start'): S.append(t['start'][:10])
        if t.get('end'): E.append(t['end'][:10])
        else: open_=True
        part|=bool(t.get('validPeriod') or t.get('exceptionPeriod'))
    return real,min(S) if S else None,None if open_ or not E else max(E),part
def orders(doc,tra=''):
    doc=doc.get('data') or doc;src=doc.get('source') or {}
    if src.get('actionType')=='fullRevoke': return
    for p in src.get('provision') or []:
        point=p.get('orderReportingPoint') or ''
        if p.get('actionType')=='fullRevoke' or point in NOTYET or 'evocation' in point: continue
        regs=p.get('regulation') or [];regs=regs if isinstance(regs,list) else [regs]
        for reg in regs:
            typ=kind(reg)
            if typ not in TYPES: continue
            real,start,end,part=times(reg)
            if not real: continue
            temp=bool(re.match('ttro|special|experimental',point))
            if temp and not end:   # the law caps a temporary order at 18 months
                y=datetime.date.fromisoformat(start or p.get('comingIntoForceDate') or src.get('madeDate') or '2000-01-01');end=(y+datetime.timedelta(days=548)).isoformat()
            v,w,lab=vehicles(reg,typ)
            if part: v,lab='some','Closed at certain times'
            G=[]
            for g in p.get('regulatedPlace') or []:
                if g.get('type')=='diversionRoute' or g.get('bywayType') in WALK: continue
                for d in walk(g):
                    for k in('linestring','directedLineString','polygon'):
                        if isinstance(d.get(k),str):
                            n,r=wkt(d[k]);r=hatch(r) if n=='POLYGON' else r
                            G+=[l for l in r or [] if len(l)>1]
            if G: yield dict(authority=tra,source_name=(tra or 'National traffic order register')+' - D-TRO',form='temporary' if temp else 'permanent',vehicles=v,width_m=w,label=lab,start=start,end=end,ref=str(src.get('reference') or p.get('reference') or '')[:60],title=str(src.get('troName') or '')[:160],url='',osgb=G)
def near(lanes):
    """squares of 30 m that hold a lane. lanes: lists of lon, lat"""
    from pyproj import Transformer
    t=Transformer.from_crs(4326,27700,always_xy=True);S=set()
    for c in lanes:
        x,y=t.transform([p[0] for p in c],[p[1] for p in c])
        for a,b in zip(zip(x,y),list(zip(x,y))[1:]):
            n=max(1,int(math.dist(a,b)/15))
            for i in range(n+1): S.add((int((a[0]+(b[0]-a[0])*i/n)//30),int((a[1]+(b[1]-a[1])*i/n)//30)))
    return S
def touches(G,S):
    hit=set()
    for l in G:
        for a,b in zip(l,l[1:]):
            n=max(1,int(math.dist(a,b)/15))
            for i in range(n+1):
                x,y=int((a[0]+(b[0]-a[0])*i/n)//30),int((a[1]+(b[1]-a[1])*i/n)//30)
                if any((x+u,y+v) in S for u in(-1,0,1) for v in(-1,0,1)): hit.add((x,y))
                if len(hit)>1: return True
    return False
def convert(rows,lanes,today):
    """rows: (order as JSON text, council name). Returns the list and a count of what was left out."""
    from pyproj import Transformer
    S=near(lanes);back=Transformer.from_crs(27700,4326,always_xy=True);N=collections.Counter();items=[]
    for text,tra in rows:
        N['orders']+=1
        if not any(t in text for t in TYPES): continue
        try: L=list(orders(json.loads(text),tra))
        except Exception as e: N['unreadable']+=1;continue
        for o in L:
            N['closures']+=1
            if o['end'] and o['end']<today: N['over']+=1;continue
            G=o.pop('osgb')
            if not touches(G,S): N['not on a lane']+=1;continue
            o['geometry']=dict(type='MultiLineString',coordinates=[[[round(v,6) for v in back.transform(*p)] for p in l] for l in G]);items.append(o)
    if N['orders'] and N['unreadable']>max(20,N['orders']*.05): raise ValueError(f'{N["unreadable"]} of {N["orders"]} orders could not be read')
    items.sort(key=lambda o:(o['authority'],o['ref'],o['start'] or ''))
    return dict(source=dict(name='National traffic order register',supplied='D-TRO '+today,licence='Department for Transport D-TRO service'),items=items),N
def table(f):
    """the service's own download is a CSV with each order as JSON in one of the columns"""
    csv.field_size_limit(1<<30);R=csv.reader(f);head=next(R);tc=next((i for i,h in enumerate(head) if re.search(r'tra.?name',h,re.I)),None);jc=None
    for r in R:
        if jc is None:
            jc=next((i for i,c in enumerate(r) if c.lstrip().startswith('{') and '"source"' in c),None)
            if jc is None: raise ValueError('no order column among: '+', '.join(head)[:200])
        if len(r)>jc: yield r[jc],(r[tc].strip() if tc is not None and len(r)>tc else '')
def fetch(cid,key,lanes,today):
    def call(u,h,data=None): return urllib.request.urlopen(urllib.request.Request(u,data=data,headers={'User-Agent':UA,**h}),timeout=300)
    tok=json.load(call(API+'/oauth-generator',{'Authorization':'Basic '+base64.b64encode(f'{cid}:{key}'.encode()).decode(),'Content-Type':'application/x-www-form-urlencoded'},b'grant_type=client_credentials'))['access_token']
    u=call(API+'/dtros/all',{'Authorization':'Bearer '+tok}).read().decode().strip().strip('"')
    if API.startswith('https') and (urllib.parse.urlparse(u).scheme!='https' or not (urllib.parse.urlparse(u).hostname or '').endswith(('.googleapis.com','.dft.gov.uk'))): raise ValueError('unexpected download address')
    return convert(table(io.TextIOWrapper(call(u,{}),encoding='utf-8-sig',newline='')),lanes,today)
