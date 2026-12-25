from cat import *
fl,ms,rs=rd('SelectFire.esp')
SF=set()
for t,fid,f,raw,dd in rs:
    print(t,hex(fid),first(dd).get('EDID'))
    if t=='FLST':
        for a,x in subs(dd):
            if a==b'LNAM':
                v=struct.unpack('<I',x)[0];SF.add((ms[v>>24],v&0xffffff))
MODE={}
ROUNDS={}
for l in open('gun-modes.tsv',encoding='utf-8').read().split('\n')[1:]:
    c=l.split('\t')
    if len(c)>4: MODE[c[0].lower(),int(c[1],16)&0xffffff]=(set(c[3].replace('+','/').replace(' ','').split('/')),c[4])
    if len(c)>7 and c[7].strip(): ROUNDS[c[0].lower(),int(c[1],16)&0xffffff]=int(c[7])
if __name__=='__main__':
    print(len(ms),len(SF),len(SF&set(O)),Counter(cat(k) for k in SF if k in O),Counter(O[k]['apn'] for k in SF if k in O and cat(k)!='receiver').most_common(60))
    print(len(MODE),Counter(tuple(sorted(m)) for m,_ in MODE.values()),'not in GUNS',len([w for w in MODE if w not in GUNS]),[MODE[w][1] for w in MODE if w not in GUNS][:12])
    isauto=lambda o:any(q[2]==25 and q[3]==0 and q[4]==1 or (q[2]==25 and q[4]==1) for q in o['pr'])
    A={k for k in FW if isauto(O[k])}
    print('auto parts',len(A),'in SF',len(A&SF),'SF not auto',len(SF-A),[O[k]['full'] for k in list(SF-A)[:20] if k in O])
    c=Counter()
    for k in A-SF:
        c[str({tuple(sorted(MODE[w][0])) if w in MODE else 'unlisted' for w in FW[k]})]+=1
    print(c.most_common(20))
    un=[W[w]['ed'] for w in GUNS if w not in MODE and any(k in A for k in FIT[w])];print('unlisted guns with auto parts',len(un),un[:60])
    # conflicts
    cf=Counter()
    for k in FW:
        if cat(k)=='receiver':
            s={tuple(sorted(MODE[w][0])) if w in MODE else 'none' for w in FW[k]}
            if len(s)>1: cf[str(sorted(map(str,s)))]+=1
    print('conflict',cf)
