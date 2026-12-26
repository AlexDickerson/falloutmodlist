"""Magazines of other guns on a gun's own magazine skeleton: its body is hidden, the other body takes its place under the same nodes."""
from magplan import *
from nifio import Nif
from bore import pts
import glob
RAWS='/tmp/raw/'
BODY=re.compile(r'^(Mag:0|STANAG30(_2)?:0|SP12_20_Magazine[12]:0|MagStanag\.099|MagStanagWrap|Mag_SEModel|MagWindow_|S?X?mag1?_SEModel|Mag\.275|Mag1$|MagStrap|WeaponMagazineHelper:54|att_t10_vm_p01_ar_coslo723_rec|attachment_vm_ar_t9standard_extclip_01_v19_LOD0_SEModelMesh_|attach_t9_bp_bluereaper|wpn_t9_tr_longburst_mag)')
def donor_body(m):
    """the shapes of the magazine itself, without the second one in the other hand"""
    n=Nif(open(RAWS+m,'rb').read()); par={}
    for i,b in enumerate(n.blk):
        if b[0]=='NiNode' or b[0].endswith('FadeNode'):
            for c in n.kids(i):
                if c>=0: par[c]=i
    return n,par
if __name__=='__main__':
    for k,m in GD:
        print(O[k]['full'],[ (s[0],len(s[1]),np.round([*s[1].min(0),*s[1].max(0)],1).tolist(),s[3]) for s in mo(m)[0]])
        n,par=donor_body(m); print('   ',[(n.name(i),n.name(par[i]) if i in par else None,struct.unpack_from('<Q',b[1],n.av(i)+4+52+4+16+12)[0]>>44) for i,b in enumerate(n.blk) if 'TriShape' in b[0]],Counter(b[0] for b in n.blk if 'Sha' in b[0] or 'Alpha' in b[0] or 'Skin' in b[0]))
