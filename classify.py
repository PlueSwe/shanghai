"""Klassning: IT-jobb?, roll, senioritet, språkkrav (engelska/kinesiska) med textbevis."""
import re

CJK = re.compile(r"[一-鿿]")
LATIN = re.compile(r"[A-Za-z]")

# ------------------------------------------------------------------ IT-filter
IT_TITLE = re.compile(r"""(?ix)
 software|developer|develop(ment)?\s+engineer|programmer|coder|\bsde\b|\bswe\b|
 back[\s-]?end|front[\s-]?end|full[\s-]?stack|web\b|mobile|android|\bios\b|flutter|react|
 \bjava\b|python|golang|\bgo\b\s+(developer|engineer)|c\+\+|\bc\#|\.net|node|php|rust|scala|kotlin|
 devops|devsecops|data\s+cent(er|re)|\bsre\b|site\s+reliability|reliability\s+engineer|cloud|kubernetes|platform\s+engineer|infrastructure|infra\b|
 data\s+(engineer|scientist|analyst|architect|platform|governance|warehouse|services|solution)|big\s+data|\bbi\b|business\s+intelligence|
 analytics\s+engineer|database|\bdba\b|\betl\b|
 machine\s+learning|\bml\b|\bmlops\b|\bai\b|artificial\s+intelligence|deep\s+learning|\bllm\b|\bnlp\b|computer\s+vision|
 algorithm|research\s+scientist|applied\s+scientist|
 \bqa\b|quality\s+assurance|test(ing)?\s+(engineer|automation|development|analyst|lead|manager)|\bsdet\b|automation\s+(engineer|test)|
 security|cyber|penetration|\bsoc\b|network\s+(engineer|admin)|
 \bit\b|i\.t\.|information\s+technology|helpdesk|help\s+desk|desktop\s+support|technical\s+support|support\s+engineer|
 system(s)?\s+(engineer|administrator|admin|analyst|architect)|sysadmin|
 solution(s)?\s+(architect|engineer)|architect|
 \bsap\b|\berp\b|\bcrm\b|salesforce|servicenow|oracle|dynamics|workday\s+(analyst|consultant)|
 embedded|firmware|\bbsp\b|kernel|driver|linux|rtos|gpu|cuda|compiler|hpc|high\s+performance|
 fpga|asic|verification\s+engineer|silicon|soc\s+design|
 game\s+(developer|programmer|engineer)|gameplay|unity|unreal|graphics\s+(engineer|programmer|developer)|rendering|
 blockchain|smart\s+contract|web3|quant(itative)?\s+(developer|engineer|researcher)|quant\s+dev|low\s+latency|trading\s+systems|
 technical\s+program|engineering\s+manager|technical\s+product|product\s+manager|scrum|agile\s+coach|tech\s+lead|\bcto\b|\bcio\b|
 robotics\s+software|autonomous|perception|\bslam\b|\bux\b|\bui\b\s+(designer|engineer)|digital\s+(product|solution|transformation)|
 forward\s+deployed|devrel|developer\s+(advocate|relations)|implementation\s+(engineer|consultant)|deployment\s+engineer|
 软件|开发|工程师|算法|数据|测试|运维|架构|前端|后端|程序|信息技术
""")

NOT_IT = re.compile(r"""(?ix)
 \bteacher\b|tutor|account\s+manager|nurse|physician|doctor\b|pharmacist|clinical\s+research|medical\s+(science|affairs)|
 accountant|accounting|auditor|tax\b|cashier|receptionist|chef|cook\b|barista|bartender|waiter|
 sales\s+(representative|executive|manager|director|associate)|account\s+(manager|executive)|business\s+development|
 marketing\s+(manager|specialist|executive)|brand\s+manager|merchandis|buyer\b|procurement|
 hr\b|human\s+resources|recruiter|talent\s+acquisition|legal|lawyer|counsel|paralegal|
 mechanical\s+engineer|civil\s+engineer|process\s+engineer|manufacturing\s+engineer|quality\s+engineer(?!.*software)|
 chemist|biolog|lab\s+technician|warehouse\s+(associate|worker)|driver\b(?!.*(software|kernel|device))|
 logistics|supply\s+chain(?!.*(system|software|data))|regulatory\s+affairs|medical\s+representative|
 english\s+teacher|esl|kindergarten|interior\s+design|architectural\s+design|fashion|apparel|footwear|graphic\s+designer
""")


def is_it(title, function=""):
    t = title or ""
    if re.search(r"(?i)\bsales\b|account\s+(manager|executive|director)|marketing|teacher|recruit", t) and not re.search(r"(?i)software|developer|programmer", t):
        return False
    if NOT_IT.search(t) and not re.search(r"(?i)software|developer|programmer|\bdata\b|\bit\b|\bai\b|systems?\s+engineer", t):
        return False
    if IT_TITLE.search(t):
        return True
    f = (function or "").lower()
    return "information technology" in f or "engineering" == f.strip()


# ------------------------------------------------------------------ Roll
ROLES = [
    ("AI / maskininlärning", r"machine\s+learning|\bml\b|mlops|\bai\b|artificial|deep\s+learning|\bllm|nlp|computer\s+vision|perception|algorithm|applied\s+scientist|research\s+scientist|算法|multimodal|agent"),
    ("Data", r"data\s+(engineer|scientist|analyst|architect|platform|governance|warehouse|services|solution)|big\s+data|\bbi\b|business\s+intelligence|analytics|database|\bdba\b|\betl\b|数据"),
    ("DevOps / SRE / Cloud", r"devops|devsecops|\bsre\b|site\s+reliability|reliability|cloud|kubernetes|platform\s+engineer|infrastructure|infra\b|运维|data\s+center"),
    ("Säkerhet", r"security|cyber|penetration|\bsoc\b(?!\s+design)|infosec|密码|安全"),
    ("Test / QA", r"\bqa\b|quality\s+assurance|test|\bsdet\b|测试"),
    ("Mobil", r"android|\bios\b|mobile|flutter|react\s+native"),
    ("Frontend", r"front[\s-]?end|\bui\b|\bux\b|react\b|vue|web\s+developer|前端"),
    ("Fullstack", r"full[\s-]?stack"),
    ("Backend", r"back[\s-]?end|\bjava\b|golang|\bgo\b|python|php|\.net|node|server|api\b|后端"),
    ("Inbyggt / firmware / system", r"embedded|firmware|\bbsp\b|kernel|driver|linux|rtos|gpu|cuda|compiler|hpc|system\s+software|嵌入式"),
    ("Halvledare / hårdvara", r"fpga|asic|verification|silicon|soc\s+design|chip|hardware"),
    ("Spel / grafik", r"game|gameplay|unity|unreal|graphics|rendering"),
    ("Fintech / kvant / trading", r"quant|low\s+latency|trading|blockchain|web3|smart\s+contract|crypto"),
    ("Affärssystem (SAP/ERP/CRM)", r"\bsap\b|\berp\b|\bcrm\b|salesforce|servicenow|oracle|dynamics|workday"),
    ("IT-drift / support", r"\bit\b|helpdesk|help\s+desk|desktop|technical\s+support|support\s+engineer|system(s)?\s+admin|sysadmin|network|end\s+user|service\s+desk"),
    ("Arkitektur", r"architect|架构"),
    ("Ledning / produkt", r"manager|director|head\s+of|\bvp\b|\bcto\b|\bcio\b|lead\b|product\s+owner|scrum|program"),
]
ROLES_C = [(n, re.compile(p, re.I)) for n, p in ROLES]


def role_of(title):
    t = title or ""
    for name, rx in ROLES_C:
        if rx.search(t):
            return name
    return "Utveckling" if re.search(r"(?i)software|develop|engineer|programmer|开发|工程师", t) else "Övrig IT"


# ------------------------------------------------------------------ Senioritet
def seniority_of(title, li_level=""):
    t = (title or "").lower()
    if re.search(r"\bintern\b|internship|实习|trainee|apprentice|summer\s+20", t):
        return "Praktik"
    if re.search(r"graduate|new\s+grad|campus|entry|junior|\bjr\b|校招|应届|fresh", t):
        return "Junior / nyexad"
    if re.search(r"director|head\s+of|\bvp\b|vice\s+president|\bcto\b|\bcio\b|chief", t):
        return "Chef / direktör"
    if re.search(r"manager|经理", t) and not re.search(r"product\s+manager|program\s+manager|project\s+manager", t):
        return "Chef / direktör"
    if re.search(r"principal|staff|distinguished|lead\b|architect|expert|资深|专家", t):
        return "Staff / lead"
    if re.search(r"senior|\bsr\.?\b|高级|\biii\b", t):
        return "Senior"
    l = (li_level or "").lower()
    if "intern" in l:
        return "Praktik"
    if "entry" in l:
        return "Junior / nyexad"
    if "director" in l or "executive" in l:
        return "Chef / direktör"
    if "mid-senior" in l:
        return "Senior"
    return "Mellan / ej angivet"


# ------------------------------------------------------------------ Språk
SENT_SPLIT = re.compile(r"(?<=[.!?;。；！？•·\n])\s*|\s+[-–•*]\s+")

CN_WORD = re.compile(r"(?i)mandarin|putonghua|中文|普通话|汉语|國語|国语|cantonese|粤语")
CHINESE_WORD = re.compile(r"(?i)\bchinese\b")
LANG_CTX = re.compile(r"(?i)language|speak|spoken|written|writing|fluen|proficien|native|bilingual|verbal|oral|communicat|read(ing)?\b|mandarin|english|command\s+of|skills?\b|level|hsk|口语|书面|流利")
EN_WORD = re.compile(r"(?i)\benglish\b|英语|英文")

REQ = re.compile(r"(?i)fluen|proficien|native|required|requirement|must|mandatory|essential|excellent|strong|good|solid|"
                 r"business[\s-]level|professional|working\s+(knowledge|proficiency)|command\s+of|bilingual|"
                 r"ability\s+to\s+(communicate|speak|read|write|work)|able\s+to|capable|written\s+and\s+(spoken|verbal|oral)|"
                 r"verbal\s+and\s+written|oral\s+and\s+written|spoken\s+and\s+written|communication\s+skills|skills\s+in|"
                 r"流利|熟练|精通|良好|要求|具备|能够|优秀")
PLUS = re.compile(r"(?i)\bplus\b|preferred|preferable|advantage|advantageous|nice[\s-]to[\s-]have|bonus|desirable|desired|"
                  r"an\s+asset|beneficial|is\s+a\s+merit|helpful|would\s+be\s+good|optional|ideally|favou?rable|welcome|"
                  r"not\s+(required|mandatory|necessary)|优先|加分")
HARD = re.compile(r"(?i)\brequired\b|\bmust\b|mandatory|essential|necessary|必须")
CN_NOT = re.compile(r"(?i)(no|without)\s+(chinese|mandarin)(\s+(language|skills?))?\s+(is\s+)?(required|needed|necessary)|"
                    r"(chinese|mandarin)(\s+[\w()-]+){0,3}?\s+(is\s+|are\s+)?(not|isn't|aren't)\s+(required|needed|necessary|mandatory|a\s+(must|requirement|prerequisite))|"
                    r"non[\s-](chinese|mandarin)[\s-]speak|no\s+need\s+(for|to\s+speak)\s+(chinese|mandarin)|"
                    r"english[\s-]only|only\s+english\s+(is\s+)?(required|needed)|(chinese|mandarin)\s+(is\s+)?optional")
CN_TITLE = re.compile(r"(?i)chinese[\s-]speak|mandarin[\s-]speak|mandarin|bilingual|中文|普通话")
EN_TITLE = re.compile(r"(?i)english[\s-]speak|native\s+english|english\s+(teacher|editor|writer)")


def sentences(text):
    return [s.strip() for s in SENT_SPLIT.split(text or "") if s and s.strip()]


def _snip(s, n=220):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def language_profile(title, text):
    """Returnerar dict med en/cn-klass och textbevis."""
    text = text or ""
    cjk = len(CJK.findall(text))
    lat = len(LATIN.findall(text))
    post_lang = "zh" if cjk > 40 and cjk > lat * 0.25 else ("en" if lat > 80 else ("unknown" if not text.strip() else "en"))
    if not text.strip():
        post_lang = "unknown"

    cn, cn_ev = "unknown", ""
    en, en_ev = "unknown", ""
    cn_rank = {"unknown": 0, "merit": 1, "not_required": 2, "required": 3}
    en_rank = {"unknown": 0, "merit": 1, "required": 2}

    for s in sentences(text):
        if len(s) > 600:
            s = s[:600]
        has_cn = bool(CN_WORD.search(s)) or bool(CN_NOT.search(s)) or (bool(CHINESE_WORD.search(s)) and bool(LANG_CTX.search(s)))
        has_en = bool(EN_WORD.search(s))
        if has_cn:
            if CN_NOT.search(s):
                lvl = "not_required"
            elif PLUS.search(s) and not HARD.search(s):
                lvl = "merit"
            elif REQ.search(s) or (has_en and re.search(r"(?i)\band\b|&|和|及", s)):
                lvl = "required"
            else:
                lvl = "merit" if re.search(r"(?i)knowledge\s+of|understanding\s+of", s) else "required"
            # explicit "inget krav" vinner över merit; krav vinner över allt
            if cn_rank[lvl] > cn_rank[cn]:
                cn, cn_ev = lvl, _snip(s)
        if has_en:
            if PLUS.search(s) and not HARD.search(s):
                lvl = "merit"
            elif REQ.search(s) or LANG_CTX.search(s):
                lvl = "required"
            else:
                lvl = None
            if lvl and en_rank[lvl] > en_rank[en]:
                en, en_ev = lvl, _snip(s)

    if CN_TITLE.search(title or "") and cn != "not_required":
        cn, cn_ev = "required", "Titeln: " + title
    if len(CJK.findall(title or "")) >= 2 and post_lang != "en":
        post_lang = "zh"  # kinesisk titel utan engelsk annonstext
    if post_lang == "zh" and cn != "required":
        cn, cn_ev = "required", "Annonsen är skriven på kinesiska"
    if EN_TITLE.search(title or "") and en == "unknown":
        en, en_ev = "required", "Titeln: " + title
    if en == "unknown" and post_lang == "en":
        en = "implied"
        en_ev = "Inget uttalat språkkrav – annonsen är skriven på engelska"
    return {"en": en, "en_ev": en_ev, "cn": cn, "cn_ev": cn_ev, "post_lang": post_lang}


# ------------------------------------------------------------------ Övrigt
def work_mode(text, extra_wp=""):
    w = (extra_wp or "").lower()
    if "remote" in w:
        return "Distans"
    if "hybrid" in w:
        return "Hybrid"
    t = (text or "").lower()
    if re.search(r"fully\s+remote|100%\s+remote|remote[\s-]first|work\s+from\s+anywhere|远程", t):
        return "Distans"
    if re.search(r"hybrid|work\s+from\s+home\s+\d|\d\s+days?\s+(in|at)\s+(the\s+)?office|flexible\s+work", t):
        return "Hybrid"
    if w in ("on-site", "onsite", "in office"):
        return "På plats"
    return "Ej angivet"


def flags(text):
    t = (text or "").lower()
    f = []
    if re.search(r"visa\s+(sponsor|support|assistance)|work\s+permit|sponsor(ship)?\s+(a\s+)?visa|z[\s-]visa|foreigner|expat|international\s+candidates", t):
        f.append("Visum/arbetstillstånd nämns")
    if re.search(r"relocat", t):
        f.append("Relocation")
    if re.search(r"housing|accommodation\s+(provided|allowance)|apartment\s+provided", t):
        f.append("Bostad/bidrag")
    if re.search(r"swedish|svenska|scandinavia|nordic", t):
        f.append("Svenska/Norden nämns")
    if re.search(r"overseas|global\s+team|international\s+team|multinational|cross[\s-]cultural|apac|asia[\s-]pacific", t):
        f.append("Internationellt team")
    return f


SAL = re.compile(r"(?i)((?:rmb|cny|¥|usd|\$)\s?\d[\d,.]*\s?k?\s?(?:[-–~to]+\s?(?:rmb|cny|¥|usd|\$)?\s?\d[\d,.]*\s?k?)?(?:\s?(?:/|per)\s?(?:month|year|annum|mo|yr))?|\d{1,3}(?:[.,]\d)?\s?k\s?[-–~]\s?\d{1,3}(?:[.,]\d)?\s?k(?:\s?(?:rmb|cny|/month|per month|·\d+薪))?|\d+[kK]-\d+[kK]·?\d*薪?)")


def salary(text, extra=""):
    if extra:
        return extra
    m = SAL.search(text or "")
    if m and re.search(r"\d{2}", m.group(0)):
        return m.group(0).strip()
    return ""


def employment_type(title, text, extra=""):
    e = (extra or "").lower()
    t = (title or "").lower()
    if "intern" in e or re.search(r"\bintern|internship|实习", t):
        return "Praktik"
    if "contract" in e or "temporary" in e or re.search(r"contract|contractor|freelance|temporary|外包", t):
        return "Konsult / visstid"
    if "part" in e:
        return "Deltid"
    return "Heltid"


RECRUITERS = re.compile(r"(?i)randstad|michael\s+page|robert\s+walters|hays|adecco|manpower|kelly\s+services|"
                        r"gravitas|allegis|talent|recruit|search|consult(ing)?\s+group|staffing|headhunt|hr\s+solutions|"
                        r"executive|lhh|jobgether|hiredchina|people|resourcing|aston\s+carter|harvey\s+nash|morgan\s+mckinley|"
                        r"page\s+group|confidential|undisclosed")


def is_recruiter(company):
    return bool(RECRUITERS.search(company or ""))


# ------------------------------------------------------------------ Svenska
SV_WORD = re.compile(r"(?i)\bswedish\b|svenska|瑞典语|瑞典文")
# Vagare: nordiska/skandinaviska språk, danska, norska (svenskar förstår ofta dessa)
NORD_WORD = re.compile(r"(?i)\b(scandinavian|nordic)[\s/-]+(\w+[\s/-]+)?(language|speak)|"
                       r"\b(danish|norwegian)\b|北欧语|北欧语言|斯堪的纳维亚语|丹麦语|挪威语")
SV_LANG = re.compile(r"(?i)language|speak|spoken|written|writing|fluen|proficien|native|bilingual|verbal|communicat|"
                     r"command\s+of|skills?\b|level|mother\s+tongue|svenska|语|knowledge\s+of")


def swedish_profile(text):
    """Efterfrågas svenska (eller nordiskt språk)? Returnerar (nivå, bevis).
    nivå: required/merit (svenska nämns) eller nordic (nordiskt/skandinaviskt språk, danska, norska) eller ''."""
    best, ev = "", ""
    rank = {"": 0, "nordic": 1, "merit": 2, "required": 3}
    for s in sentences(text or ""):
        s = s[:600]
        if SV_WORD.search(s):
            if not (SV_LANG.search(s) or re.search(r"(?i)language", s)):
                continue  # t.ex. "Swedish company", "Swedish market"
            lvl = "merit" if PLUS.search(s) and not HARD.search(s) else "required"
        elif NORD_WORD.search(s):
            if not SV_LANG.search(s):
                continue  # "Nordic market", "Danish company"
            lvl = "nordic"
        else:
            continue
        if rank[lvl] > rank[best]:
            best, ev = lvl, _snip(s)
    return best, ev


# ------------------------------------------------------------------ Internationell profil
# Tecken på att arbetsgivaren söker eller tar emot folk utifrån: expat, visum, relocation,
# engelska som modersmål, europeiska språk, team i Europa. Kinesiska som uttryckligen inte krävs
# läggs till i fetch_jobs.py (kommer från language_profile).
INTL_POS = [
    r"\bexpat(riate)?s?\b|\bforeigners?\b|foreign\s+(nationals?|passport\s+holders?|candidates|talents?)|"
    r"non[-\s]chinese|international\s+(candidates|applicants|talents?|hires?)|overseas\s+(candidates|applicants|talents?)",
    r"visa\s+(sponsor\w*|support|assistance|application)|sponsor\w*\s+(a\s+|your\s+|the\s+)?(work\s+)?visa|"
    r"work\s+permits?|z[-\s]visa|residence\s+permit",
    r"relocation\s+(package|support|assistance|allowance|bonus|is\s+(available|provided|offered))|"
    r"relocation\s+(and|&)\s+visa|relocate\s+to\s+(shanghai|china)",
    r"native\s+english|english\s+native|native[-\s]level\s+english|"
    r"english\s+(is\s+)?(as\s+)?(your\s+|a\s+)?(native|mother\s+tongue|first\s+language)",
    r"\b(swedish|nordic|scandinavian|german|french|italian|spanish|dutch|danish|norwegian|finnish|european)\s+"
    r"(language|speak\w*|native|fluen\w*|proficien\w*)|fluen\w*\s+in\s+(swedish|german|french|italian|spanish|dutch|"
    r"danish|norwegian|finnish)|\b(swedish|german|french|italian|spanish|dutch|danish|norwegian|finnish)[-\s]speaking",
    r"(teams?|colleagues|stakeholders|headquarters|hq)\s+(located\s+|based\s+)?(in|across)\s+(europe|sweden|germany|"
    r"france|the\s+netherlands|the\s+nordics|scandinavia|the\s+(us|uk|united\s+states))",
]
INTL_POS = [re.compile(p, re.I) for p in INTL_POS]
INTL_NEG = re.compile(r"(?i)visa\s+sponsorship\s*:?\s*no\b|relocation\s*:?\s*no\b|no\s+relocation|no\s+visa|"
                      r"(not|unable\s+to|cannot|can\s*not|will\s+not|won'?t|doesn'?t|does\s+not|do\s+not)\s+"
                      r"(be\s+able\s+to\s+)?(provide|offer|sponsor|support)|not\s+(available|eligible|applicable)|"
                      r"chinese\s+(nationals?|citizens?)\s+only|only\s+(chinese|local)\s+(nationals?|citizens?|candidates)|"
                      r"(within|elsewhere\s+in|from\s+other\s+cities\s+in)\s+(mainland\s+)?china")


def intl_profile(text):
    """Söker arbetsgivaren folk utifrån? Returnerar (True/False, bevis)."""
    # Formulärfält som "VISA Sponsorship: No", "Relocation Assistance Provided: No" eller tomma fält
    # ("VISA Sponsorship:" utan värde) står ofta över flera rader. Ja-svar görs om till en mening,
    # nej-svar och tomma fält tas bort innan texten delas i meningar.
    lab = r"(visa\s+sponsorship|relocation(\s+assistance)?(\s+provided)?|work\s+permit\s+sponsorship)"
    text = re.sub(rf"(?i){lab}\s*:\s*yes\b", r"\1 available.", text or "")
    text = re.sub(rf"(?i){lab}\s*:\s*((no|n/a|none|not\s+applicable)\b)?", " ", text)
    for s in sentences(text):
        s = s[:600]
        low = s.lower()
        # mallar som "{insert country-specific VISA}" eller "… is optional, use this sentence wherever …"
        if INTL_NEG.search(s) or "{insert" in low or "use this sentence" in low or "is optional" in low:
            continue
        if any(p.search(s) for p in INTL_POS):
            return True, _snip(s)
    return False, ""
