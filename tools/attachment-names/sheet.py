"""The brand report as a workbook."""
import csv
from openpyxl import Workbook
from openpyxl.styles import PatternFill,Alignment,Font
from brands import *
wb=Workbook();a=wb.active;a.title='Brands'
org={'real':'Real company','other game':'Call of Duty or other game','Fallout':'Fallout','mod\'s own':'Made up by a mod author'}
H=['Brand','In-universe match','Origin','Parts at the bench','Guns','Makes','Names left in game (examples)','Removed parts','Notes']
def fill(ws,head,rs,widths):
    ws.append(head)
    for r in rs: ws.append(r)
    for i,w_ in enumerate(widths): ws.column_dimensions['ABCDEFGHIJ'[i]].width=w_
    for c in ws[1]: c.fill=PatternFill('solid',fgColor='F3F3F3')
    ws.freeze_panes='B2';ws.auto_filter.ref=ws.dimensions
pr=[];out=[]
note={'Magpul':'PMAG and EMAG became "Polymer Magazine".','Atlas (scopes)':'The scope maker of two energy gun mods.'}
for r in rows:
    b=r[0];ks=B[b];cr=[k for k in ks if C[k]];c=Counter(N[k] for k in (cr or ks))
    ex='; '.join(n for n,_ in c.most_common(6))
    out.append([b,None,org[r[1]],len(cr),len(gun(cr or ks)),r[2],ex,len(ks)-len(cr),note.get(b)])
    for n,_ in c.most_common():
        q=[k for k in (cr or ks) if N[k]==n];olds=Counter(norm.LABEL.sub('',O[k]['full']).strip(' "') for k in q)
        pr.append([b,n,KN.get(kd(q[0]),kd(q[0])),len(gun(q)),olds.most_common(1)[0][0]])
out.sort(key=lambda r:(-r[3],-r[7],r[0]))
fill(a,H,out,[24,26,26,12,8,30,70,12,40])
for r in a.iter_rows(min_row=2,min_col=7,max_col=7):
    r[0].alignment=Alignment(wrap_text=True,vertical='top')
p=wb.create_sheet('Products');fill(p,['Brand','Name in game now','Part type','Guns','Old name'],sorted(pr,key=lambda r:(r[0].lower(),r[2],r[1])),[24,44,20,8,52])
wb.save('/mnt/project-files/attachment-names/brand-names.xlsx')
print(len(out),len(pr),Counter(r[2] for r in out),'parts at bench with a brand',len({k for v in B.values() for k in v if C[k]}),'all craftable',sum(1 for k in T if C[k]))
for r in out[:6]+out[-12:]: print(r)
