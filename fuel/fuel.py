"""Twice-daily pump prices for the app. Official Fuel Finder data (OGL v3) as mirrored in an open repository
that saves each official file minutes after it is released. A bad or late file never replaces a good one."""
import csv,io,json,re,sys,os,urllib.request,datetime as D,statistics as S,collections
SRC='https://raw.githubusercontent.com/matthewgall/fuelfinder-archive/main/data.csv'
HERE=os.path.dirname(os.path.abspath(__file__));OUT=HERE+'/fuel.json';F=('B7S','E10','E5')
UTC=D.timezone.utc
def when(s):
    try: return D.datetime.strptime(s[:24],'%a %b %d %Y %H:%M:%S').replace(tzinfo=UTC)
    except ValueError: return None
CTY=set('Devon Cornwall Dorset Somerset Kent Surrey Essex Suffolk Norfolk Hampshire Wiltshire Sussex Hertfordshire Lancashire Cheshire Cumbria Shropshire Lincolnshire Yorkshire England Wales'.split())
KEEP={'BP','MFG','EG','UK','M&S','TFG','HKS','SGN','BWOC'}
def nice(s):
    s=re.sub(r'\s+',' ',(s or '').replace('- ',' ')).strip()
    if s.isupper() or s.islower(): s=' '.join(w if w in KEEP else '-'.join(x.capitalize() for x in w.split('-')) for w in s.upper().split(' '))
    s=re.split(r' [Tt]/[Aa] | [Tt]\/?[Aa] (?=[A-Z])',s)[0]
    return s.replace("'S","'s")[:42]
BR={'Tesco Extra':'Tesco','ASDA Fuel':'Asda','Asda Fuel':'Asda','Asda Express':'Asda','EG On The Move':'EG On the Move','Gulf Petrol Station':'Gulf',"Sainsburys":"Sainsbury’s","Sainsbury's":"Sainsbury’s"}
def build(text,now=None):
    now=now or D.datetime.now(UTC);R=list(csv.DictReader(io.StringIO(text)))
    if len(R)<7000: raise SystemExit(f'only {len(R)} stations')
    new=max(filter(None,(when(r['forecourts.price_submission_timestamp.B7S']) for r in R)))
    if now-new>D.timedelta(hours=48): raise SystemExit(f'newest price is {new}')
    med={};raw={}
    for f in F:
        v=[float(r['forecourts.fuel_price.'+f]) for r in R if r['forecourts.fuel_price.'+f]];med[f]=S.median(v)
    st=[];HS={};drop=collections.Counter()
    for r in R:
        g=lambda k:(r.get('forecourts.'+k) or '').strip()
        pc=g('location.postcode').upper()
        if g('permanent_closure')=='true' or g('temporary_closure')=='true': drop['closed']+=1;continue
        try: la,lo=float(g('location.latitude')),float(g('location.longitude'))
        except ValueError: drop['no place']+=1;continue
        # England and Wales, with a margin over the border; Northern Ireland and most of Scotland are off the map
        if pc.startswith('BT') or not(49.8<la<55.9 and -5.8<lo<1.9): drop['elsewhere']+=1;continue
        P=[]
        for f in F:
            v,t=g('fuel_price.'+f),when(g('price_submission_timestamp.'+f)) if g('fuel_price.'+f) else None
            v=float(v) if v else 0
            if v and (not t or (now-t).days>60 or not .75*med[f]<v<1.35*med[f]): drop['old or odd price']+=1;v=0
            P+=[round(v*10),int(t.timestamp()//3600)] if v else [0,0]
        if not any(P): drop['no price']+=1;continue
        h=[]
        for d in('monday','tuesday','wednesday','thursday','friday','saturday','sunday'):
            k='opening_times.usual_days.'+d;o,c=g(k+'.open_time')[:5],g(k+'.close_time')[:5]
            h.append('24' if g(k+'.is_24_hours')=='true' or (o=='00:00' and c in('23:59','23:58')) else '' if not o or o==c else o+'-'+c)
        i=HS.setdefault('|'.join(h),len(HS));b=nice(g('brand_name'));b=BR.get(b,b);n=nice(g('trading_name'));t=re.split(r',| / ',nice(g('location.city')))[0];t='' if t in CTY or t.lower() in(b+' '+n).lower() else t
        st.append([g('node_id')[:10],b if b and b.lower() not in('independent','unbranded','other','none','n/a') else n,t,round(la,5),round(lo,5),i,*P])
    if len(st)<5000: raise SystemExit(f'only {len(st)} usable stations')
    if len({s[0] for s in st})!=len(st): raise SystemExit('two stations share an id')
    return {'v':1,'at':new.strftime('%Y-%m-%dT%H:%MZ'),'H':[k.split('|') for k in HS],'S':st},drop
if __name__=='__main__':
    t=open(sys.argv[1],encoding='utf8').read() if len(sys.argv)>1 else urllib.request.urlopen(SRC,timeout=90).read().decode('utf8')
    J,drop=build(t);old=json.load(open(OUT)) if os.path.exists(OUT) else {'at':''}
    if J['at']<old['at']: raise SystemExit('older than what we have')
    json.dump(J,open(OUT,'w'),ensure_ascii=False,separators=(',',':'));print(J['at'],len(J['S']),'stations',len(J['H']),'timetables',dict(drop),os.path.getsize(OUT))
