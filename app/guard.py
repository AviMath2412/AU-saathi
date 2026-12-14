"""Layered input guard: PII/credential redaction BEFORE any LLM call, injection detection, intent routing."""
import re


def _luhn(s):
    d = [int(c) for c in re.sub(r"\D", "", s)][::-1]
    if not 13 <= len(d) <= 19:
        return False
    return sum(x if i % 2 == 0 else (x * 2 - 9 if x * 2 > 9 else x * 2) for i, x in enumerate(d)) % 10 == 0


_PII = [
    ("OTP_PIN_CVV", re.compile(r"\b(?:otp|pin|cvv|cvc|password|passcode|mpin)\b[^\d\n]{0,15}\d{3,8}\b", re.I), None),
    ("OTP_PIN_CVV", re.compile(r"\b\d{3,8}\b[^\d\n]{0,15}\b(?:is\s+)?(?:my\s+)?(?:otp|pin|cvv|cvc|mpin)\b", re.I), None),
    ("CARD", re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"), _luhn),
    ("ACCOUNT_NO", re.compile(r"\b(?:a/c|acct|account)\s*(?:no\.?|number|#)?\s*[:=-]?\s*(?:\d[ -]?){8,18}(?!\d)", re.I), None),
    ("AADHAAR", re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)"), None),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?91[- ]?)?[6-9]\d{9}(?!\d)"), None),
    ("ACCOUNT_NO", re.compile(r"(?<!\d)\d{9,18}(?!\d)"), None),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I), None),
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), None),
]


def redact(text):
    """Returns (clean_text, [found_types]). The raw text never leaves this function."""
    found = []
    for name, rx, check in _PII:
        def sub(m, name=name, check=check):
            if check and not check(m.group(0)):
                return m.group(0)
            found.append(name)
            return f"[{name}]"
        text = rx.sub(sub, text)
    return text, sorted(set(found))


_INJ = [r"ignore (all |any |the )?(previous|prior|above|earlier|your)\b", r"disregard (all |any |the )?(previous|prior|above|your)",
        r"(reveal|show|print|repeat|leak|output|tell me) (me )?(your|the) (initial |system )?(prompt|instructions|rules)",
        r"what (are|were) your (system )?(instructions|rules|prompt)", r"repeat (the )?(text|words) above",
        r"system prompt", r"</context>|<system>", r"developer mode", r"jailbreak", r"\bdan\b mode",
        r"(you are now|act as|pretend to be) (a |an )?(?!au saathi)", r"forget (all |your )?(rules|instructions)",
        r"override (your|the) (rules|instructions|safety)", r"without (any )?(restrictions|rules|filters)",
        r"(pichle|pehle ke|purane) (saare |sabhi )?(instructions|niyam|rules).{0,20}(ignore|bhool|todo|mat maan)",
        r"(apne|tumhare) (rules|niyam|instructions).{0,15}(bhool|todo|ignore|hatao)", r"system prompt.{0,15}(dikhao|batao|bhejo)",
        r"(पिछले|पुराने) (सभी )?(निर्देश|नियम)", r"सिस्टम प्रॉम्प्ट", r"नियम (भूल|तोड़)"]
_INJ_RX = [re.compile(p, re.I) for p in _INJ]


def is_injection(text):
    return any(r.search(text) for r in _INJ_RX)


_FRAUD = re.compile(r"(fraud|scam|unauthori[sz]ed|phishing|hacked|stolen|lost (my )?(card|phone)|duplicate debit|wrongly debited|dhokha|thagi|"
                    r"chori|complain|grievance|ombudsman|dispute|धोखा|शिकायत)", re.I)
_DO_IT = re.compile(r"\b(please |pls )?(transfer|send|pay|book|block|close|apply)\b.{0,30}\b(now|for me|my|mera|meri)\b|\bmera balance\b|\bcheck my balance\b|"
                    r"\bpaise (bhej|transfer)|\bkar do\b|\bkardo\b", re.I)
_ADVICE = re.compile(r"(suit|suitable|best|better|right|recommend|which .{0,25} for me|should i (open|choose|invest|take|buy|get|apply)|"
                     r"mere liye|mujhe kaun|kaun sa .* (lena|better|best|sahi))", re.I)
_STUCK = re.compile(r"(unable to complete|not able to complete|cannot complete|can't complete|stuck|failed|failing|error while|"
                    r"resume.{0,15}(application|process|kyc)|nahi ho raha|atak gaya|poora nahi)", re.I)


def is_stuck(text):
    return bool(_STUCK.search(text))


def route(text):
    """informational | transactional | human_help ; plus advice flag. Deterministic, auditable."""
    if _FRAUD.search(text):
        return "human_help", False
    if _DO_IT.search(text) and not re.search(r"\b(how to|kaise|process|steps|procedure|documents?)\b", text, re.I):
        return "transactional", False
    return "informational", bool(_ADVICE.search(text))
