"""Closures taken from councils' and park authorities' own lists. These beat map records. Checked 30 Dec 2026."""
import re
ALL=4095;WIN=3599  # every month; October to April
PD='Peak District National Park';YD='Yorkshire Dales National Park';NN='North Northamptonshire Council';WN='West Northamptonshire Council';OX='Oxfordshire County Council';DC='Derbyshire County Council'
RULES=[ # pattern on lane id, 4x4 months, bike months, unclear?, source
(r'^DY-Edale-HP11-16-|^DY-Chapel-en-le-Frith-HP6-144-|^DY-Outseats-WD81-48-|^SP-SHE-9$|^DY-Little-Longstone-WD65-14-|^DY-Monyash-WD73-29-|^w137280076$',ALL,ALL,0,PD),
(r'^NY-05-28-20-1$|^NY-05-71-31-1$|^NY-05-70-32-1$|^NY-20-93-1-1$',ALL,ALL,0,YD),
(r'^DY-Stoney-Middleton-WD93-15-|^DY-Hartington-Town-Quarter-WD48-34-|^DY-Bamford-HP2-17-',0,0,1,DC),
(r'^w137274538$',0,0,1,PD),(r'^w36770516$|^w252925639$',0,0,1,''),
(r'^ON-274-6-|^ON-399-10-|^ON-399-13-|^ON-275-3-|^ON-196-3-',0,0,1,OX),(r'^SD-Bishopstone-and-Hinton-Parva-BH21$',0,0,1,'')]
W='RB8 AB15 AS32 EC23 CF8 EH19 EB19 CL4 EN12 EP15 FM7 AM39 KM56 CZ6 CV3 DA14 DA11 DF12 DB16 AV23 EZ17 HW42 DT15 SC43 RA24 SD32 SD33 SD34 FM8 CK6'.split()
N='MC17 MG24 TA16 TE9 TF15 TS4 NB27 NM32 NM40 NM34 NN9 NV9 ME9 NZ19 TV16 PG14 PG15 NM23 MN8 MF15 NY13 NK2 PF12'.split()
def code(i): m=re.match(r'^N[23]-([A-Z]{2})-0*(\d+)',i);return m and m[1]+m[2]
def apply(out):
    hit={};used=set()
    for o in out:
        i,a=o['id'],o['a']
        r=next((r for r in RULES if re.search(r[0],i)),None)
        if o['A']['nm']=='Mastiles Lane': r=(0,ALL,ALL,0,YD)
        c=code(i)
        if c in W or c in N: r=(0,WIN,0,0,WN if c in W else NN);used.add(c)
        if not r: continue
        o['a']=[a[0]|r[1],a[1]|r[2],1 if r[3] and not(a[0]==ALL and a[1]==ALL) else 0];o['off']=r[4];hit[r[4]]=hit.get(r[4],0)+1
    print('official closures applied:',hit,'| Northants codes not on our map:',sorted(set(W+N)-used));return out
