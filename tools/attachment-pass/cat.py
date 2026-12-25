from cls import *
RS=rx(r'receiver|^ap_g3f_Selector$|^ap_Eb_1911_Trigger$|_REC$|firemode|fire_?select|firing_?mode|fireselector|FireRate|FMode')
DIAL=rx(r'damage|modificator|proficien|dmg|dammult|prestige|_speed$|reloadspeed|inertia|_zoom|zoom\d?$|headpos|reflexpower|wavelength|_glow$|animtype|animations?$|_sound$|_melee$|scopemode|InternalModA|hipfire|_ap_Glow|HuK_G36_DSM|_SoH$')
CHARM=rx(r'sticker|charm|velcro|keychain|tape$')
PAINT=rx(r'paint|camo|skin|material|texture|matswap|finish|weaponmat|blueprint|_mats?$|GunMat|MSWP|color|colour|_MS$|_wrap')
RET=rx(r'reticle|circlecolor|dotcolor|scopeoverlay|InternalMod[BC]_OBS')
AMMO=rx(r'ammo|shelltype|munition|Skb_ap_gun_Munitions')
PERK=rx(r'perk|ap_shared_kit|wildcard')
LEG=rx(r'legendary')
LAUNCH=rx(r'AGL|Mk19|_RR_|Cazador|20mm|grenade|missile|T6M_(20|25)mm|cannon')
PN=rx(r'\bcharms?\b|\bstickers?\b|velcro')
PP=rx(r'\b(paint|camo|camouflage)\b|^\[?(skin|finish|camo)')
def cat(k):
    o=O[k];a=o['apn'];f=o['full']
    if LEG.search(a) or 'Legendary_Weapon' in o['ed']: return 'legendary'
    if CHARM.search(a) or PN.search(f): return 'charm'
    if RET.search(a): return 'reticle'
    if PAINT.search(a) or PP.search(f): return 'paint'
    if RS.search(a): return 'receiver'
    if DIAL.search(a): return 'dial'
    if PERK.search(a): return 'perk'
    if AMMO.search(a) and not LAUNCH.search(a) : return 'ammo'
    return 'part'
CO=r'(?:FDE|flat dark earth|black|white|RAL ?-?\d*|foliage green|olive(?: drab)?|ODG?|coyote(?: brown| tan)?|(?:stealth |dark |wolf |tungsten |sniper )?gr[ae]y|bronze|desert tan|tan|khaki|plum|ranger green|sand|green|red|blue|brown|silver|gold|purple|pink|yellow|orange)'
CX=re.compile(r'\s*(?:[-–,]\s*|\()?\b'+CO+r'\b(?:\s*[/&]\s*'+CO+r'\b)?\)?',re.I)
def stem(f): return re.sub(r'\s+',' ',CX.sub('',f)).strip(' -').lower()
def groups():
    """same slot, same guns, name differs only by colour"""
    G=defaultdict(list)
    for k in FW:
        if cat(k)=='part' and O[k]['full'] and C[k]:
            G[O[k]['ap'],tuple(sorted(O[k]['mk'])),stem(O[k]['full'])].append(k)
    return {g:v for g,v in G.items() if len({O[k]['full'].lower() for k in v})>1 and g[2] and re.sub(r'\[.*?\]','',g[2]).strip()}
if __name__=='__main__':
    T=defaultdict(list)
    for k in FW:T[cat(k)].append(k)
    for c,ks in T.items(): print(c,len(ks),'craft',sum(bool(C[k]) for k in ks),'default',sum(k in used for k in ks),'guns',len({w for k in ks for w in FW[k]}),'lists',sum(any(t=='LVLI' for t,_ in LV[O[k]['lnam']]) for k in ks if O[k]['lnam']))
    G=groups();print('colour groups',len(G),'extra',sum(len(v)-1 for v in G.values()))
    import random;random.seed(5)
    for g in random.sample(list(G),40): print(kw(g[0]),[O[k]['full'] for k in G[g]])
    for c in ('dial','ammo','perk','charm'):
        s=Counter(O[k]['apn'] for k in T[c]);print('##',c,len(s),list(s.items()))
