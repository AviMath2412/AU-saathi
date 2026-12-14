"""Language detection, Hinglish normalisation, typo repair. Rule-based by design: fast, deterministic, testable."""
import difflib
import re

HINGLISH = set("""kya kaise kitna kitni kitne hai hain hoga hogi chahiye chahie kholna kholne karna karne karu karun mujhe mera meri mere
aur nahi nahin batao bataiye batayein ke ki ka liye mein kab kahan kaun iske uske isme usme wala wali paisa khata khate byaj vyaj
sakta sakte sakti honi hona hone hota hoti milega milegi lagega lagenge rakhna rakhne dikhao bhejo apna apne
kyu kyun bata samjhao lagta lagti padta padega milege chahie kholni bhejna nikalna""".split())
STOP = set("""a an the is are was were be to of for in on at and or with by from as it its this that these those my me i you your do does
can how what which who when where why please tell about of are there any if will would should could
explain simple language words meaning mean define definition details information very easy next
bhasha aasaan samjhao samjhaiye arth matlab""".split()) | HINGLISH
# Hinglish/Hindi term -> English index term (index is English). Appended to the query, never replaces it.
LEXICON = {"khol": "open", "kholo": "open", "kholen": "open", "kholein": "open", "umar": "age", "umra": "age", "aayu": "age", "khata": "account", "khate": "account", "byaj": "interest", "vyaj": "interest", "dar": "rate", "kholna": "open",
           "kholne": "open", "kagaz": "documents", "kagzat": "documents", "shulk": "charges", "bachat": "savings",
           "jama": "deposit", "nikalna": "withdraw", "karz": "loan", "udhaar": "loan", "paisa": "money", "sampark": "contact",
           "shakha": "branch", "pata": "address", "vrudh": "senior", "mahila": "women", "vidyarthi": "student", "kisan": "kisan",
           "sasta": "charges", "fayde": "benefits", "niyam": "terms", "bima": "insurance", "suraksha": "insurance",
           "खाता": "account", "खाते": "account", "बचत": "savings", "डिजिटल": "digital", "दस्तावेज़": "documents", "दस्तावेज": "documents",
           "खोलने": "open", "खोलना": "open", "ब्याज": "interest", "शुल्क": "charges", "पात्रता": "eligibility", "सेविंग्स": "savings",
           "अकाउंट": "account", "आधार": "aadhaar", "क्रेडिट": "credit", "कार्ड": "card", "वीडियो": "video", "न्यूनतम": "minimum",
           "बैलेंस": "balance", "जमा": "deposit", "सीनियर": "senior", "वरिष्ठ": "senior", "चेक": "cheque", "चेकबुक": "cheque",
           "लॉकर": "locker", "फिक्स्ड": "fixed", "मियादी": "fixed", "केवाईसी": "kyc", "लाभार्थी": "beneficiary", "नॉमिनी": "nominee",
           "डेबिट": "debit", "सैलरी": "salary", "वेतन": "salary", "बीमा": "insurance", "फायदे": "benefits", "लाभ": "benefits",
           "शिकायत": "complaint", "धोखाधड़ी": "fraud", "daakhil": "deposit", "avedan": "apply", "patrata": "eligibility", "dastavez": "documents",
           "डिपॉजिट": "deposit", "दर": "rate", "दरें": "rate", "नागरिक": "citizen", "नागरिकों": "citizen",
           "unable": "resume", "stuck": "resume", "age": "years", "उम्र": "years", "आयु": "years"}
STOP -= set(LEXICON)   # Hinglish words with an English index equivalent must survive stop-word removal
DEV_STOP = set("के लिए कौन से चाहिए है हैं में का की को क्या कैसे कितना कितनी और मुझे मेरा मेरे आप यह इस इसके उसके कृपया बताइए बताओ कहाँ कब ले कर करें सकता सकते आसान भाषा समझाइए मतलब".split())
STOP |= DEV_STOP
DEV = re.compile(r"[\u0900-\u097F]")
TOKEN = re.compile(r"[\w\u0900-\u097F]+", re.U)


def detect_lang(t: str) -> str:
    letters = [c for c in t if c.isalpha()]
    if letters and len(DEV.findall(t)) / len(letters) > 0.3:
        return "hi"
    toks = [_n(w) for w in TOKEN.findall(t)]
    return "hinglish" if sum(w in HINGLISH for w in toks) >= 2 else "en"


_SUF = ("ibility", "ability", "ilities", "ations", "ation", "ities", "ility", "ments", "ment", "ible", "able", "ness", "ings", "ing", "ies", "ied", "ed", "es", "ly", "s")


def stem(w: str) -> str:
    """Crude suffix stripper so eligible/eligibility, charge/charges, document/documents match."""
    if not w.isascii() or len(w) < 5 or w.endswith("ss"):
        return w
    for s in _SUF:
        if w.endswith(s) and len(w) - len(s) >= 3:
            w = w[: -len(s)]
            break
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def _n(w: str) -> str:
    return w.lower().replace("\u095b", "\u091c").replace("\u093c", "")


LEXICON = {_n(k): v for k, v in LEXICON.items()}
STOP = {_n(w) for w in STOP}


def tokens(t: str):
    return [_n(w) for w in TOKEN.findall(t)]


def content_terms(t: str):
    return [w for w in tokens(t) if w not in STOP and len(w) > 1]


def repair(terms, vocab):
    """Spelling repair against the index vocabulary (handles 'acount', 'documnts', 'interst')."""
    out = []
    for w in terms:
        if w in vocab or len(w) < 5 or DEV.search(w):
            out.append(w)
            continue
        m = difflib.get_close_matches(w, vocab_by_len(vocab, len(w)), n=1, cutoff=0.82)
        out.append(m[0] if m else w)
    return out


_VL = {}


def vocab_by_len(vocab, n):
    key = id(vocab)
    if key not in _VL:
        _VL[key] = {}
        for v in vocab:
            _VL[key].setdefault(len(v), []).append(v)
    return [v for k in (n - 1, n, n + 1) for v in _VL[key].get(k, [])]


def expand(terms):
    extra = [LEXICON[w] for w in terms if w in LEXICON]
    return terms + [e for e in extra if e not in terms]
