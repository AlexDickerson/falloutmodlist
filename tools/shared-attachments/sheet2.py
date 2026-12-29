from sheet import *
def tw(g): return next(w for w in reps(g))
gs=list(THREAD)
im=Image.new('RGB',(5*400,len(gs)*150),(24,28,34)); d=ImageDraw.Draw(im)
pk=[Mz[i] for i in (0,4,6,8,13)]   # SDN-6, RED/51T, AAC, M4SD, warden
for i,g in enumerate(gs):
    w=tw(g); parts=[p for p in default(w) if cat(O[p]['apn'])!='muzzle' and 'Muzzle' not in O[p]['apn']]
    for j,(k,m,rx,sp,sup) in enumerate(pk):
        b=put_(w,parts,NEW[m,'C-IM_Thread_'+sp]); mine=[x for x in b[0] if x.part=='X']
        t=f"{W[w]['full']} {g[:10]} + {O[k]['full']}"+(' UNPLACED' if 'X' in b[3] else '')+(' (not offered)' if g in SUPONLY and not sup else '')
        if mine:
            q=np.concatenate([x.points for x in mine]); im.paste(Image.fromarray(sidepic(b[0],396,146,18,q[:,1].min()-6,(q[:,2].min()+q[:,2].max())/2)),(j*400,i*150))
        d.text((j*400+4,i*150+2),t,fill='white',font=F(11))
im.save('/tmp/muz.png')
