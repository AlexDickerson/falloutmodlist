from ak2 import *
G=[next(x for x in W if x==g) for g in [('mw1akilo47.esp',1),('mw1akilo47.esp',0x234),('mw1akilo47.esp',0x235),('zenit.esp',0x16f),('zenit.esp',0x254),('zenit.esp',0x32b),('aks of the wasteland.esp',1),('combinedarmsnv.esp',0x47465),('mwpp19.esp',1)]]
if __name__=='__main__':
    for w in G:
        d=default(w); print('=====',W[w]['full'],w,[O[x]['full'] for x in d if O[x]['model']])
        by=defaultdict(dict)
        for k in sorted(FIT[w]):
            if k in C and O[k]['model']: by[O[k]['apn']].setdefault(mp(O[k]['model']),O[k]['full'])
        for a,l in sorted(by.items()): 
            if not re.search('Receiver|Material|Reticle',a): print('  ',a,len(l),'|','; '.join(sorted(re.sub(r'^\[[^\]]*\] ?','',x) for x in l.values()))[:900])
