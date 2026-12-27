"""Turns a weapon mod's name into the common scheme: [size or material] [model] noun (variant)."""
import os,re
HERE=os.path.dirname(os.path.abspath(__file__))
def load_brands(path=HERE+'/brands.tsv'):
    out=[]
    for l in open(path,encoding='utf-8'):
        if l[0]=='#' or not l.strip(): continue
        a=(l.rstrip('\n').split('\t')+['','',''])[:4]
        if a[1]=='skip': continue
        out.append((a[0],a[1],re.compile(r'(?<![\w&-])(?:'+(a[2].strip() or re.escape(a[0]))+r')(?![\w-])',re.I),a[3].strip()))
    return out
BRANDS=load_brands()
SHOW={n:rep for n,_,_,rep in BRANDS if rep}   # makers whose name is shown, and how
MOUNTS={'Unity Tactical','Armacon','UltiMAK','GBRS'}   # they made the mount, so the sight's maker comes first
FRONT=re.compile(r'^(?:\d+-Round |\d+(?:\.\d+)?(?:"|mm) )')
def branded(name,brands):
    """Puts the shown maker before the model, after a length or round count: 30-Round Colt STANAG Magazine."""
    b=next((SHOW[n] for n in sorted(brands,key=lambda n:n in MOUNTS) if n in SHOW),None)
    if not b or name=='None' or re.search(r'(?<!\w)'+re.escape(b)+r'(?!\w)',name,re.I): return name
    m=FRONT.match(name);i=m.end() if m else 0
    return name[:i]+b+' '+name[i:]
I=re.I
# --- what kind of part it is ------------------------------------------------------------------------------------------
KINDS=[ # kind, words in the label or in the attachment point's editor ID
('receiver',r'receiver|firemode|selector'),
('mount',r'mount(?!ed ?sight)|riser|dovetail'),
('magnification',r'magnification|zoom|scope ?mode|scopepower'),
('ironsight',r'iron ?sight|rear ?sight|front ?sight|sight ?(?:rear|front)|backup'),
('sight',r'scope|sight|optic|reflex|magnifier|atlasopt|rmr|deltapoint'),
('suppressor',r'suppressor|silencer|_supp$'),
('muzzle',r'muzzle|brake|_null-|threaded|_device$'),
('magazine',r'(?<![a-z])mag(?:azine)?s?(?![a-z])|_mag_|magazine|magtube|drum'),
('handguard',r'hand ?guard|forearm|_guard$'),
('cover',r'rail ?cover|side ?rails'),
('pistolgrip',r'pistol ?grip|rear ?grip|pgrip|^grips?$|^handle$'),
('foregrip',r'fore ?grip'),
('stock',r'stock|buffer|cheek'),
('laser',r'laser|flashlight|(?<![a-z])lam(?![a-z])|dakaccessory|accessory'),
('bipod',r'bipod'),
('rail',r'rail|under ?barrel|tactical|attachment'),
('barrel',r'barrel|(?:^|_)(?:long|short|stub|std)$'),
('grip',r'grip'),
('trigger',r'trigger|hammer'),
('ammo',r'ammo|bullets|round|grenade|missile'),
]
KINDS=[(k,re.compile(p,I)) for k,p in KINDS]
def kind(label,point):
    for text in(label or '',re.sub(r'^\w*?ap_(?:gun_|mod_)?|Mod(?=Rail|Pistol)','',point)):
        for k,p in KINDS:
            if text and p.search(text): return k
    return 'other'
# --- spelling ---------------------------------------------------------------------------------------------------------
FIX=[(re.compile(p,I),r) for p,r in [
(r'\bcomp-?m(\d)(s?)\b','CompM\\1\\2'),(r'\bpurebore\b','Purebore'),(r'\bglowsights\b','Glow Sights'),(r'\(V\)1?',''),(r', (?=\w+ Cover$)',' with '),
(r"''",'"'),(r"(?<=[\d])\s?(?:inch(?:es)?|'')(?![a-z])",'"'),
(r'\bw/ ?o\b','without '),(r'(?<!\w)/w\b|\bw/(?=\s|[A-Za-z])|\bw\b(?= )','with '),(r'\s&\s(?=\w+ Combo)',' and '),
(r'\bsitght\b','Sight'),(r"\bsight's\b",'Sights'),(r'\brelfex\b','Reflex'),(r'\bmakshift\b','Makeshift'),(r'\bbalistic\b','Ballistic'),(r'\bsheilded\b','Shielded'),
(r'\bbaynoet\b','Bayonet'),(r'\bback?elite\b|\bbakalite\b','Bakelite'),(r'\bwoodden\b','Wooden'),(r'\bdeisgnator\b','Designator'),(r'\bocc?ilator\b','Oscillator'),(r'\bAnylyzer\b','Analyzer'),
(r'\breclycler\b','Recycler'),(r'\bconcealmeant\b','Concealment'),(r'\bsuppress?ing\b|\bsupressing\b','Suppressing'),(r'\bsupress(?:ed)?\b|\bsupressor\b','Suppressor'),(r'\bventalated\b','Ventilated'),
(r'\bquaters\b','Quarters'),(r'\bspetznaz\b','Spetsnaz'),(r'\breinforce\b','Reinforced'),(r'\bspcter\b|\bspectre ?dr\b|\bspecterdr\b','Specter DR'),(r'\bspectre\b','Specter'),(r'\bACOQ\b','ACOG'),
(r'\bospray\b','Osprey'),(r'\bcompensater?or\b','Compensator'),(r'\bstabiliser\b','Stabilizer'),(r'\baluminium\b','Aluminum'),(r'\bopen\b','Open'),(r'\breciever\b','Receiver'),(r'\btoo?dual\b','Dual'),
(r'\bmuzzle[- ]?(?:break|brake)\b','Muzzle Brake'),(r'(?<!Muzzle )\bbrake\b','Muzzle Brake'),(r'\bflash[- ]?(?:hider|guard)\b','Flash Hider'),(r'\bsilencers?\b','Suppressor'),(r'\bcomp\b','Compensator'),
(r'\biron ?-?sights?\b','Iron Sights'),(r'\bhp heavy\b','HP Heavy'),(r'\b(?:red|reddot|red-dot|red dot)\b(?= ?dot| sight|$| \()?','\\g<0>'),(r'\bred-?dot\b','Red Dot'),(r'\bmini ?dot\b','MiniDot'),
(r'\bflash ?light\b','Flashlight'),(r'\blaser ?sight\b','Laser Sight'),(r'\bLaser (?:Sight ?)?pointer\b','Laser Pointer'),(r'\bholo ?sight\b|\bholo(?:graphic)?(?: combat)?(?: sight)\b|\bholo\b(?!-)','Holographic Sight'),
(r'\bthermo-optic\b','Thermo-optic'),(r'\bPMII\b','PM II'),(r'\boptical (?:scope|sight)\b|\boptical\b','Scope'),(r'(?<!-)\boptics?\b(?! sight)','Sight'),(r'\bmonocle\b','Monocle'),(r'\bgunsight\b','Sight'),(r'\briflescope\b','Scope'),(r'\blongscope\b','Long Scope'),
(r'\bday/night\b','Day and Night'),(r'(?<=\d),(?=5\b)','.'),(r'\bnight-vision\b|\bnightvision\b|\bNVGE?\b(?!-)|\bNV\b(?!4)','Night Vision'),(r'\bsee[- ]?through\b','See-Through'),
(r'\bp-?mag\b|\be-?mag\b|\bpmagw\b','Polymer Magazine'),(r'\bmags?\b\.?|\bmagazines\b','Magazine'),(r'\bcyl\b','Cylinder'),(r'\bcal\b\.?(?! \d)','Caliber'),
(r'(\d+)[- ]?(?:rounds?|rnds?\.*|rds?|-r)\b(?! of)','\\1-Round'),(r'\bquick[- ]?eject\b','Quick Eject'),(r'\bext\b\.?','Extended'),(r'\bmed\b','Medium'),
(r'\bvert\b','Vertical'),(r'\bfore ?-?grip\b','Foregrip'),(r'\bfront grip\b','Foregrip'),(r'\brubberized\b','Rubberized'),(r'\bsnub ?-?nosed?\b','Snubnose'),(r'\bsawn-?off\b','Sawed-Off'),(r'\blowprofile\b','Low Profile'),
(r'\b(?:mk|mark)\.? ?(\d)(?![\d-])\b','Mark \\1'),(r'\bmk\.? ?(\d\d)\b','MK\\1'),(r'\b7mm(?=$)','7mW'),(r'\bmod\.? ?-?(\d)\b','Mod \\1'),(r'\bgen\.? ?(\d|I+)\b(?!-)','Gen \\1'),(r'\btype\b(?= ?\d)','Type'),(r'\bG\.I\.','GI'),(r'\bm-?lok\b','M-LOK'),(r'\bstanag\b','STANAG'),
(r'\bdeltapoint\b|\bdelta point\b','DeltaPoint'),(r'\bfast ?fire ?3\b','FastFire 3'),(r'\bfastfire\b','FastFire'),(r'\bcomp-?m(\d)(s?)\b','CompM\\1\\2'),(r'\bmicro[- ]?t-?(\d)\b','Micro T-\\1'),(r'(?<![\w-])(?<!Turbo )t-?(\d)\b(?!\w|-)','T-\\1'),(r'\baimpointpro\b','Aimpoint PRO'),
(r'\bpro\b(?= reddot)','PRO'),(r'\bsigromeo\b','SIG Romeo'),(r'\bsigsauer\b','SIG Sauer'),(r'\bromeo ?-?(\d|xl)','Romeo \\1'),(r'\bbravo ?(\d)\b','Bravo \\1'),(r'\btango6t\b','Tango 6T'),
(r'\ban[\\/]?-?peq[ -]?(\d+)(a?)\b|\bpeq-?(\d+)\b',lambda m:'AN/PEQ-'+(m[1] or m[3])+(m[2] or '').upper()),(r'\bdbal[- ]?(i2|pl|2)\b',lambda m:'DBAL-'+m[1].upper()),(r'\bmawl-?1?-?c1?(\+)?(?!\w)|\bmawlc1\b|\bmawl\b',lambda m:'MAWL-C1'+(m[1] or '')),
(r'\bexps-?(\d)\b','EXPS\\1'),(r'\bxps-?(\d)\b','XPS\\1'),(r'\bsrs-?02\b','SRS02'),(r'\brx-?01\b','RX01'),(r'\buh-?1\b','UH-1'),(r'\btlr-?(\d)\b','TLR-\\1'),(r'\bx-?(300|400)\b','X\\1'),(r'\bpk-?(as|06|122)\b',lambda m:'PK-'+m[1].upper()),
(r'\bekp-?8(?:-18)?(?: ?\'?kobra\'?)?|\bkobra ekp-8-18\b',"Kobra EKP-8-18"),(r"\b(cobra|kobra) Kobra EKP","Kobra EKP"),(r"'",'’'),(r'\bkles[c]?h(-2P)?\b','Klesch'),(r'\bminature\b','Miniature'),(r'\bmegapixel\b',''),
(r'\bphase (\d) lam\b','Phase \\1 LAM'),(r'\bmicro?t(\d)\b','Micro T-\\1'),(r'\bopen compensator\b','Open Compensator'),(r'\blaser/light\b|\blaser/flashlight\b|\blaser & flashlight\b|\bflashlight/laser\b','Laser and Flashlight'),
(r'\bshotguns?\b(?= grip)','Shotgun'),(r'\bmarksmans\b','Marksman’s'),(r'\bsharpshooters\b','Sharpshooter’s'),(r'\bsnipers\b(?= stock)','Sniper’s'),(r'\bpads\b','Pads'),
]]
SMALL=set('with without and of the for to on in or a an at by'.split())
KEEPCAP=set('''ACOG HAMR RMR MRO SRO SRS PRO ACRO VAL VIP LMG AR AK AKM HK MP5 PSO PSL RPK DTK LAM NGAL LED OGL IR EM EMP MIRV VATS RIS RAS UBR CTR MOE PRS MIAD RVG AFG STR MBUS ACP BMG FMJ AP HE JHP JSP NATO USSR US GI SOCOM CQB CQC SAW DMR SMG STANAG KGB NKVD GRU VDV SWAT ACR CAR SCAR MSBS USGI SAS CQBSS ATACR NXS WML APL QDC QDSS QD FDE TAC II III IV VI XII IX XL PM LP DP LDAG FUG LAPD PU PE FAMAS AUG AK-12 RSASS RSH LM WIN SPP DMR TLE HBAR MG AA MRS CSR DTSS BRN KVP LR MF HD SE TX ELO CN30 OSS ALR HMRES URX AMB PMAG M-LOK MLOK HX PB SR SD PRS2 MRVG UVG USSOCOM CHF OTAL OTAL-C DBAL AEMS EFLX VX LRTS UAS SL BCG RDS RM33 LT660 LT661 LT751 CQR LC RR XDM API-T LRS IMOD EMOD STR SRS02 GLOCK EBR SOPMOD AKMS AKML PSG SHHH EXF ZN ONE BGV STORM ASR TTI'''.split())
TITLE=set()  # words seen in ordinary case somewhere in the list; filled by the caller
def titled(w,first):
    core=w.strip('(),.')
    if core.lower() in('on','off') and first is None: return w
    if not core or re.search(r'\d',core): 
        return w.replace(core,re.sub(r'^\.?(\d+)(MM|MW|mW|mw)$',lambda m:w[:0]+m[0][:-2]+m[2].lower().replace('mw','mW'),core)) if core else w
    if core.lower() in SMALL and not first: return w.replace(core,core.lower())
    if core.upper() in KEEPCAP and core.isupper(): return w
    if core.islower() or (core.isupper() and core.lower() in TITLE and core not in KEEPCAP): return w.replace(core,core[0].upper()+core[1:].lower())
    return w
# --- models whose name doesn't say what they are ----------------------------------------------------------------------
M=lambda s:re.compile(r'(?<![\w-])(?:'+s+r')(?![\w])',I)
MODEL=[
('Magnifier',M(r'G33|G45|G43|3xmag\S*|FTS|FTC')),
('Night Vision Scope',M(r'AN/PVS-\S+|1?PN-?(?:93|23)\S*|NSG-\S+|SU-233\S*|CNVDT|D6-NK|Night Vision Scope')),
('Thermal Scope',M(r'REAP-IR\S*|STORM-SLX|AN/PAS-\S+(?: LWTS)?|IR-Hunter\S*|Raptar-S|Thermo-Optic|HoloTherm|Nemesis|Thermal')),
('Flip-Up Sights',M(r'MBUS|MBIS')),
('Holographic Sight',M(r'E?XPS\d?(?:-\d)?|EXPS|XPS|55[123]|512|518|UH-1|1P87|OM3|Holo-Tech|PBX|OKP-3|Holoscout')),
('Scope',M(r'ACOG|TA\d+\S*|HAMR|Specter(?: DR)?|Bravo \d|PSO(?:-1)?|1P\d\d|PU|PE|ATACR|Vudu\S*|PM ?II|Mark [4568]\S*|CQBSS|Razor HD|Razor Gen|Strike Eagle|Accu(?:Power|Point)|Tango 6T|K624i|LR/T|NXS|Viper|Compact Prism|Prism|Spitfire|Trihawk|ELR|SU-230\S*|VX\S*|M145|FF|CMR\S*|WAVE|SP-X|AccuPower|Pilad|P1x42\S*|PO156|MTAC|M-TAC|SHORTDOT|ShortDot|C480|Zielfernrohr|(?:\d+(?:\.\d+)?-)?\d+(?:\.\d+)?x\d\d(?:mm)?|\d+(?:\.\d+)?x|\d+(?:\.\d+)?-\d+(?:\.\d+)?x?')),
('Reflex Sight',M(r'Micro T-\d|T-\d|CompM\d\S*|ACRO|PRO|RMR|SRO|MRO|SRS(?:02)?|Romeo\S*|DeltaPoint|FastFire\S*|OKP-7|PK-\S+|EKP\S*|Kobra|PS-320|H[SE]\d+C|AEMS|RX01|RM33|EFLX|Rakurs-PM|LT\d+|MRS|Venom|DF105|SE-5|CT90|Mini|Micro|Shield|RTS|STS|H-2|H2|MiniDot|Quickdot|Kazan\S*|RDS|DRS-TH|UltraShot|Recharge-DX|Minitac-40|SRO-7|Lonewolf|Sigma-IV')),
('Suppressor',M(r'SDN-6|M4-2000|Ti-?Rant\S*|Titan-QD|Osprey\S*|Obsidian|Saker|Lunar|Aurora|Tundra|GM-9|SRD\S+|NT-?4|PBS-\d|TGP-\S+|MK23 SOCOM|RC2|SOCOM\d*-\S+|QDSS|Rotex\S*|M4SD-K|Illusion\S*|Ryder\S*|Sil\d|Rotor43|Husher-\S+|BSS45|ATS4|SR8|MD3|AMTAC|Echoless-80|SilentFire|Bowers|Salvo 12|Hybrid 46|GATE-LOK|Banish\S*|Omega\S*')),
('Flash Hider',M(r'51T|3-Prong|SF3P|SF4P|Triple Tap|Claymore|KX\d*|Pyro|TY-\S+')),
('Compensator',M(r'WarComp|ProComp|LonComp|GRAU\S*')),
('Muzzle Brake',M(r'DTK\d?\S*|DTK-\S+|Dragon|FSC\S*|SFMB\S*')),
('Flashlight',M(r'X[34]00\S*|M[36]\d\dC?\S*|TLR-\d+|APLc?|WML\S*|WMX\S*|XC1|WF-501B|2D?S|2DS|Klesch|310R|MAG5\S*|PL-?\d\S*|OKW\S*|BaldrPRO|Predator Pro\S*|C5L|DF-?\d\S*')),
('Laser',M(r'(?:AN/)?PEQ\S*|Beam-\d|TAC|NGAL|OGL|DBAL\S*|MAWL\S*|Perst-\d\S*|CQBL-?1?|LS\d+G?|LLM\S*|OTAL\S*|LA-5\S*|LDAG|LAM|B\.?E\.?')),
('Foregrip',M(r'RVG|AFG(?:-\d)?|MRVG|UVG|RK-\d|BGV\S*|B-25U')),
]
NOUN={ # words that already name the part, per kind
'sight':r'Sights?|Scopes?|Magnifier|Reflector|Monocle|Night Vision|Computer|Iron Sights',
'ironsight':r'Sights?|Post|Ring|Handle',
'mount':r'Mount|Riser|Rail|Plate|Mover|Handle|Spacer',
'magnification':r'.*',
'suppressor':r'Suppressor|Shroud|Cover',
'muzzle':r'Suppressor|Muzzle Brake|Flash Hider|Compensator|Bayonets?|Choke|Muzzle|Protector|Booster|Splitter|Focuser|Lens|Nozzle|Stabilizer|Extension|Extender|Adapter|Shroud|Module|Cap|Regulator|Barrel|Shield|Magnetron|Coil|Condenser|Unit|Diverter|Guard|Tip|Mount|Converter|Tuner|Spitter|Prong|Emitter|Funnel|Puppy|Threads?|Antennae|Repeater|Device|Designator|Bore|Kit',
'magazine':r'Magazine|Drum|Cylinder|Belt|Box|Clip|Tank|Shells|Capacitor|Capacitors|Cell|Cells|Battery|Canister|Tube|Loader|Speedloader|Strip|Pack|Speed ?loader|Rounds|Cartridges?|Core|Reload|Coil|Coffin|Ammo|Converter|Generator|Recycler|Module|Array|Receiver|Launcher|Chamber|Bolt|Harpoons?|Flechettes|Ball|Reflector|Shot|Buckshot|Slugs?|Grenades?|Autoloader|Load|Hopper|Bag|Rack',
'barrel':r'Barrels?|Handguard|Shroud|Unit|Magnetron|Antennae|Launcher|Coils?|Rod|Tubes?|Dish|Conversion|Cannon|Upper|Emitter|Chamber|Bore|RIS|RAS|Foregrip|Suppressor|Rounds|Stock',
'handguard':r'Hand ?guard|Rail|RIS|RAS|Quadrail|Forearm|Foregrip|Wrap|Cover|Pump|Shroud|Guard|Grip',
'cover':r'Covers?|Panels?|Rail|Rails|Stop|Handstop|Ladder|Extension',
'stock':r'Stocks?|Tube|Pad|Brace|Grip|Pouch|Holder|Saddle|Wrap|Band|Strap|Pack|Rest|Butt|Adapter|Holster',
'pistolgrip':r'Grips?|Foregrip|Speedgrip|Suregrip|Barrel|Frame|Slide|Handle|Stock|Panels?|Plug|Beavertail|Backstrap',
'grip':r'Grips?|Stocks?|Handle|Brace|Stockless|Pad|Strap|Butt|Tube|Shoulder|Rest|Wrap|Pistol|Holder|Unit',
'foregrip':r'Foregrip|Grip|Bipod|Stop|Handstop|Wrap|Flashlight|Laser|Light|Panels?|Launcher|Shield|Pump|Handguard',
'laser':r'Lasers?|Laser Sight|Flashlight|Light|Laser Pointer|Designator|Module|Tracker|Box|Bayonet|Combo|Spotlight|Bipod|Foregrip|Holder|Saddle|Wrap|Rail|Shells|Attachment|Grip|LAM|Computer|Recycler|Optimizer|System|Interface|Chip|Loader|Suppressor|Stock|Barrel|Strap|Charm|Scanner|Pouch|Addon|Accessory|Tank|Sight|Mount|Bracket|Cover|Shield|Holster|Magazine|Kit|Carrier',
'bipod':r'Bipod|Tripod|Foregrip|Grip',
'rail':r'Grip|Foregrip|Bipod|Lasers?|Laser Sight|Flashlight|Light|Laser Pointer|Rail|Rails|Panels?|Covers?|Stop|Handstop|Mount|Shotgun|Launcher|Sights?|Extension|Bayonet|Stock|Barrel|Guard|Holder|Attachment|Quadrail|Scope|Magazine|LAM|Shield|Pad|Kit|Tripod|Suppressor',
}
ANYNOUN=re.compile(r'(?<![\w-])(?:Magazine|Barrels?|Stock|Grip|Suppressor|Scope|Sights?|Magnifier|Flashlight|Light|Lasers?|Foregrip|Bipod|Rounds|Shells|Module|Kit|Capacitors?|Lever|Bolt|Trigger|Receiver|Overcharger|Compensator|Muzzle Brake|Flash Hider|Bayonet|Handguard|Computer|Pump|Hammer|Mount|Rail|Cap|Handle|Chip|Tank|Cylinder|Launcher|Battery|Coils?|Cells?|Optimizer|Recycler|Loader|Shield|Sling|Strap|Pouch)$')
DEFAULT=dict(sight='Sight',ironsight='Iron Sights',mount='Mount',suppressor='Suppressor',muzzle='Muzzle Device',magazine='Magazine',barrel='Barrel',handguard='Handguard',cover='Rail Cover',stock='Stock',pistolgrip='Grip',grip='Grip',foregrip='Foregrip',laser='Laser',bipod='Bipod',trigger='Trigger')
NOUNRX={k:re.compile(r'(?<![\w-])(?:'+v+r')(?![\w])') for k,v in NOUN.items()}
HEADS=r'Suppressor|Muzzle Brake|Flash Hider|Compensator|Barrel|Stock|Pistol Grip|Vertical Grip|Angled Grip|Grip|Foregrip|Handguard|Flashlight|Laser Sight|Laser|Magazine|Iron Sights|Sight|Scope|Mount|Bipod|Collimator|Reflector|Underbarrel'
LEAD=re.compile(r'^(?:'+HEADS+r')\b(?:\s*[-:]\s*|\s+(?!(?:Extension|Extender|Cover|Cap|Adapter|Tube|Pad|Brake|Wrap|Holster|Attachment|Tracker|Pointer|Box|Clamp|with|and|for|\(|Folded|Unfolded|Up|Down|Mount|Riser|Rail|Sight|Protector|Shroud|Module|Loader|Beam|Aiming|Guard|Panels?|Saddle|Stop|Medium|Strap|Handstop|Holder|Sights|Off|On|OFF|ON|and)\b))')
LABEL=re.compile(r'^\s*\[([^\]]*)\]\s*[-:]?\s*')
PRE=re.compile(r'^\s*(Muzzles?|Sights?|Scopes?|Barrels?|Stocks?|Magazines?|Mags?|Grips?|Pistol Grip|Hand ?guard|Fore ?grips?|Rail(?: (?:Left|Right|Top|Bottom|Upper|Lower))?|(?:Left|Right|Top|Bottom|Upper|Lower|Side) Rails?|Lasers?|Laser Sights?|Flash ?Light|Collimator|Bipod|Bayonet|Frame|Cheek Pad|Zoom|Accessory|Ammo(?: Type)?|Load|Receiver|Suppressor|Loader|Underbarrel|Attachment|Combo|Holographic|Laser|Reflex|Magnifier)(?:\s*\[[^\]]*\])*\s*(?::|\s[-–]|-(?=\s))\s*',I)
NONE=re.compile(r'^(?:none|no(?:ne)?[- ](?!scope)[\w /-]*|empty|nothing|- ?none|default none|removed|sights? removed|stockless|without .*|no|n/a)$',I)
ZOOM=re.compile(r'[\[(]\s*(?:zoom ?- ?)?(\d+(?:\.\d+)?(?:-\d+)?) ?x\s*[\])]|[\[(]x(\d+(?:\.\d+)?)[\])]|(?<![\w.])(?-i:x)(\d{1,2}(?:\.\d+)?)(?![\w.])',I)
RNDS=re.compile(r'[\[(]\s*(\d+) ?-?(?:rnds?|rounds?|rds?)?\.*\s*[\])]',I)
DROP=re.compile(r'\((?:CC|MWII|MW2|BO6|New|Non-STS|No STS|Classic)\)|(?<=\s)Non-STS\b|\s*,\s*Side Rail$',I)
COLOR=r'(?:FDE|Flat Dark Earth|Black|White|RAL ?-?\d*|Foliage Green|Olive(?: Drab)?|ODG?|Coyote(?: Brown| Tan)?|(?:Stealth |Dark |Wolf |Tungsten |Sniper )?Gr[ae]y|Bronze|Desert Tan|Tan|Khaki|Ranger Green|Sand|Green|Red|Blue|Brown|Silver|Gold|Purple|Pink|Yellow|Orange|Anodized)'
COL=re.compile(r'\s*(?:[-–,]\s*'+COLOR+r'\s*(?=$|\()|\(\s*'+COLOR+r'\s*\))',I)
def squeeze(s): return re.sub(r'\s+',' ',s).strip(' -–:,&/')
def clean(full,point='',hints=(),keep=(),vanilla=False,desc='',over={}):
    """-> dict(new, brands, kind, label, model, dropped). hints: naming keywords the part gives its gun."""
    raw=full.strip();lab=None;s=raw
    if vanilla:   # the base game's own names are the model for the scheme, so only the abbreviations go
        s=re.sub(r'\b(\d+) Rd\b',r'\1-Round',re.sub(r'\bMag\b','Magazine',raw))
        if NONE.match(s) : s='None'
        return dict(new=s,kind=kind('',point),label=None,brands=[],dropped=[],zoom=None)
    m=LABEL.match(s)
    if m and s[m.end():].strip(): lab=m[1].strip();s=s[m.end():]
    elif m: s=m[1]
    s=re.sub(r'^[“"\'](.*)[”"\']$',r'\1',s.strip())
    m=re.match(r'^(?:Laser(?: ?Sight)?s?) ?:? ?\b(ON|OFF)\b(?:/(\w+))?(?: ?- ?(.*))?((?: ?\(.*\))?)$',s,I)
    if m: return dict(kind='laser',label=lab,brands=[],dropped=[],zoom=None,new='Laser '+m[1].capitalize()+''.join(' ('+x.title()+')' for x in(m[2],m[3]) if x and x.lower()!='laser')+m[4])
    if re.search(r' - None$',s,I): return dict(kind=kind(lab,point),label=lab,brands=[],dropped=[],zoom=None,new='None')
    q=over.get((kind(lab,point),raw)) or over.get(('*',raw))
    m=re.match(r'^(.*?)(?:,? (Armacon Rail|Armacon|Ultimak)|,? ?\(?(B-13)\)?|, (Side Rail)|[ -]*\(?(Unity)\)?)$',s) if kind(lab or 'Sight','')=='sight' and kind(lab,point)=='sight' else None
    mount=None
    if m and m[1].strip():
        x=next(g for g in m.groups()[1:] if g);mount={'Ar':'Rail Mount','Ul':'Gas Tube Mount','B-':'Side Mount','Si':'Side Mount','Un':'Riser'}[x[:2]];s=m[1]
    pre=None;tags=[]
    while (p:=PRE.match(s)) and s[p.end():].strip():
        pre=p[1] if not pre or pre.lower().startswith(('rail','attach')) else pre
        tags+=[t for t in re.findall(r'\[([^\]]*)\]',p[0]) if t!='No Offset'];s=s[p.end():]
        while (p:=re.match(r'\s*\[(Top|Bottom|Left|Right|No Offset|Scope - Left)\]\s*-\s*',s)): tags+=[p[1]] if p[1]!='No Offset' else [];s=s[p.end():]
    s=re.sub(r'/w KAC\b','with Rail',s)
    s=s if s.count('"')%2==0 and not re.search(r'\d"(?=\s*\w)',s) else re.sub(r'(?<=\d)"',"''",s)
    s=re.sub(r'[“”"]',' ',s)
    kd=kind(' '.join(x for x in(lab,) if x) or pre,point)
    if kd=='other' and pre: kd=kind(pre,point)
    res=dict(kind=kd,label=lab or pre,brands=[],dropped=[],zoom=None)
    if mount:
        if x[:2] in('Ar','Ul','Un'): res['brands'].append({'Ar':'Armacon','Ul':'UltiMAK','Un':'Unity Tactical'}[x[:2]])
        tags.append(mount)
    if NONE.match(squeeze(s.replace('"',''))): return {**res,'new':'None'}
    d=[]
    def grab(m): d.append(m[0].strip(' ()[],-'));return ' '
    s=DROP.sub(grab,s)
    if kd=='magazine': s=re.sub(r'\s+ALT$',' (ALT)',s)
    c=COL.sub(grab,s)
    if squeeze(c): s=c
    else: d.pop()
    rounds=None
    if kd in('magazine','ammo') or lab and kind(lab,'')=='magazine':
        m=RNDS.search(s)
        if m: rounds=m[1];s=RNDS.sub(' ',s,1)
        elif re.fullmatch(r'\d+',s.strip()): rounds=s.strip();s=''
    if kd in('sight','ironsight','rail','mount','other','magnification'):
        z=ZOOM.search(s)
        if z: res['zoom']=next(g for g in z.groups() if g)+'x';s=ZOOM.sub(' ',s,1)
        else:
            z=re.match(r'^(\d+(?:\.\d+)?)x (?=[A-Za-z])',s)
            if z: res['zoom']=z[1]+'x';s=s[z.end():]
    s=re.sub(r'\bSIG ?Sauer\b|\bSigSauer\b|\bSigRomeo\b',lambda m:'SIG Romeo' if 'omeo' in m[0] else 'SIG',s,flags=I)
    s=re.sub(r'\bVltor(?=IMOD)','Vltor ',s,flags=I);s=re.sub(r'\bAimpoint(?=PRO)','Aimpoint ',s)
    if 'p-mag' in s.lower() or re.search(r'\b[pe]mag',s,I): res['brands'].append('Magpul')
    for n,t,rx,rep in BRANDS:
        if n in keep: continue
        x=rx.sub(' ',s)
        if x!=s:
            if n not in res['brands']: res['brands'].append(n)
            s=x
    for rx,r in FIX: s=rx.sub(r,s)
    s=re.sub(r'[\[]([^\]]*)\]',r'(\1)',s);s=re.sub(r'\(\s*\)','',s);s=squeeze(s)
    s=re.sub(r'\b([A-Z][\w-]+(?: [A-Z][\w-]+)?) \1\b',r'\1',s)
    # variants go last, in parentheses
    var=tags+[squeeze(x) for x in re.findall(r'\(([^()]*)\)',s)];s=squeeze(re.sub(r'\([^()]*\)',' ',s))
    m=re.search(r' - ((?:Un)?folded|Collapsed|Extended|Top|Bottom|Left|Right|Side)$',s,I)
    if m: var.insert(0,m[1]);s=s[:m.start()]
    s=squeeze(re.sub(r'\s+[-–]\s+|\s*:\s*',' ',s))
    # the noun goes last
    for _ in range(2):
        m=LEAD.match(s+' ')
        if m and m.end()<len(s):
            h=re.match(HEADS,s)[0];rest=s[m.end():].strip()
            if h=='Collimator': h='Reflex Sight'
            if h=='Underbarrel': h=''
            e=re.search(r'(?<!\w)('+HEADS+r')$',rest);fam=lambda x:next((i for i,f in enumerate((r'Sight$|Scope|Sights|Reflector',r'Suppressor|Brake|Hider|Compensator','Grip|Foregrip|Stock','Magazine','Barrel|Handguard')) if re.search(f,x) and 'Laser' not in x),x[:5])
            if not h or e and fam(h)==fam(e[1]): s=rest
            elif e: break
            else: s=re.sub(r'^(.*?)( with .*)?$',lambda q:q[1]+' '+h+(q[2] or ''),rest)
        else: break
    s=' '.join(titled(w,i==0) for i,w in enumerate(s.split()))
    # barrel lengths first, in inches or mm
    if kd in('barrel','handguard'):
        s=re.sub(r'(?<![\w.-])(\d{1,2}(?:\.\d+)?)(?![\w."-])',lambda m:m[1]+'"' if 3<=float(m[1])<=32 and ('.' in m[1] or s.startswith(m[1]) or s.endswith(m[1])) else m[1],s,count=1)
        m=re.search(r'(?<!\S)(\d+(?:\.\d+)?(?:"|\s?mm))(?!\S)',s,I)
        if m: s=squeeze(m[1].lower().replace(' ','')+' '+s[:m.start()]+' '+s[m.end():])
    m=re.search(r'(?:^| )([Ww]ith|on|for|without) (?!\w+ Magazine$)',s);join=m[1] if m else ''
    if kd=='laser' and join=='on' or re.search(r'^(?:Laser|Flashlight)',s) and join=='on': m=None
    base,tail=(s[:m.start()],s[m.end():]) if m and (m.start() or join in('with','With')) else (s,'');join=join.lower()
    base=base.strip()
    rx=NOUNRX.get(kd)
    if kd in('sight','ironsight'):
        base=re.sub(r', Shroud$','',base) if ', Shroud' in base and not tail else base
        m=re.search(r'\s+(Tall|Short|Low|Canted|Riser)$',base)
        if m and m.start(): var.insert(0,m[1]);base=base[:m.start()]
    if kd=='ironsight' and not re.search('Sights?$|Reflex$',base) and any(r.search(base) for n,r in [x for x in MODEL if x[0] in('Reflex Sight','Holographic Sight','Scope')]) or kd=='ironsight' and base.endswith('Reflex'): kd=res['kind']='sight'
    if kd in('stock','bipod'):
        m=re.search(r'\s+(Folded|Unfolded|Collapsed|Extended)$',base)
        if m: var.insert(0,m[1]);base=base[:m.start()]
    if kd in('magazine','ammo') and not rounds:
        m=re.search(r'\bPolymer Magazine (\d0)\b(?!-)',base)
        if m: base=base.replace(m[0],'Polymer Magazine '+m[1]+'-Round')
        m=re.search(r'\b(\d+)-Round\b',base)
        if m: rounds=m[1];base=squeeze(base[:m.start()]+' '+base[m.end():])
    if rounds and (int(rounds)>0) and kd in('magazine','ammo'):
        base=squeeze(re.sub(r'(?<![\w-])Rounds$','',base))
        pm='Polymer Magazine' if 'Polymer Magazine' in base else 'Magazine'
        base=squeeze(re.sub(r'(?:Polymer )?Magazine\b',' ',base))
        m=re.search(r'\b(Cylinder|Belt|Box|Clip|Loader|Speedloader)$',base)
        base=squeeze(rounds+'-Round '+base+('' if m else ' '+pm))
    elif rounds: 
        base=re.sub(r'(?<![\w-])Magazine\b','',base) if base!='Magazine' else ''
        base=squeeze(base);base=(base+' ' if base else '')+rounds+'-Round'
        if not re.search(r'Drum|Cylinder|Belt|Box|Clip',base): base+=' Magazine'
        else:
            m=re.search(r'\b(Drum|Cylinder|Belt|Box|Clip)\b.*?(?=\d+-Round)',base);base=squeeze(base.replace(m[1],'',1))+' '+m[1]
    if kd=='magazine':
        m=re.match(r'^(.*?)((?:Polymer )?Magazine) ([^ ].*)$',base)
        if m and not re.search(r'^(?:[IVX]+|\d)$|Magazine|Clamp|Capacity|Drum$|Clip$|Holder|Extension|Coupler',m[3]): base=squeeze(m[1]+m[3]+' '+m[2])
    if kd in('barrel','stock','bipod','laser') and base in('Light','Heavy','Short','Long','Folded','Unfolded','Collapsed','Extended'): base+=' '+DEFAULT[kd]
    if kd=='magazine' and re.search(r'\bDrum$',base): base+=' Magazine'
    has=lambda:rx and rx.search(base)
    if (kd in DEFAULT or kd=='rail' or lab and kd=='other' and re.search(r'^(?:frame|slide|battery cap|bolt handle|charging handle|carry handle)$',lab,I)) and not has() and not ANYNOUN.search(base) or not base:
        noun=None
        if kd in('sight','rail','laser','muzzle','suppressor','foregrip','other','mount'):
            for n,r in MODEL:
                if r.search(base):
                    g=kd
                    if n in('Suppressor','Flash Hider','Compensator','Muzzle Brake') and kd not in('muzzle','suppressor'): continue
                    if n not in('Suppressor','Flash Hider','Compensator','Muzzle Brake') and kd in('muzzle','suppressor'): continue
                    if n in('Flashlight','Laser','Foregrip') and kd in('sight','mount'): continue
                    if kd=='mount' : continue
                    noun=n;break
        if not noun:
            h=set(hints)
            if kd=='muzzle': noun='Suppressor' if h&{'dn_HasMuzzle_Suppressor','HasSilencer'} else 'Compensator' if 'dn_HasMuzzle_Compensator' in h else 'Muzzle Brake' if 'dn_HasMuzzle_MuzzleBreak' in h else 'Bayonet' if 'dn_HasMuzzle_Bayonet' in h else None
            if kd=='sight': noun='Night Vision Scope' if h&{'dn_HasScope_NightVision','HasScopeNightVision'} else 'Recon Scope' if h&{'dn_HasScope_Recon'} else 'Scope' if h&{'dn_HasScope','HasScope'} or res['zoom'] and float(res['zoom'][:-1].split('-')[-1])>=1.9 else 'Reflex Sight' if 'dn_HasScope_ReflexSight' in h else None
            if kd=='pistolgrip' and h&{'dn_HasGrip_Rifle','dn_HasGrip_StockMarksmans','dn_HasGrip_StockShort','dn_HasGrip_Recoil'}: noun='Stock'
            if kd=='rail' and pre:
                p=next((n for n in('Laser','Flashlight','Scope','Magnifier','Bipod','Reflex Sight') if pre.lower().startswith(n.lower()[:5])),None)
                if p: noun=p
            if kd=='rail' and not noun and re.search(r'flashlight|mounted light|lumen',desc,I) and not re.search('laser',desc,I): noun='Light Mount' if 'mount for' in desc else 'Flashlight'
            if kd=='rail' and not noun and re.search(r'laser|\bbeam\b',desc,I): noun='Laser'
            if kd=='rail' and not noun: noun='Foregrip' if re.search(r'low|under|bottom|fore',(lab or '')+point,I) else 'Attachment' if not base else None
        if not noun and kd=='other' and pre and not lab: noun=pre
        if not noun and kd=='other' and lab and re.search(r'frame|slide$|battery cap|handle|magwell|carry handle|heatshield|^body$|front cap',lab,I) and not re.search('Cap$|Handle$',base): noun=' '.join(titled(w.lower(),True) for w in lab.split())
        noun=noun or DEFAULT.get(kd,'')
        if ' ' in noun and noun.split()[0] in base.split(): base=squeeze(re.sub(r'\b'+noun.split()[0]+r'\b','',base))
        if noun=='Sight' and re.search('Red Dot|Reflex|Holographic',base): noun='Sight'
        if base.endswith('Reflex') and noun.startswith('Reflex'): noun='Sight'
        if base.endswith('Red Dot'): noun='Sight'
        if kd=='stock' and re.fullmatch(r'(?:Un)?[Ff]olded|Collapsed|Extended',base): pass
        base=squeeze(base+' '+noun)
    elif kd=='sight' and base.endswith(' Sight') and not re.search(r'(?:Reflex|Red Dot|Holographic|Iron|Night|Glow|Bead|Ghost|Combat|Gunner|Laser|Peep|Aperture)\S* Sight$',base):
        for n,r in MODEL:
            if r.search(base[:-6]) and n!='Magnifier': base=base[:-5]+n;break
    if kd in('sight','ironsight'): 
        base=re.sub(r'\bReflex$','Reflex Sight',base);base=re.sub(r'\bRed Dot$','Red Dot Sight',base)
        base=re.sub(r'\bReflex Red Dot Sight','Red Dot Sight',base)
    if res['zoom']:
        m=re.search(r'(?:(?:Night Vision|Thermal|Recon|Reflex|Holographic|Red Dot|Iron) )?(?:Scope|Sights?|Magnifier)$',base)
        z=res['zoom']
        if kd=='magnification': base=z+' '+base.lstrip('+ ')
        if z not in base: base=squeeze(base[:m.start()]+' '+z+' '+base[m.start():]) if m else base+' '+z
    base=re.sub(r'\b(\w+(?: \w+)?) \1\b',r'\1',base)
    m=re.match(r'^(Monocle) (\S+)$',base)
    if m: base=m[2]+' '+m[1]
    s=base+(' '+join+' '+tail if tail else '')
    v=[]
    for x in var:
        if x.upper()=='ALT' : x='Alternate Reload' if 'reload' in desc.lower() else 'Alternate'
        x=' '.join(titled(w,i==0) for i,w in enumerate(x.split()))
        x={'STS':'See-Through','Sts':'See-Through','ER':'Empty Reload','TR':'Tactical Reload','Out':'Unfolded','Scope - Left':'Left','Scope':''}.get(x,x)
        if x=='B-13': x='B-13 Mount'
        if x and x not in v and x.lower() not in s.lower(): v.append(x)
    if re.search(r' Alt\b',s) and kd=='magazine': s=squeeze(re.sub(r' Alt\b','',s));v.append('Alternate Reload')
    if re.search(r'\bSTS\b',s): s=squeeze(re.sub(r'\bSTS\b','',s));v.append('See-Through')
    s=squeeze(s.replace('’',"'"))
    if v: s+=' ('+', '.join(v)+')'
    s=s.replace('’',"'")
    if q: s=q
    return {**res,'new':s[:1].upper()+s[1:],'dropped':d}
