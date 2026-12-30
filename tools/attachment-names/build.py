"""IronManAttachmentNames.esp: the winning record of every renamed part and loose item, with only its name changed."""
import sys,os,pickle,struct,json,csv
WORK=os.environ.get('ATTACHMENT_WORK','/root/w')
sys.path[:0]=[WORK+'/pass',WORK,WORK+'/names']
os.chdir(WORK+'/pass')
import record as B
from record import *
from collections import Counter
T,res,NM,LOOSE,why=pickle.load(open(WORK+'/names/names.pkl','rb'))
ME='IronManAttachmentNames.esp'
def cur(t,k):
    p,raw,dd,f=db[t][k][-1];return rawtext(p,first(dd).get('FULL',b'')).decode('cp1252','replace')
part={k:n for k,n in NM.items() if n!=cur('OMOD',k)}
def swaps():
    """Description swaps from the reviewed list (DESCRIPTIONS, a CSV: record ID, class, why, old text, new text). The list
    quotes other authors' texts, so it stays out of the repository. A row applies only where the winning text is still its old one."""
    path=os.environ.get('DESCRIPTIONS');out={};left=Counter()
    if not path: return out,left
    for r in csv.DictReader(open(path,encoding='utf-8-sig',newline='')):
        new=r['new text']
        if r['class']=='wrong' and 'Raytheon FN' in new: new=new.replace('Raytheon FN','FN')     # the other company goes too
        elif r['class']!='safe' and 'still shows the old brand' not in r['why']: left['left for a person']+=1;continue
        t,_,where=r['record ID'].partition(' ')
        plugin,_,fid=where.rpartition(':');k=(plugin.lower(),int(fid,16))
        if t!='OMOD' or k not in db['OMOD']: left['not a weapon mod record']+=1;continue
        p,raw,dd,f=db['OMOD'][k][-1]
        have=rawtext(p,first(dd).get('DESC',b'')).decode('cp1252','replace')
        if have.replace('\r\n','\n')!=r['old text'].replace('\r\n','\n'): left['text changed since the review']+=1;continue
        out[k]=new.encode('cp1252')+b'\0'
    return out,left
TEXT,left=swaps()
for k in TEXT:
    if k not in part: part[k]=NM.get(k) or cur('OMOD',k)
def described(k,d):
    return b''.join(sub(t,TEXT[k] if t==b'DESC' else x) for t,x in subs(d)) if k in TEXT else d
item={l:n for l,n in LOOSE.items() if n!=cur('MISC',l)}
def run():
    o={'MISC':{},'OMOD':{}}
    for l,n in item.items(): o['MISC'][l]=misc(l,n)
    for k,n in part.items():
        raw,f,d=omod(k,props(k),full=n);o['OMOD'][k]=raw,f,described(k,d)
    return o
B.REFS.clear();B.R.ix=None
o=run()
for t in o: B.REFS.update(k[0] for k in o[t])
rank={p:i for i,p in enumerate(info)}
need=sorted(B.REFS,key=lambda p:rank[p]);assert len(need)<=253,len(need)
B.R.ix={p:i for i,p in enumerate(need)}
o=run();body=b'';n=0
for t in('MISC','OMOD'):
    b=b''
    for k in sorted(o[t],key=lambda k:(B.R.ix[k[0]],k[1])):
        raw,f,d=o[t][k];b+=t.encode()+struct.pack('<III',len(d),f&~0x40000,B.R(k))+raw[16:24]+d;n+=1
    body+=b'GRUP'+struct.pack('<I4sIII',len(b)+24,t.encode(),0,0,0)+b
h=sub('HEDR',struct.pack('<fII',1.0,n+2,0x800))+sub('CNAM',b'Claude for Alex\0')+sub('SNAM',b'Names of weapon mods and their loose items: no part labels, no maker names, one naming scheme. Changes nothing but names.\0')
for p in need: h+=sub('MAST',info[p][0].encode('cp1252')+b'\0')+sub('DATA',b'\0'*8)
open(WORK+'/names/'+ME,'wb').write(b'TES4'+struct.pack('<IIIIHH',len(h),0x200,0,0,131,0)+h+body)
src=sorted({db[t][k][-1][0] for t in o for k in o[t]},key=rank.get)
pickle.dump(TEXT,open(WORK+'/names/texts.pkl','wb'))
print('words swapped in descriptions',len(TEXT),'left',dict(left))
json.dump(dict(masters=need,sources=src,parts=len(part),items=len(item)),open(WORK+'/names/build.json','w'))
print('masters',len(need),'parts',len(part),'items',len(item),'bytes',os.path.getsize(WORK+'/names/'+ME),'last source',src[-4:],'rank',[rank[x] for x in src[-4:]])
