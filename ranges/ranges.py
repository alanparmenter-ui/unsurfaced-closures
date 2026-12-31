"""Live-firing hours for Salisbury Plain and Lulworth from the MOD pages on GOV.UK (OGL v3)."""
import json,re,sys,os,html,urllib.request,datetime as D
HERE=os.path.dirname(os.path.abspath(__file__));OUT=HERE+'/ranges.json'
API='https://www.gov.uk/api/content';P='/government/publications/'
SP=P+'salisbury-plain-training-area-spta-firing-times';LU=P+'lulworth-firing-notice'
DAY='monday tuesday wednesday thursday friday saturday sunday'.split()
MON='jan feb mar apr may jun jul aug sep oct nov dec'.split()
OKAY=re.compile(r'^(\d{1,2}(:\d\d)?(am|pm) to \d{1,2}(:\d\d)?(am|pm)( and (?=\d))?)+$')
def get(path):
    s=os.environ.get('RANGE_SAMPLES')
    if s: return json.load(open(f"{s}/{ {SP:'spta',LU:'lul'}.get(path,path.split('/')[-1])}.json"))
    return json.load(urllib.request.urlopen(urllib.request.Request(API+path,headers={'User-Agent':'gone-laning (green lane map)'}),timeout=60))
def tables(body):
    """[(what the table is about, its dates, [7 weekday values])]. The subject can sit in a heading or in a line under one."""
    head=topic=para='';out=[]
    for m in re.finditer(r'<(h[2-5]|p|table)\b[^>]*>(.*?)</\1>',body,re.S):
        t=lambda s:re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s))).strip()
        if m[1]!='table':
            x=t(m[2])
            if m[1]!='p': head=topic=x;para=''
            elif isdates(x): para=x
            else: topic=head+' '+x
            continue
        c=[t(x) for x in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>',m[2],re.S)]
        # the pages are typed by hand: 'Saturday: N/A' sometimes ends up in one box with an empty one beside it
        c=[y for i in range(0,len(c)-1,2) for y in ((lambda d,_,v:(d,v.strip()))(*c[i].partition(':')) if not c[i+1] else (c[i],c[i+1]))]
        if [x.lower().rstrip(':') for x in c[::2]]==DAY: out.append((topic,para,c[1::2]))
    return out
def isdates(x):
    try: return bool(span(x))
    except ValueError: return False
def hours(v):
    """'' means none listed. Anything we don't recognise is an error, never a silent 'clear'."""
    v=v.replace('–','to').strip()
    if v.lower() in('n/a','none','no firing'): return ''
    if not OKAY.match(v): raise ValueError('cannot read firing time: '+v)
    return v
def span(s):
    s=s.lower().replace('dates.','').replace('–','-');q=re.split(r'\s+to\s+|\s*-\s*',s.strip())
    if len(q)!=2: raise ValueError('cannot read dates: '+s)
    def f(x,d=None):
        n=re.match(r'(\d{1,2})(?:\s+([a-z]+))?(?:\s+(\d{2,4}))?$',x.strip())
        if not n: raise ValueError('cannot read dates: '+s)
        m=MON.index(n[2][:3])+1 if n[2] else d.month;y=int(n[3]) if n[3] else d.year-(m>d.month)
        return D.date(y+2000 if y<100 else y,m,int(n[1]))
    b=f(q[1]);return f(q[0],b).isoformat(),b.isoformat()
def build():
    S={}
    for a in get(SP)['details']['attachments']:
        m=re.search(r': (\w+) (\d{4})$',a['title'])
        if not m: raise ValueError('new title: '+a['title'])
        t=tables(get(a['url'])['details']['body'])
        if len(t)!=1: raise ValueError(f"{a['title']}: {len(t)} tables")
        S[f"{m[2]}-{MON.index(m[1][:3].lower())+1:02d}"]=[hours(x) for x in t[0][2]]
    R=[]
    for a in get(LU)['details']['attachments']:
        t=tables(get(a['url'])['details']['body'])
        k=[(*span(p),[hours(x) for x in v]) for h,p,v in t if 'whiteway' in h.lower()]
        if not k: raise ValueError(a['title']+': no road table')
        w={span(p):v for h,p,v in t if 'walks' in h.lower()}
        for f,to,v in k: R.append([f,to,v,[1 if x.lower().startswith('no access') else 0 for x in w.get((f,to),['']*7)]])
    if not S or not R: raise ValueError('nothing found')
    L=json.load(open(HERE+'/lanes.json'))
    return {'v':1,'at':D.datetime.now(D.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),'spta':{'url':'https://www.gov.uk'+SP,'m':S,'lanes':L['spta']},'lul':{'url':'https://www.gov.uk'+LU,'p':sorted(R),'road':L['whiteway']}}
if __name__=='__main__':
    J=build();json.dump(J,open(OUT,'w'),ensure_ascii=False,separators=(',',':'));print({**J['spta'],'lanes':len(J['spta']['lanes'])},J['lul'])
