"""Models of the AK pattern guns and the pistols, for collect_raw.py"""
from pk import *
AKS={'mw1akilo47.esp','zenit.esp','aks of the wasteland.esp','mwpp19.esp'}; PIS=set(PI)-{'combinedarmsnv.esp'}
def guns():
    for w in sorted(W):
        t=W[w]['full']+W[w]['ed']
        if w[0]=='combinedarmsnv.esp' and re.search('AKM|M9A1|1911|Tokarev|Deagle',t) or w[0]=='combinedarmsexpack.esp' and 'Makarov' in t or w[0] in AKS|PIS and 'DEBUG' not in t: yield w
if __name__=='__main__':
    need=Counter(); 
    for w in guns():
        need[base(w)]+=1
        for k in FIT.get(w,[]):
            if O[k]['model'] and (k in C or k in set(default(w)) or any(k in b['inc'] for b in W[w]['ob'])): need[mp(O[k]['model'])]+=1
    have={l.strip() for l in open('/tmp/have.txt')} if os.path.exists('/tmp/have.txt') else set()
    L=sorted(m for m in need if m.endswith('.nif') and not os.path.exists('/tmp/raw/'+m)); print(len(L),Counter(m.split('/')[2] if len(m.split('/'))>2 else m for m in L).most_common(40)); print([w[0]+' '+W[w]['full'] for w in guns()])
    open('/mnt/project-files/shared-attachments/raw5.txt','w',newline='\n').write('\n'.join(L))
