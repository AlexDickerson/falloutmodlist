import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from verify import *
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
rt=pickle.load(open('final.pkl','rb'))[0]
T={'conversion':'Caliber conversions','receiver':'Upgrade receivers','paint':'Camos, paints, skins','charm':'Charms, stickers, tape','reticle':'Reticles','dial':'Settings as parts','perk':'Perks as parts','ammo':'Ammo types as parts','color':'Color duplicates'}
AM=lambda k:(lambda a: a and txt(db['AMMO'][a][-1][0],first(db['AMMO'][a][-1][2]).get('FULL')) or '')(ammo_of(k))
wb=Workbook();ws=wb.active;ws.title='Summary'
H=['Gun(s)','Part name','Description','Slot','Was craftable','In a default or spawn build','Now','Source plugin','Form ID','Editor ID','Recipe editor ID(s)']
rows=defaultdict(list)
for k,c in rt.items():
    o=O[k];g=sorted({W[w]['full'] for w in FW[k] if W[w]['full']})
    now='Still on guns that come with it, otherwise unavailable' if used[k] else 'Unavailable, record kept'
    if c in('receiver','conversion') and k in CLONE: now='Existing copies became "%s"'%live(k)[0]
    rows[c].append([', '.join(g[:6])+(' and %d more'%(len(g)-6) if len(g)>6 else ''),o['full'],o['desc'],o['apn'],'Yes' if C[k] else 'No','Yes' if used[k] else 'No',now,DISP.get(k[0],k[0]),'%06X'%k[1],o['ed'],', '.join(ed('COBJ',r) for r,_ in C[k])]+([AM(k)] if c=='conversion' else []))
def style(s,wd):
    for x in s[1]: x.font=Font(bold=True,color='FFFFFF');x.fill=PatternFill('solid',fgColor='33475B')
    s.freeze_panes='A2'
    for i,x in enumerate(wd,1): s.column_dimensions[get_column_letter(i)].width=x
ws.append(['Group','Parts','Were craftable','Tab']);tot=[0,0]
for c,t in T.items():
    n=len(rows[c]);m=sum(r[4]=='Yes' for r in rows[c]);ws.append([t,n,m,t]);tot[0]+=n;tot[1]+=m
ws.append(['Total']+tot)
style(ws,[28,10,16,28])
import csv
with open('removed-parts.csv','w',newline='',encoding='utf-8') as f:
    w=csv.writer(f);w.writerow(['Group']+H+['Ammo'])
    for c,t in T.items():
        s=wb.create_sheet(t);s.append(H+(['Round'] if c=='conversion' else []))
        for r in sorted(rows[c]): s.append(r);w.writerow([t]+r+([''] if c!='conversion' else []))
        style(s,[34,34,40,24,13,14,36,30,10,40,40,22]);s.auto_filter.ref=s.dimensions
wb.save('removed-parts.xlsx');print(tot,{T[c]:len(v) for c,v in rows.items()})
print([r[1::10] for r in rows['conversion'][:12]])
