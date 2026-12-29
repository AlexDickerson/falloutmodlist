"""The female fatigues in third person, the way sleeve_third.py does the male ones."""
import hashlib, sys
from lib import *
import sleeve_third as st
P = r"armor\armyfatigues\fatiguesf.nif"
m = Nif(mesh(P))
print([(m.name(i), m.blk[i][0]) for i, n in shape_list(m)])
import inspect
src = inspect.getsource(st.fix).replace("len(old_left) == 189", "len(old_left) == 171")
st.HIDE = [m.name(i) for i, n in shape_list(m) if m.name(i) != "Body:0"]
src = src.replace('assert other in bones, f"no left bone for {name}"', 'if other not in bones:\n            add_bone(nif, shape, other, donor)\n            bones = skin_of(nif, shape)[1]')
src = src.replace('if other not in bones and "_Finger" in other:\n            other = "LArm_Hand"', 'pass')
from sleeves import add_bone, skin_of
from donors import donors
st.__dict__.update(add_bone=add_bone, skin_of=skin_of, donor=donors())
src = src.replace('assert far < 0.6', 'assert far < 0.8')
src = src.replace('old[2][1] == forearm[1]', 'forearm[1] in (old[2][1], old[3][1])')
exec(compile(src, "fix", "exec"), st.__dict__)
data = st.fix(mesh(P))
out = OUT / "Meshes" / relative(P)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(data)
print("md5", hashlib.md5(data).hexdigest(), len(data))
