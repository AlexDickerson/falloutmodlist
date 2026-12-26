"""Is the plugin build still copying the records that win in the live list?

expected.json holds, for each weapon mod record IronManAttachments.esp overrides, the plugin it was
copied from and the MD5 of that record. Run on the PC: python check.py "<Stream Work>\\_live-plugins"
Reads only. IronManAttachments.esp is skipped, and so is IronManAttachmentNames.esp, rebuilt after it.
"""
import sys,os,json,struct,zlib,hashlib
from collections import defaultdict,Counter
SKIP={'ironmanattachments.esp','ironmanattachmentnames.esp'}
BASE=('fallout4.esm','dlcrobot.esm','dlcworkshop01.esm','dlccoast.esm','dlcworkshop02.esm','dlcworkshop03.esm','dlcnukaworld.esm')

def omods(path):
    b=open(path,'rb').read();size=struct.unpack_from('<I',b,4)[0];masters=[];i=24
    while i<24+size:
        t=b[i:i+4];n=struct.unpack_from('<H',b,i+4)[0]
        if t==b'MAST': masters.append(b[i+6:i+6+n].rstrip(b'\0').decode('cp1252').lower())
        i+=6+n
    i=24+size;own=os.path.basename(path).lower()
    while i<len(b):
        t=b[i:i+4];n,fl,fid=struct.unpack_from('<III',b,i+4)
        if t==b'GRUP':
            i+=24 if b[i+8:i+12]==b'OMOD' else n      # only the OMOD group is opened
            continue
        d=b[i+24:i+24+n];i+=24+n
        if t!=b'OMOD': continue
        if fl&0x40000: d=zlib.decompress(d[4:])
        m=fid>>24
        yield (masters[m] if m<len(masters) else own),fid&0xffffff,d

def main(folder):
    here=os.path.dirname(os.path.abspath(__file__))
    want=json.load(open(os.path.join(here,'expected.json')))
    files={f.lower():f for f in os.listdir(folder)}
    order=[l.strip().lstrip('*').lower() for l in open(os.path.join(folder,'loadorder.txt'),encoding='utf-8-sig') if l.strip() and l[0]!='#']
    active={l.strip()[1:].lower() for l in open(os.path.join(folder,'plugins.txt'),encoding='utf-8-sig') if l.startswith('*')}
    ours=order.index('ironmanattachments.esp') if 'ironmanattachments.esp' in order else len(order)
    win={};read=0
    for at,name in enumerate(order):
        if name in SKIP or name not in files or not (name in active or name in BASE): continue
        read+=1
        for owner,fid,d in omods(os.path.join(folder,files[name])):
            key=f'{owner}:{fid:06X}'
            if key in want: win[key]=(name,hashlib.md5(d).hexdigest(),at>ours)
    bad=defaultdict(list)
    for key,(plugin,md5) in want.items():
        got=win.get(key)
        if got is None:
            if plugin not in BASE: bad['missing: '+plugin].append(key)
        elif got[1]!=md5:
            bad[('now from %s, was %s%s'%(got[0],plugin,', loads after ours' if got[2] else ''))].append(key)
    print('plugins read',read,'records expected',len(want),'differ',sum(map(len,bad.values())))
    for why,keys in sorted(bad.items()): print(f'{len(keys):5d} {why}: {" ".join(sorted(keys)[:8])}')

main(sys.argv[1])
