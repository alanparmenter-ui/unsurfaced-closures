"""Turn OpenStreetMap into a small road network a phone can plan on by itself.
Usage: python3 roads.py <in.osm.pbf> <outdir> [--min-nodes N]   (cells.json next to this file lists where our lanes are)
Public roads go in, plus tracks that lie on a lane from our own map (kind 5): the phone only uses one of those if the lane is open
that day. Any other track, private roads, driveways and car parks never go in, so a route can't use them.
Output (ODbL, © OpenStreetMap contributors): index.json, 0/x_y.bin (every road, about 14 km squares), 1/x_y.bin (tertiary and above, for long hops)."""
import sys,os,json,re,time,datetime,shutil
import numpy as np, osmium
from array import array
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
SRC,OUT=sys.argv[1:3];MINN=int(sys.argv[sys.argv.index('--min-nodes')+1]) if '--min-nodes' in sys.argv else 0
HERE=os.path.dirname(os.path.abspath(__file__));t0=time.time();say=lambda *a:print(f'{time.time()-t0:6.0f}s',*a,flush=True)
# class: 0 minor, 1 main, 2 motorway (never start or stop on one), 3 service road, 4 ferry, 5 one of our lanes
KMH=dict(motorway=(2,100),motorway_link=(2,50),trunk=(1,85),trunk_link=(1,45),primary=(1,65),primary_link=(1,35),secondary=(1,55),secondary_link=(1,30),tertiary=(1,45),tertiary_link=(1,25),unclassified=(0,35),residential=(0,25),living_street=(0,10),service=(3,15),track=(5,13),path=(5,13),bridleway=(5,13),byway=(5,13),footway=(5,13),cycleway=(5,13))
TOP=dict(unclassified=56,tertiary=72,residential=48,service=24)
SHUT={'no','private','agricultural','forestry','agricultural;forestry','delivery','military','permit','customers','emergency','psv','bus','residents','employees','staff'}
WALL={'bollard','block','jersey_barrier','debris','cycle_barrier','stile','kissing_gate','horse_stile','planter','log','motorcycle_barrier','full-height_turnstile','turnstile','swing_gate_closed','height_restrictor_low','wicket_gate','hampshire_gate_locked'}
NEVER={'driveway','parking_aisle','drive-through','emergency_access','private','slipway'}
CELLS=set(json.load(open(HERE+'/cells.json'))) if os.path.exists(HERE+'/cells.json') else None
LANE=np.load(HERE+'/onlane.npz')['c'] if os.path.exists(HERE+'/onlane.npz') else np.zeros(0,np.int64)
cell=lambda x,y:int((x+10)/.02)*100000+int((y-49)/.0125)
def access(t):
    for k in('motorcar','motor_vehicle','vehicle','access'):
        v=t.get(k)
        if v: return v.strip().lower()
def mph(v):
    m=re.match(r'\s*(\d+(?:\.\d+)?)\s*(mph)?',v or '')
    if m: return float(m[1])*(1.609 if m[2] else 1)
    v=(v or '').lower();return 113 if 'motorway' in v or 'nsl_dual' in v else 97 if 'nsl_single' in v or 'national' in v else None
R=array('q');X=array('i');Y=array('i');WO=array('q',[0]);WC=array('b');WV=array('f');W1=array('b');BLOCK=set();FW=[]
class H(osmium.SimpleHandler):
    def node(s,n):
        b=n.tags.get('barrier')
        if not b: return
        a=access(n.tags)
        if a in SHUT or n.tags.get('locked')=='yes' or(b in WALL and a not in('yes','permissive','designated','destination')): BLOCK.add(n.id)
    def way(s,w):
        t=w.tags;h=t.get('highway');f=t.get('route')=='ferry' and not h
        if not f and h not in KMH: return
        a=access(t)
        if a in SHUT or t.get('area')=='yes' or t.get('impassable')=='yes' or t.get('construction')=='yes': return
        if f:
            if a not in('yes','designated','permissive','destination'): return
            c,v=4,12
            m=re.fullmatch(r'(?:PT)?(?:(\d+)[:H])?(\d+)(?:M|:\d+)?',t.get('duration') or '')
            FW.append((len(WC),(int(m[1] or 0)*60+int(m[2])) if m else 0))
        else:
            c,v=KMH[h];m=mph(t.get('maxspeed'))
            if h=='service' and t.get('service') in NEVER: return
            if m: v=min(m*.8,TOP.get(h,999)) if m*.8>v else m*.9
            if a=='destination': v=min(v,12)
            if re.search(r'unpaved|gravel|dirt|ground|mud|grass|earth|sand|compacted',t.get('surface') or ''): v=min(v,24)
        try: p=[(n.ref,n.location.lon,n.location.lat) for n in w.nodes if n.location.valid()]
        except osmium.InvalidLocationError: return
        if len(p)<2 or len(p)!=len(w.nodes): return
        if c==3 and CELLS is not None and not any(cell(x,y) in CELLS for _,x,y in p): return
        o=t.get('oneway:motor_vehicle') or t.get('oneway');o=-1 if o in('-1','reverse') else 1 if o in('yes','true','1') or(o!='no' and(t.get('junction') in('roundabout','circular') or c==2)) else 0
        if t.get('oneway')=='reversible': return
        if o==-1: p.reverse();o=1
        for r,x,y in p: R.append(r);X.append(round(x*1e6));Y.append(round(y*1e6))
        WO.append(len(R));WC.append(c);WV.append(v);W1.append(o)
H().apply_file(SRC,locations=True,idx='flex_mem');say(len(WC),'ways',len(R),'points',len(BLOCK),'barriers')
R=np.array(R,dtype=np.int64);X=np.array(X,dtype=np.int32);Y=np.array(Y,dtype=np.int32);WO=np.array(WO);WC=np.array(WC);_g=lambda x,y:((x+10_000_000)//400).astype(np.int64)*1_000_000+((y-49_000_000)//250);on=np.isin(_g(X,Y),LANE)
WV=np.array(WV);W1=np.array(W1)
u,inv,cnt=np.unique(R,return_inverse=True,return_counts=True);first=np.zeros(len(R),bool);first[WO[:-1]]=1;last=np.zeros(len(R),bool);last[WO[1:]-1]=1
wall=np.isin(u,np.fromiter(BLOCK,dtype=np.int64,count=len(BLOCK)))[inv];cut=(cnt[inv]>1)|first|last|wall
# junction ids; a blocked point becomes a separate dead end on each side
P=np.flatnonzero(cut);same=np.repeat(np.arange(len(WC)),np.diff(WO))
s,e=P[:-1],P[1:];ok=same[s]==same[e];s,e=s[ok],e[ok];w=same[s]
seg=np.zeros(len(R));dx=np.diff(X)/1e6*np.cos(np.radians(Y[:-1]/1e6));dy=np.diff(Y)/1e6;seg[1:]=np.hypot(dx,dy)*111200;C=np.cumsum(seg);L=C[e]-C[s]
T=L/(WV[w]/3.6)
for i,m in FW:
    q=w==i;T[q]=(m*60 if m else T[q].sum())*L[q]/max(L[q].sum(),1)+(1200 if q.any() and L[q].sum()>1500 else 600)/max(q.sum(),1)
a,b=inv[s].astype(np.int64),inv[e].astype(np.int64);n=len(u);wa,wb=wall[s],wall[e];k=n;a[wa]=np.arange(k,k+wa.sum());k+=wa.sum();b[wb]=np.arange(k,k+wb.sum());k+=wb.sum()
NX=np.zeros(k,np.int64);NY=np.zeros(k,np.int64);NX[a]=X[s];NY[a]=Y[s];NX[b]=X[e];NY[b]=Y[e];c=WC[w];o=W1[w];say(len(a),'pieces')
# keep a stretch of track only where it runs along one of our lanes
CO=np.cumsum(np.r_[0,on]);share=(CO[e+1]-CO[s])/(e-s+1);mid=(s+e)//2;good=(c!=5)|((share>=.8)&on[mid]);a,b,s,e,w,L,T,c,o=(z[good] for z in(a,b,s,e,w,L,T,c,o));say((c==5).sum(),'pieces of our lanes,',round(L[c==5].sum()/1609),'miles')
# throw away islands of road you can't drive to and back from
A=np.r_[a,b[o==0]];B=np.r_[b,a[o==0]];_,lab=connected_components(coo_matrix((np.ones(len(A),np.int8),(A,B)),shape=(k,k)),directed=True,connection='strong')
size=np.bincount(lab);big=max(20,min(400,size.max()//50));keep=(size[lab[a]]>=big)&(lab[a]==lab[b])|((c==4)&(size[lab[a]]>=big)&(size[lab[b]]>=big));say('kept',keep.sum(),'of',len(keep),'pieces in networks of',sorted(size[size>=big].tolist())[::-1][:8])
E=[(int(a[i]),int(b[i]),float(T[i]),float(L[i]),int(c[i]),int(o[i]),((int(s[i]),int(e[i]),0),)) for i in np.flatnonzero(keep)]
def join(E,fix=frozenset()):
    """merge through points where exactly two pieces of the same kind meet"""
    E=list(E);D={}
    for i,x in enumerate(E): D.setdefault(x[0],[]).append(i);D.setdefault(x[1],[]).append(i)
    flip=lambda x:(x[1],x[0],x[2],x[3],x[4],x[5],tuple((p,q,1-r) for p,q,r in reversed(x[6])))
    for v,l in D.items():
        if len(l)!=2 or l[0]==l[1] or v in fix: continue
        i,j=l;x,y=E[i],E[j]
        if x is None or y is None or x[4]!=y[4] or x[5]!=y[5] or x[0]==x[1] or y[0]==y[1] or x[4]==4: continue
        if x[1]!=v:
            if x[5]: 
                if y[1]!=v: continue
                x,y=y,x
            else: x=flip(x)
        if y[0]!=v:
            if y[5]: continue
            y=flip(y)
        if x[1]!=v or y[0]!=v or x[0]==y[1]: continue
        z=(x[0],y[1],x[2]+y[2],x[3]+y[3],max(x[4],y[4]),x[5],x[6]+y[6]);E[i]=z;E[j]=None
        for q in(x[0],y[1]):
            m=D[q]
            if j in m: m[m.index(j)]=i
    return [x for x in E if x]
E1=join([x for x in E if x[4] in(1,2,4)]);E0=join(E,{v for x in E1 for v in x[:2]});say('edges',len(E0),'all,',len(E1),'main')
# every point the main network uses must exist in the full one too
have=set();[have.update(x[:2]) for x in E0];top=set();[top.update(x[:2]) for x in E1];lost=top-have;say('main points missing from full network',len(lost))
def simple(p,tol=4):
    if len(p)<3: return p
    q=np.array(p,dtype=float)/1e6;q=np.c_[q[:,0]*70000,q[:,1]*111200];kp={0,len(p)-1};st=[(0,len(p)-1)]
    while st:
        i,j=st.pop()
        if j-i<2: continue
        A,B=q[i],q[j];d=B-A;M=q[i+1:j]-A;tt=np.clip((M@d)/max(d@d,1e-9),0,1);r=np.hypot(*(M-tt[:,None]*d).T);x=int(r.argmax())
        if r[x]>tol: x+=i+1;kp.add(x);st+=[(i,x),(x,j)]
    return [p[i] for i in sorted(kp)]
def shape(x):
    p=[]
    for s_,e_,r in x[6]:
        q=list(zip(X[s_:e_+1].tolist(),Y[s_:e_+1].tolist()));q=q[::-1] if r else q;p+=q[1:] if p else q
    return simple(p)
# two different junctions on the same spot would be read as one: nudge
seen={}
for v in sorted(have|top):
    key=(int(NX[v]),int(NY[v]))
    while key in seen: key=(key[0]+1,key[1])
    seen[key]=v;NX[v],NY[v]=key
def pack(E,gx,gy,main):
    G={}
    for x in E:
        p=shape(x);p[0]=(int(NX[x[0]]),int(NY[x[0]]));p[-1]=(int(NX[x[1]]),int(NY[x[1]]));cs=set()
        for (x0,y0),(x1,y1) in zip(p,p[1:]):
            m=max(1,int(max(abs(x1-x0)/gx,abs(y1-y0)/gy)*4)+1)
            for i in range(m+1): cs.add((int((x0+(x1-x0)*i/m+1e7)//gx),int((y0+(y1-y0)*i/m)//gy)))
        for k in cs: G.setdefault(k,[]).append((x,p,len(cs)>1))
    out={}
    for k,l in G.items():
        by=bytearray()
        def vi(n):
            while n>127: by.append(n&127|128);n>>=7
            by.append(n)
        zz=lambda n:vi(n*2 if n>=0 else -2*n-1)
        N=sorted({v for x,_,_ in l for v in x[:2]},key=lambda v:(NY[v]//4000,NX[v]));I={v:i for i,v in enumerate(N)};px,py=int(k[0]*gx-1e7),int(k[1]*gy);vi(len(N))
        for v in N: x,y=int(NX[v]),int(NY[v]);zz(x-px);zz(y-py);px,py=x,y
        bits=[int(v in main) for v in N]
        for i in range(0,len(bits),7): vi(sum(b_<<j for j,b_ in enumerate(bits[i:i+7])))
        l.sort(key=lambda z:(I[z[0][0]],I[z[0][1]]));vi(len(l));la=0
        for x,p,d in l:
            i,j=I[x[0]],I[x[1]];vi(i-la);zz(j-i);la=i;vi(max(1,round(x[2])));vi(max(1,round(x[3])));vi(x[4]|x[5]<<3|d<<4);vi(len(p)-2);qx,qy=round(p[0][0]/10),round(p[0][1]/10)
            for m in p[1:-1]: mx,my=round(m[0]/10),round(m[1]/10);zz(mx-qx);zz(my-qy);qx,qy=mx,my
        out[k]=bytes(by)
    return out
shutil.rmtree(OUT,ignore_errors=True);idx=dict(v=datetime.date.today().strftime('%Y%m%d'),g=[[200000,125000],[1000000,500000]],t=[[],[]],n=len(have))
for z,E_ in((0,E0),(1,E1)):
    os.makedirs(f'{OUT}/{z}');G=pack(E_,*idx['g'][z],top);tot=sum(map(len,G.values()));say('level',z,len(G),'tiles',round(tot/1e6,2),'MB, biggest',max(map(len,G.values()))//1024,'KB')
    for (x,y),v in sorted(G.items()): open(f'{OUT}/{z}/{x}_{y}.bin','wb').write(v);idx['t'][z].append(f'{x}_{y}')
json.dump(idx,open(OUT+'/index.json','w'),separators=(',',':'))
if len(have)<MINN: sys.exit(f'only {len(have)} junctions, expected at least {MINN}: not publishing')
if lost: sys.exit('too many main junctions missing')
say('done',len(have),'junctions')
