"""Armor tier of every rated armor record: rules by slot and rating, then named exceptions."""
from data import *
NONE,LIGHT,MED,HEAVY,PA=0,10,30,50,100
HUM={('fallout4.esm',0x13746),('fallout4.esm',0x19)}
LIMB={41,42,43,44,45}
OURS={'ironmanoutfits.esp','geartestoutfits.esp'}
def kws(k): return {edid(x) for x in keys(k,'KWDA')}
def default(k):
    c=sorted(combos(k),key=lambda c:not c[0]); r=rate(k); base=r
    if c:
        pr=list(c[0][2])
        for m in c[0][1]: pr+=allprops(m)
        for p,how,a,b,_ in sorted(pr,key=lambda q:q[1]==2):
            if p==RATING: r=a if how==0 else r+(base*a if how==1 else a)
    return r
# (slot group, regex on "plugin/editor id/name", tier). First match wins.
B,C,L,H='body','chest','limb','head'
X=[
 (B,r'stealthsuitdrk\.esp/.*/stealth suit$',10),
 (B,r'stealthsuitdrk\.esp/.*/(stealth suit mk 2|assassin)',30),
 (B,r'minutemen general',30),
 (B,r'bikini|grognak|western outfit|cowhide|orange shirt|tuxedo|utility coveralls|brotherhood fatigues|esquire|diver suit|rocketsuit|spacesuit|hazmat suit|biohazard suit|radiation suit|scientist suit|ingram\'s under|damaged stealth',0),
 (B,r'(vault|covenant).*security armor|armored vault-tec|cwoutfit.*/leather armor|hunter\'s long coat|western duster|general\'s uniform$|military sweater|tenpenny|high confessor|chinese stealth suit$',10),
 (B,r'silver shroud costume$|ghillie|ghost\'s|ranger coat|riot gear|armored merchant|armored dress|armored skirt|gage\'s armor|fv20.*uniform|strigidae suit|stealth suit mk',30),
 (B,r'pmc operator|bos recon underarmor',30),
 (B,r'uss delta|exo r-?20|gunner militia outfit',50),
 (B,r'modern assassin armor|mason|furry pants|strigidae outfit|enclave operator|bsaa (advisor|infantry|operator)|gunner_operator\.esp|uc (hunk|operator)|nox|db-507 outfit|mojave manhunter outfit|handmaiden\'s outfit|2077 outfit|stalker suit|bsaa hazmat|synth uniform|military\) ',0),
 (B,r'enforcer cuirass|turncoat\'s cuirass|iex outfit',30),
 (C,r'necklace|shawl|bandolier|strigidae overcoat',0),
 (C,r'nox .pouches',0),
 (C,r'heavy trapper|disciples metal|operators heavy|pack chest armor|soft (armor )?vest',30),
 (C,r'chest rig|harness$',10),
 (C,r'leather|raidermod|raider chest|trapper chest|/dlc03_armor_trapper|dc guard|vault|covenant|stalker jacket|2077 jacket|handmaiden|(disciples|operators|pack) (strapped|belted|stuffed)?.*chest|galac.*lite|kevlar vest \((basic|recruit)\)',10),
 (C,r'marine|b-35c|ar500|heavy vest|soft armor heavy',50),
 (C,r'.',30),
 (L,r'enforcer|turncoat|ghillie|ghilie|webbing|militia shoulder',0),
 (L,r'kneepads',0),
 (L,r'heavy trapper|(disciples (metal|spiked)|operators heavy|pack (bone|left arm|right arm))',30),
 (L,r'marine|b-35c',50),
 (L,r'leather|raider (left|right)|trapper|dc guard|vault|disciples|operators|pack |military\) lite|modern assas',10),
 (L,r'.',30),
 (H,r'raider boss',30),
 (H,r'metal helmet|synth (field )?helmet|assaultron helmet|blackbeardfast|iex mask|nox \(helmet|atom.*helm|courser helmet|tactical synth',30),
 (H,r'marine armor helmet|b-35c|exo r-?20',50),
 (H,r'raider .*helmet$|hard hat|supervisor helmet|vault.*security|security helmet',10),
 (H,r'flight helmet|batting|welding|mining|motorcycle|costume|mascot|crown|tophat',0),
]
X=[(g,re.compile(p),t) for g,p,t in X]
SOFT=re.compile(r"\b(hood|cap|hat|beret|balaclava|beanie|cowl|bandana|bonnet|wrap|headgear|kufia|headset|fedora|glasses|goggles|gas ?mask|gasmask|shemagh|mask|eyepatch|turban)\b")
def group(s):
    if 33 in s: return B
    if 41 in s or 56 in s and s<={41,56}: return C
    if s&{42,43,44,45}: return L
    if 30 in s or 46 in s: return H
    return None
chest_in=set()
for k in by['ARMO']:
    s=slots(k)
    if 41 in s and 33 not in s and rate(k)>5 and 'ArmorTypePower' not in kws(k): chest_in.add(pl(k).name)
def label(k): return (k[0]+'/'+edid(k)+'/'+full(k)).lower()
def classify(k):
    """-> (tier, slots, why) for human wear."""
    s=slots(k); r=rate(k); d=default(k); lab=label(k); own=k[0]
    if 'ArmorTypePower' in kws(k) and s&(LIMB|{30}) and 33 not in s: return PA,s,'power armor'
    if 60 in s and 33 in s: return 0,s,'power armor frame'
    g=group(s)
    if g is None: return 0,s,'accessory'
    if max(r,d)<=0 and not ZERO_FIX.search(lab): return 0,s,'no rating'
    if 'silver shroud' in lab and d<5: return 0,s,'costume'
    for gg,p,t in X:
        if gg==g and p.search(lab): why='named';break
    else:
        v=max(d,r) if g==B and d<0 else d
        if g==B: t=0 if v<8 else 10 if v<20 else 30 if v<55 else 50; why='rating'
        elif g==H:
            t=0 if v<4 else 10 if v<10 else 30 if v<40 else 50; why='rating'
            if SOFT.search(full(k).lower()) and not re.search('helm',full(k).lower()): t=10 if v>=20 else 0;why='soft headgear'
            if 30 not in s and 46 in s and not re.search('helm',full(k).lower()): t=0;why='mask'
    if g==B and 41 not in s and why=='rating' and own in chest_in and own not in('fallout4.esm',): t=0;why='worn under a vest or plates'
    ns=set(s)
    if g==B and t and not re.search('operators armored|disciples armored|modern assassin|cuirass',lab): ns|=LIMB
    if g==C and t and 56 in s: ns|={41}
    return t,ns,why
ZERO_FIX=re.compile(r"atom's bulwark")
