"""Verdict per armor part: keep, look (kept, numbers dropped), removed, quarantine. Writes parts.tsv.
usage: PLUGINS=<folder> python3 plan.py <out folder>"""
import sys
from adata import *
from names import clean, LOOKS

PROT = ('dtPhysical', 'dtEnergy', 'dtElectrical', 'dtFire', 'dtCryo')
# Parts whose job is the weight class of the piece. Their class number stays.
CLASS = re.compile(r'_size_?[abc123]\b|_size[123]_tgc|_size_[abc]$|armordog_combath?_(light|medium|heavy)|stealthsuit_(variant|addon)|tactical_size|kevlarh?_size|'
                   r'pmc_outfit_vest|hazmat_suit_armored', re.I)
SCRIPTED = re.compile(r'^rangercoat_(Torso|Elite)', re.I)        # drawn by RangerCoatScript, not by the part itself
WEAVE = re.compile(r'Railroad_ClothingArmor\d$|Railroad_InstituteKiller|StealthSuit_Weave\d', re.I)
JUNK = re.compile(r'\bdev\b|dev_unused|TEST INDEX', re.I)

# What clearly breaks the setting. (plugin, regex on the name or editor ID, reason)
Q = [
 ('galac-tactredux.esp', r'Patches ?: ?(3%|ACE|ATF|Admit|BRCC|Blackwater|Boobaa|Bye|CBD|Creasy|Custom|Diabeetus|Dick|End Blood|Fuck|Galac|Gun.s and|KC4M|Low Life|Operator Chan|Peace through|Screamer|Sheepdog|Shit|St Mike|Swingline|Tactical Yukon|USA \(Modern|Uncomfort|Frag Out|Violence)', 'real brand, politics or internet joke'),
 ('galac-tactredux.esp', r'Patches ?: ?(Bounty Hunter|Joker|TK-421|The Child|Toss a|UC of|Would you)|Mando|The Child|Toss A Cap|Baba Yaga', 'Star Wars, Joker, Witcher and other franchises'),
 ('galac-tactredux.esp', r'T-Shirt Only (?!H&K)|Hawaiian|Punisher|MK18|John455a7', 'real brand or joke shirt'),
 ('nexus_pmc.esp', r'Patch : (Brazil|Canada|Iran|JTF2|Made|Russia|UK|US Flag|Ukraine|Vietnam|Wales)', 'flag of a present-day country'),
 ('bpdriot.esp', r"You're Fucked", 'joke lettering'),
 ('modern assassin.esp', r'Skin:(Clown|Guy Fawkes|Venom)', 'Guy Fawkes, Venom and clown masks'),
 ('cyberpunk suit by newermind43.esp', r'Kill Bill', 'film costume'),
 ('cross_2077.esp', r'Kaneda', 'Akira jacket'),
 ('cross_2077.esp', r'Arasaka|AMS|Skin:.*(V|TT)$|Hamada', 'Cyberpunk 2077 brand'),
 ('gunner_operator.esp', r'Pink', 'bright pink'),
 ('cross_2077.esp', r'Decal: *(Default|Pill)$', 'Cyberpunk and Akira logos'),
 ('more_clothes_textures.esp', r'^mod_skin_TShirtExclusive_(?!05|21)|TShirtGraphic_36$', 'real brand or joke print'),
 ('more_clothes_textures.esp', r'^mod_skin_SportsJacket_', 'Adidas logo'),
 ('more_clothes_textures.esp', r'TShirtGraphic_craftonly', 'cartoon pin-up'),
 ('nexus_pmc.esp', r'Patch : Skull', 'Punisher-style skull'),
 ('gunner_operator.esp', r'Black/White', 'real brand'),
 ('projecthelljumper.esp', r'Pink|Rainbow|Fuzzy', 'bright novelty color'),
 ('miscoutfitpackv2.esp', r'Leopard', 'leopard print'),
]
Q = [(p, re.compile(r, re.I), w) for p, r, w in Q]

FAMILY = []
def family(m):
    e = edid(m); t = ' '.join(edid(x) for x in targets(m)) + ' ' + e
    if 'ap_PowerArmor' in edid(point(m)) or re.search(r'ma_PA_|GunnerPA', t): return 'Power armor'
    if m[0] in ('fallout4.esm', 'community fixes merged.esp', 'dlccoast.esm', 'dlcnukaworld.esm', 'unofficial fallout 4 patch.esp', 'dlcrobot.esm'):
        for n in ('Railroad', 'Leather', 'Metal', 'Combat', 'Raider', 'Synth', 'DCGuard', 'VaultTec', 'VaultSuit', 'Marine', 'Trapper', 'Disciples', 'Operators', 'Pack'):
            if re.search(r'(armor|Lining|mod)_?' + n, t, re.I): return {'DCGuard': 'Diamond City guard', 'VaultTec': 'Vault-Tec security', 'VaultSuit': 'Vault suit', 'Railroad': 'Railroad weave'}.get(n, n)
        return 'Base game, other'
    return PLUG.get(m[0], ps[order[m[0]]].display.rsplit('.', 1)[0])
PLUG = {'bpdriot.esp': 'Riot armor', 'galac-tactredux.esp': 'Galac-Tac', 'cross_brotherhoodrecon.esp': 'BoS Recon', 'cross_instituteexpeditionarysuit.esp': 'Institute Expeditionary Suit',
 'cross_coa.esl': 'Chosen of Atom', 'cross_2077.esp': 'Cross 2077', 'cross_courserstrigidae.esp': 'Courser Strigidae', 'cross_mojavemanhunter.esp': 'Mojave Manhunter',
 'cross_vertibirdflightsuit.esl': 'Vertibird flight suit', 'projecthelljumper.esp': 'ODST', 'more_clothes_textures.esp': 'Base game clothes', 'rangergearnew.esp': 'NCR Ranger',
 'thekite_railroad_handmaiden.esp': 'Handmaiden', 'tumba_gunner_collection.esp': 'Gunner collection', 'stealthsuitdrk.esp': 'Stealth suit', 'chinesestealthsuit.esp': 'Chinese stealth suit',
 'military gorka suit.esp': 'Gorka suit', 'nexus_pmc.esp': 'PMC', 're_pack_bsaa.esp': 'BSAA', 're_pack_uss.esp': 'USS', 'ev_cpa10.esp': 'Gunner Militia', 'heavy bos.esp': 'Heavy BoS B-35C',
 'g_survivalist.esp': 'Survivalist', 'ar500.esp': 'AR500 vest', 'bos_overhaul.esp': 'BoS Overhaul'}

def judge(m):
    """-> (verdict, reason, drop numbers?)"""
    e = effects(m); name = full(m); ed = edid(m)
    prot = e['rating'] or e['energy'] or any(x.startswith(PROT) for x in e['other'])
    look = bool(e['look']) or bool(SCRIPTED.search(ed))
    if not name.strip(): return 'internal', 'collection, never shown', False
    if WEAVE.search(ed): return 'removed', 'ballistic weave', True
    if JUNK.search(name): return 'removed', 'developer leftover', False
    for p, r, w in Q:
        if p == m[0] and (r.search(name) or r.search(ed)): return 'quarantine', w, bool(prot)
    if not fits[m] and not default_of[m] and (m in recipe or loose(m)): return 'removed', 'fits no armor in the load order', False
    if CLASS.search(ed) and (e['rating'] or look): return 'keep', 'weight class', False
    if re.search('Legendary|Unique', ed) and not look and m not in recipe: return 'internal', 'legendary effect', False
    if not prot: return 'keep', 'effect' if e['util'] or e['rad'] or e['other'] else 'look' if look else 'empty choice', False
    if e['util']: return 'keep', 'effect, protection dropped', True
    if look: return 'keep', 'finish, protection dropped', True
    if e['rad'] and 'RiotMask' in ed: return 'keep', 'gas filter, protection dropped', True
    return 'removed', 'only adds protection', True

if __name__ == '__main__':
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); n = collections.Counter(); ex = collections.defaultdict(list)
    with open(os.path.join(out, 'parts.tsv'), 'w') as f:
        f.write('family\tverdict\treason\tname\tclean name\tplugin:form\teditor id\tattach point\tcraftable\tlooks\teffects\tprotection\tfits\n')
        for m in sorted(PARTS, key=lambda m: (family(m), edid(point(m)), full(m))):
            v, why, drop = judge(m); e = effects(m); n[v, why] += 1; ex[v, why].append(family(m) + ': ' + full(m))
            f.write('\t'.join([family(m), v, why, full(m), LOOKS.get(m) or clean(full(m)), fid(m), edid(m), edid(point(m)), 'yes' if m in recipe else '', ', '.join('%s %s' % (a, edid(b) if isinstance(b, tuple) else b) for a, b in e['look']),
                ', '.join(e['util']) + (' rad %g' % e['rad'] if e['rad'] else ''), ('+%g ' % e['rating'] if e['rating'] else '') + ('energy %g ' % e['energy'] if e['energy'] else '') + ', '.join(e['other']), str(len(fits[m]))]) + '\n')
    for k, c in sorted(n.items()): print(c, *k, '|', '; '.join(sorted(set(ex[k]))[::max(1, len(set(ex[k])) // 14)][:14]))
