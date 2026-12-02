"""Classification: is it an internship, is it in Europe, which term, category, requirements."""
from __future__ import annotations

import html
import re

# ---------------------------------------------------------------- text helpers

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v]+")


def html_to_text(s: str | None) -> str:
    if not s:
        return ""
    s = html.unescape(s)  # Greenhouse double-escapes
    s = re.sub(r"(?i)<\s*(br|/p|/li|/h\d|/div|/tr)\s*/?>", "\n", s)
    s = re.sub(r"(?i)<\s*li[^>]*>", "\n• ", s)
    s = _TAG.sub(" ", s)
    s = html.unescape(s)
    s = _WS.sub(" ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


# ---------------------------------------------------------------- internship?

INTERN_RE = re.compile(
    r"\b(intern|interns|internship|internships|praktikum|praktikant(in)?|pflichtpraktikum|"
    r"stagiair|stagiaire|afstudeer\w*|stage|tirocinio|prácticas|becario|stáż|"
    r"placement|industrial placement|year in industry|summer analyst|summer associate|"
    r"summer (engineer|developer|technologist|programme|program)|off[- ]cycle|"
    r"werkstudent(in)?|working student|co-?op)\b",
    re.I,
)
NOT_INTERN_RE = re.compile(
    r"\b(early[- ]stage|late[- ]stage|stage manager|internal|international)\b", re.I
)


def is_internship(title: str) -> bool:
    t = NOT_INTERN_RE.sub(" ", title)
    return bool(INTERN_RE.search(t))


# ---------------------------------------------------------------- Europe?

COUNTRIES = {
    "United Kingdom": ["united kingdom", "uk", "u.k.", "england", "scotland", "wales", "northern ireland", "great britain", "gb"],
    "Ireland": ["ireland", "irl"],
    "Netherlands": ["netherlands", "the netherlands", "holland", "nl", "nederland"],
    "Belgium": ["belgium", "belgique", "belgië"],
    "Luxembourg": ["luxembourg"],
    "Germany": ["germany", "deutschland", "de", "deu"],
    "Austria": ["austria", "österreich"],
    "Switzerland": ["switzerland", "schweiz", "suisse", "svizzera", "ch"],
    "France": ["france", "fr"],
    "Spain": ["spain", "españa", "es"],
    "Portugal": ["portugal", "pt"],
    "Italy": ["italy", "italia", "it"],
    "Denmark": ["denmark", "danmark", "dk"],
    "Sweden": ["sweden", "sverige", "se"],
    "Norway": ["norway", "norge", "no"],
    "Finland": ["finland", "suomi", "fi"],
    "Iceland": ["iceland"],
    "Poland": ["poland", "polska", "pl"],
    "Czechia": ["czech republic", "czechia", "cz"],
    "Slovakia": ["slovakia"],
    "Hungary": ["hungary"],
    "Romania": ["romania", "ro"],
    "Bulgaria": ["bulgaria"],
    "Greece": ["greece"],
    "Croatia": ["croatia"],
    "Slovenia": ["slovenia"],
    "Serbia": ["serbia"],
    "Estonia": ["estonia"],
    "Latvia": ["latvia"],
    "Lithuania": ["lithuania"],
    "Cyprus": ["cyprus"],
    "Malta": ["malta"],
    "Ukraine": ["ukraine"],
}
CITIES = {
    "United Kingdom": "london|cambridge|oxford|manchester|edinburgh|glasgow|bristol|belfast|leeds|birmingham|reading|guildford|crawley|newcastle|cardiff|sheffield|nottingham|brighton|milton keynes|southampton|warwick|coventry|harwell|didcot",
    "Ireland": "dublin|cork|galway|limerick|shannon",
    "Netherlands": "amsterdam|rotterdam|delft|eindhoven|the hague|den haag|utrecht|leiden|veldhoven|nijmegen|groningen|enschede|amstelveen|hoofddorp|haarlem|breda|best|son en breugel|zwolle",
    "Belgium": "brussels|bruxelles|antwerp|ghent|gent|leuven|liège",
    "Germany": "berlin|munich|münchen|muenchen|hamburg|frankfurt|stuttgart|cologne|köln|düsseldorf|dusseldorf|dresden|karlsruhe|aachen|würselen|wuerselen|nuremberg|nürnberg|erlangen|darmstadt|heidelberg|walldorf|bonn|hannover|leipzig|ingolstadt|wolfsburg|garching|ulm|regensburg|jena|freiburg|mannheim|potsdam|bremen|neubiberg|oberkochen|sindelfingen",
    "Austria": "vienna|wien|graz|linz|innsbruck|salzburg|villach",
    "Switzerland": "zurich|zürich|geneva|genève|lausanne|basel|bern|zug|lugano|baden|rüschlikon|ruschlikon|winterthur",
    "France": "paris|lyon|grenoble|toulouse|sophia antipolis|nice|marseille|bordeaux|lille|nantes|rennes|montpellier|strasbourg|saclay|massy|la défense",
    "Spain": "madrid|barcelona|valencia|seville|sevilla|malaga|málaga|bilbao",
    "Portugal": "lisbon|lisboa|porto|braga|coimbra",
    "Italy": "milan|milano|rome|roma|turin|torino|bologna|naples|pisa|florence|firenze|genoa|genova|padova|trento",
    "Denmark": "copenhagen|københavn|aarhus|odense|aalborg",
    "Sweden": "stockholm|gothenburg|göteborg|malmö|malmo|lund|uppsala|linköping|kista",
    "Norway": "oslo|bergen|trondheim",
    "Finland": "helsinki|espoo|tampere|oulu",
    "Poland": "warsaw|warszawa|krakow|kraków|wroclaw|wrocław|gdansk|gdańsk|poznan|poznań|lodz|łódź|katowice",
    "Czechia": "prague|praha|brno|ostrava",
    "Hungary": "budapest",
    "Romania": "bucharest|bucurești|bucuresti|cluj|cluj-napoca|iasi|iași|timisoara|timișoara|brasov|brașov",
    "Bulgaria": "sofia|plovdiv",
    "Greece": "athens|thessaloniki",
    "Estonia": "tallinn|tartu",
    "Latvia": "riga",
    "Lithuania": "vilnius|kaunas",
    "Serbia": "belgrade|novi sad",
    "Croatia": "zagreb",
    "Slovakia": "bratislava|košice",
    "Slovenia": "ljubljana",
    "Luxembourg": "luxembourg",
    "Cyprus": "limassol|nicosia",
    "Malta": "valletta|sliema",
    "Ukraine": "kyiv|kiev|lviv|kharkiv",
}
REGION_RE = re.compile(r"\b(europe|european union|\beu\b|emea|eea|dach|benelux|nordics?|remote[ -]+(eu|europe|emea|uk))\b", re.I)
_US_STATES = "AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY"
NON_EU_RE = re.compile(
    rf"(,\s*({_US_STATES})\b|\b(united states|usa|u\.s\.|canada|ontario|quebec|british columbia|alberta|australia|new south wales|india|singapore|hong kong|china|japan|new mexico|massachusetts|connecticut|alabama|kentucky)\b|,\s*(ON|QC|BC|AB|NSW)\b)",
)
_COUNTRY_RES = []   # (country, regex, is_short_code)
for c, names in COUNTRIES.items():
    long = [n for n in names if len(n) > 3]
    short = [n for n in names if len(n) <= 3]
    if long:
        _COUNTRY_RES.append((c, re.compile(r"\b(" + "|".join(re.escape(n) for n in long) + r")\b", re.I), False))
    if short:
        # short codes only count as a trailing token, e.g. "Amsterdam, NL" or "Berlin - DE"
        _COUNTRY_RES.append((c, re.compile(r"(?:^|[,\-–(/]\s*)(" + "|".join(re.escape(n) for n in short) + r")\s*\)?\s*$", re.I), True))
_CITY_RES = [(c, re.compile(r"\b(" + v + r")\b", re.I)) for c, v in CITIES.items()]
_CITY_BY_COUNTRY = dict(_CITY_RES)


def europe_countries(locations: list[str]) -> list[str]:
    """Return the European countries mentioned in these location strings ([] = not Europe)."""
    found: list[str] = []
    for loc in locations:
        if not loc:
            continue
        hit = False
        for c, rx, short in _COUNTRY_RES:
            if rx.search(loc):
                # "Wilmington, DE" is Delaware: a 2-letter code only counts next to a known city of that country
                if short and not (_CITY_BY_COUNTRY.get(c) and _CITY_BY_COUNTRY[c].search(loc)):
                    continue
                found.append(c)
                hit = True
        if not hit and not NON_EU_RE.search(loc):
            for c, rx in _CITY_RES:
                if rx.search(loc):
                    found.append(c)
                    hit = True
                    break
        if not hit and REGION_RE.search(loc) and not NON_EU_RE.search(loc):
            found.append("Europe (remote/region)")
    out = []
    for c in found:
        if c not in out:
            out.append(c)
    return out


# ---------------------------------------------------------------- term

def classify_term(title: str, description: str = "") -> str:
    t = title.lower()
    head = (title + " " + description[:1500]).lower()

    def has(year, text):
        return re.search(rf"\b{year}\b", text) is not None

    if re.search(r"werkstudent|working student", t):
        return "Working student"
    # explicit years in the title win
    if has("2027", t) or re.search(r"\b2026\s*[/-]\s*(20)?27\b", t):
        if re.search(r"off[- ]cycle|spring|autumn|fall|winter|\b(6|5|4|3)[- ]months?\b|placement", t):
            return "Off-cycle 2027"
        return "Summer 2027"
    if has("2028", t):
        return "2028"
    if has("2026", t):
        return "2026 (stale)"
    if re.search(r"off[- ]cycle|spring internship|autumn internship|fall internship|winter internship|\b(6|5|4)[- ]months?\b|industrial placement|year in industry|placement year", t):
        return "Off-cycle 2027"
    if "summer" in t:
        return "Summer 2027"
    # fall back to the description
    if has("2027", head):
        if re.search(r"summer 2027|2027 summer|june 2027|july 2027", head):
            return "Summer 2027"
        return "Off-cycle 2027" if re.search(r"off[- ]cycle|spring 2027|autumn 2027|fall 2027|winter 2027", head) else "Summer 2027"
    if has("2028", head) and not has("2026", head):
        return "2028"
    return "Unspecified"


# ---------------------------------------------------------------- category

TRADING_FIRMS = re.compile(
    r"optiver|\bimc\b|flow traders|da vinci|jane street|citadel|hudson river|\bhrt\b|susquehanna|\bsig\b|maven|xtx|"
    r"g-research|qube|squarepoint|jump trading|\bdrw\b|five rings|tower research|akuna|old mission|tibra|mako|"
    r"eagle seven|virtu|marshall wace|winton|man group|qrt|quantlab|two sigma|de shaw|d\. ?e\. shaw|millennium|"
    r"jump|headlands|radix|vatic|optiver|allston|chicago trading|ctc\b|wincent|liquid capital|tower|"
    r"aspect capital|capula|brevan howard|graviton|qrt|caxton|garda|transmarket|nine mile",
    re.I,
)
NONTECH = (r"marketing|\bsales\b|human resources|\bhr\b|people (team|operations|lead)|recruit|talent acquisition|accounting|"
           r"\baudit\b|\btax\b|legal|compliance|communications?\b|\bpr\b|public relations|business development|"
           r"customer (success|support|service)|procurement|supply chain|logistic|office|event|content|copywrit|editorial|"
           r"brand|social media|graphic design|merchandis|retail|store|financial analyst|investment banking|"
           r"m&a|corporate finance|private equity|wealth management|treasury|controlling|esg|sustainab|pricing|"
           r"consult|strateg|assistant|photograph|influencer|press|journalis|fashion|hospitality|real estate|"
           # French / German / Dutch / Spanish / Italian
           r"achats?\b|commercial|juridique|droit|ressources humaines|\brh\b|comptab|contr[oô]le de gestion|"
           r"communication|vente|chargée? d.affaires|chargée? d.études|chargée? de|gestion de projet|"
           r"einkauf|personal|vertrieb|buchhaltung|rechnungswesen|presse|veranstaltung|recht|"
           r"inkoop|verkoop|financ|administraci|ventas|compras|amministrazione|acquisti|edici|lektorat|"
           r"laborat|technicien|qualit[eé]|hse\b|chimi|chemical|biolog|pharma|clinical|medical|nurs")
SOFT = (r"software|develop|d[ée]velopp|entwickl|ontwikkel|programm|\bswe\b|\bsde\b|backend|back-end|frontend|front-end|"
        r"full[- ]?stack|devops|\bsre\b|site reliability|platform engineer|infrastructure engineer|cloud|cyber|security engineer|"
        r"logiciel|informati|\bit\b|\bict\b|web|mobile|\bios\b|android|game (dev|engineer|programm)|compiler|kernel|"
        r"network engineer|database|test automation|automati(sation|sierung) de test|testautomati|tests? automati|"
        r"computer science|technology intern|tech intern|engineering intern|engineer intern|intern(ship)? engineer$|"
        r"architect|java|python|c\+\+|c#|rust\b|golang|react|\.net|sap developer|application")
CAT_RULES = [
    ("Quant / Trading", r"quant|trading|trader|market mak|algorithmic|\balgo\b|derivatives|options trad|systematic|"
                        r"risk quant|strats\b"),
    ("Embedded / Hardware", r"embedded|embarqu|eingebettet|firmware|fpga|asic|\brtl\b|verilog|vhdl|hardware|electronic|"
                            r"[ée]lectroni|elektronik|electrical|elektrotechn|\bchip|silicon|semiconductor|robot|mechatroni|"
                            r"\bpcb\b|analog|mixed[- ]signal|digital design|design verification|\bsoc\b|control (systems|engineer)|"
                            r"regelungstechn|autonomous|avionic|photonic|\brf\b|microcontroller|power electronics|"
                            r"system(s)? engineer|systemtechn"),
    ("ML / Data", r"machine learning|\bml\b|\bai\b|\bia\b|\bki\b|artificial intelligence|intelligence artificielle|"
                  r"data scien|data engineer|data analy|donn[ée]es|daten|analytics|deep learning|computer vision|\bnlp\b|"
                  r"\bllm|research scientist|research engineer|\bdata\b|agentic|\bagents?\b|research intern"),
    ("Software", SOFT),
]
CAT_RES = [(c, re.compile(p, re.I)) for c, p in CAT_RULES]
NONTECH_RE = re.compile(NONTECH, re.I)
TECH_TITLE_RE = re.compile(SOFT + r"|engineer|ingénieur|ingenieur|technical|technolog", re.I)
STRONG_TECH_DESC = re.compile(r"python|c\+\+|java\b|javascript|typescript|\bsql\b|programming|programmier|"
                              r"software (development|engineering)|développement logiciel|softwareentwicklung|git\b|linux|"
                              r"algorithm|machine learning|embedded|fpga|verilog|vhdl", re.I)


def classify_category(title: str, description: str = "", hint: str = "") -> str:
    t = title
    if re.search(r"business development|sales", t, re.I) and not re.search(r"software|engineer", t, re.I):
        return "Non-tech"
    for cat, rx in CAT_RES:
        if rx.search(t):
            # "Data" or "AI" inside a clearly business title (e.g. "Marketing Data Analyst") stays tech; but
            # "Software" matched only via generic words in a non-tech title does not.
            if cat == "Software" and NONTECH_RE.search(t) and not re.search(r"software|(?<!business )develop|d[ée]velopp|entwickl|programm|engineer", t, re.I):
                return "Non-tech"
            return cat
    if NONTECH_RE.search(t):
        return "Non-tech"
    h = hint.lower()
    if "quant" in h:
        return "Quant / Trading"
    if "hardware" in h:
        return "Embedded / Hardware"
    if "ai" in h or "data" in h:
        return "ML / Data"
    if "software" in h:
        return "Software"
    # generic engineering titles (mechanical, civil, process...) or tech-heavy descriptions
    hits = len(set(m.group(0).lower() for m in STRONG_TECH_DESC.finditer(description[:4000])))
    if hits >= 2:
        return "Other tech"
    if TECH_TITLE_RE.search(t):
        return "Other tech"
    return "Non-tech"


# ---------------------------------------------------------------- requirements

TECH = {
    "C++": r"c\+\+|\bcpp\b", "C": r"(?<![\w+#])C(?![\w+#])(?=[\s,/)])", "Rust": r"\brust\b", "Python": r"\bpython\b",
    "Java": r"\bjava\b(?!script)", "Go": r"\bgolang\b|\bgo\b(?= (?:language|programming|,|/))", "Kotlin": r"\bkotlin\b",
    "C#": r"c#|\.net\b", "JavaScript/TypeScript": r"javascript|typescript|\breact\b|node\.?js", "OCaml": r"\bocaml\b",
    "Haskell": r"\bhaskell\b", "Scala": r"\bscala\b", "Verilog/SV": r"verilog|systemverilog", "VHDL": r"\bvhdl\b",
    "SQL": r"\bsql\b", "Linux": r"\blinux\b", "CUDA": r"\bcuda\b", "PyTorch": r"pytorch", "MATLAB": r"matlab",
    "ROS": r"\bros2?\b", "Kubernetes": r"kubernetes|\bk8s\b", "AWS/GCP/Azure": r"\baws\b|\bgcp\b|azure",
}
TECH_RES = {k: re.compile(v, re.I) for k, v in TECH.items()}
TECH_RES["C"] = re.compile(TECH["C"])  # case-sensitive for bare C

DEGREE = {
    "Bachelor's": r"bachelor|\bbsc\b|\bb\.sc|undergrad|\bbs\b|\bba\b|\bbeng\b|\bmeng\b",
    "Master's": r"master|\bmsc\b|\bm\.sc|\bms\b|\bmeng\b|graduate student",
    "PhD": r"\bph\.?d|doctoral|doctorate",
}
DEGREE_RES = {k: re.compile(v, re.I) for k, v in DEGREE.items()}

REQ_HEAD = re.compile(
    r"(requirements|qualifications|what we('re| are) looking for|who you are|about you|you have|you bring|"
    r"what you('ll)? (need|bring)|your profile|profile|skills|must have|minimum qualifications|"
    r"basic qualifications|ideal candidate|we('d)? love|what we expect|wat vragen wij|dein profil|ihr profil|was du mitbringst)",
    re.I,
)
STOP_HEAD = re.compile(
    r"(benefits|what we offer|we offer|perks|why join|about us|about the company|compensation|salary|"
    r"how to apply|equal opportunit|diversity|our commitment|privacy|what('s| is) in it for you|wir bieten)",
    re.I,
)
DEADLINE_RE = re.compile(
    r"(deadline|apply by|applications? (will )?close|closing date|application window|apply before|submit .{0,30} by)[^\n.]{0,80}",
    re.I,
)
DURATION_RE = re.compile(r"\b(\d{1,2}(\s*[-–]\s*\d{1,2})?)\s*(weeks?|months?)\b", re.I)
GRAD_RE = re.compile(r"(graduat\w*|final[- ]year|penultimate|expected to graduate|class of)[^\n.]{0,60}(20(26|27|28|29))", re.I)
VISA_RE = re.compile(r"(right to work|work authori[sz]ation|eligible to work|visa sponsorship|sponsor(ship)? (is )?(not )?(available|provided)|unable to sponsor|cannot sponsor|work permit)", re.I)
ENROLL_RE = re.compile(r"(currently enrolled|enrolled (in|at)|must be a (current )?student|pursuing a (bachelor|master|degree))", re.I)


def extract_requirements(desc: str) -> dict:
    out: dict = {}
    if not desc:
        return {"tech": [], "degree": [], "requirements": "", "notes": [], "deadline_text": ""}
    out["tech"] = [k for k, rx in TECH_RES.items() if rx.search(desc)]
    out["degree"] = [k for k, rx in DEGREE_RES.items() if rx.search(desc)]

    # requirements section
    lines = [l.strip() for l in desc.split("\n") if l.strip()]
    req_lines: list[str] = []
    capturing = False
    for l in lines:
        if len(l) < 80 and REQ_HEAD.search(l) and not l.startswith("•"):
            capturing = True
            continue
        if capturing and len(l) < 80 and STOP_HEAD.search(l) and not l.startswith("•"):
            if req_lines:
                break
            capturing = False
            continue
        if capturing:
            req_lines.append(l.lstrip("•-– ").strip())
        if sum(len(x) for x in req_lines) > 900:
            break
    if not req_lines:  # fall back: bullets that read like requirements
        req_lines = [l.lstrip("•-– ") for l in lines if l.startswith("•") and re.search(
            r"experience|knowledge|proficien|familiar|degree|student|studying|skills|ability|understanding", l, re.I)][:8]
    req = " • ".join(req_lines)
    out["requirements"] = (req[:950] + "…") if len(req) > 950 else req

    notes = []
    m = GRAD_RE.search(desc)
    if m:
        notes.append("Grad: " + m.group(0).strip()[:90])
    m = DURATION_RE.search(desc)
    if m:
        notes.append("Duration: " + m.group(0))
    m = VISA_RE.search(desc)
    if m:
        s = desc[max(0, m.start() - 60): m.end() + 60].replace("\n", " ")
        notes.append("Work auth: …" + s.strip() + "…")
    if ENROLL_RE.search(desc):
        notes.append("Must be enrolled as a student")
    out["notes"] = notes
    m = DEADLINE_RE.search(desc)
    out["deadline_text"] = m.group(0).strip()[:120] if m else ""
    return out


def match_keywords(text: str, keywords: list[str]) -> list[str]:
    hits = []
    for k in keywords:
        pat = re.escape(k)
        if re.match(r"\w", k):
            pat = r"(?<![\w])" + pat
        if re.search(r"\w$", k):
            pat = pat + r"(?![\w])"
        if re.search(pat, text, re.I):
            hits.append(k)
    return hits
