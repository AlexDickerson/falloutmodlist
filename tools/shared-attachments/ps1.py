from ak2 import *
PG=[('45autopistol.esp',0xf99),('colt.esp',0x26),('combinedarmsnv.esp',0x477f0),('eb_1911.esp',0x808),('sidearms of the wasteland.esp',0x167),
('combinedarmsnv.esp',0xa94a),('sidearms of the wasteland.esp',0x172),('cwraffica.esp',0xf99),('glock19x.esp',0xf9b),
('sigsauerp320.esp',0xf9b),('mwm19.esp',0x800),('hkm23.esp',0x800),('cwmk23.esp',0x742),('9mmpistol.esp',0xf99),('cw9mmpistol.esp',0xfa5),('sidearms of the wasteland.esp',0x16e),('daksw59.esp',0xd),('combinedarmsnv.esp',0x6c94),('d50ae.esp',0x800),('combinedarmsnv.esp',0xf9c)]
if __name__=='__main__':
    rows=[]
    for w in PG:
        w=next(x for x in W if x==w)
        try: a=drawparts(w,[None],per=17,left=-9,mid=3)[0]
        except ValueError as e: print('NODRAW',w,[(O[x]['full'],O[x]['model']) for x in default(w)]); continue
        rows.append((a[0],W[w]['full']+' '+w[0]))
        ps=[x for x in default(w) if O[x]['model']]; b=aim.assemble.build(mo,base(w),[(x,mp(O[x]['model'])) for x in ps])
        print('==',W[w]['full'],w[0],'lost',[O[x]['full'] if x in O else x for x in b[2]+b[3]]); v=np.concatenate([s.points for s in b[0] if not s.effect])
        print('    box',np.round(v.min(0),2),np.round(v.max(0),2)); print('   ','; '.join('%s %s%s'%(pt,np.round(q[1],2).tolist(),'' if abs(q[0]-np.eye(3)).max()<.01 else 'ROT') for pt,q in b[1].items() if pt.startswith('p-')))
        for a in sorted({O[k]['apn'] for k in FIT[w] if k in C}):
            print('      ',a,' | '.join(O[k]['full']+('' if O[k]['model'] else ' (no model)') for k in sorted(FIT[w]) if k in C and O[k]['apn']==a)[:330]) if re.search('Scope|Sight|Muzzle|ail|Acc|Laser|Attach|Under',a) else 0
    sheet([rows],'/tmp/ps1.png',cols=5)
