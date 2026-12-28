"""`extract_merchant()`: a short merchant key from a description (PRD MM4). Pure text rules, no model.

    UPI/SWIGGY/4031XXXX/Payment  →  SWIGGY
    Swiggy dinner                →  SWIGGY     (so a typed entry matches the bank's line, BR-I4)

The key is stored on every transaction and compared by equality, so changing these rules later changes what
matches: old rows keep the key they were saved with.

How it works: upper-case, remove dates, cut a bank line into its parts, and take the first two meaningful
words of the first part that has any. Two words, not one, so that BIG BASKET and BIG BAZAAR stay apart.
"""

import re
import unicodedata

MAX_WORDS = 2
# A key goes into B-tree indexes, whose entries have a size limit. Without a cap, one odd description could
# make the INSERT fail, and one odd row must never fail a whole import (PRD BR-I5).
MAX_LENGTH = 60

# How the money moved. A description that starts with one of these is a bank line.
_CHANNELS = frozenset(
    (
        "UPI IMPS NEFT RTGS POS ATM ACH NACH ECS BIL ONL INFT INB MMT ECOM EPOS "
        "VISA RUPAY MASTERCARD P2M P2A P2P"
    ).split()
)
# Words that say nothing about who was paid. REFUND is here so a refund gets its shop's key (BR-I7).
_NOISE = _CHANNELS | frozenset(
    (
        "DR CR DEBIT DEBITED CREDIT CREDITED CARD CASH WDL WITHDRAWAL DEPOSIT "
        "PAYMENT PAYMENTS PAID PMT TRANSFER TRF TXN TRANSACTION PURCHASE ORDER BILL INVOICE "
        "REFUND REFUNDED REVERSAL CASHBACK RETURN "
        "REF REFNO RRN UTR NO ID NUM NUMBER INFO "
        "TO FROM BY FOR AT ON IN OF VIA THE AND MY MR MRS MS "
        "PVT PRIVATE LTD LIMITED LLP INC CORP CO COMPANY WWW COM "
        "JAN JANUARY FEB FEBRUARY MAR MARCH APR APRIL MAY JUN JUNE JUL JULY AUG AUGUST "
        "SEP SEPT SEPTEMBER OCT OCTOBER NOV NOVEMBER DEC DECEMBER"
    ).split()
)
# What it was for. Dropped next to a name ("Swiggy dinner"), kept when it is all there is ("Dinner").
_PURPOSE = frozenset(
    "BREAKFAST LUNCH DINNER SNACK SNACKS MONTHLY RECHARGE SUBSCRIPTION RENEWAL TICKET TICKETS".split()
)

_MONTH = (
    r"(?:JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUNE?|JULY?|AUG(?:UST)?"
    r"|SEP(?:T(?:EMBER)?)?|OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)"
)
_DATE = re.compile(
    r"(?<![0-9A-Z])(?:"
    r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"  # 2026-12-05
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"  # 05/12/2026
    rf"|\d{{1,2}}[-/. ]?{_MONTH}(?:[-/. ]?\d{{2,4}})?"  # 05DEC26, 5 Dec
    rf"|{_MONTH}[-/. ]?\d{{2,4}}"  # DEC 2026
    r")(?![0-9A-Z])"
)
_HANDLE = re.compile(r"@[A-Z0-9.-]+")  # the bank half of a UPI ID or an email: swiggy@ybl
_MASKED = re.compile(r"\d*X{2,}\d*")  # 4031XXXX, XX1234


def extract_merchant(description: str) -> str:
    """The merchant key, or "" when nothing meaningful is left. "" means "unknown merchant" and is never
    used for a rule, the cache, refund detection, embeddings or top merchants (MM4)."""
    text = _HANDLE.sub(" ", _DATE.sub(" ", _normalise(description)))
    parts = [_words(part) for part in _parts(text)]
    for words in parts:
        if named := [word for word in words if word not in _PURPOSE]:
            return _key(named)
    return _key([word for words in parts for word in words])


def _normalise(text: str) -> str:
    """Upper case, full-width letters made normal, accents removed (CAFÉ = CAFE). Only the Latin accent
    marks go: vowel signs of Tamil, Hindi and other scripts are part of the word."""
    decomposed = unicodedata.normalize("NFKD", text).upper()
    return unicodedata.normalize("NFC", re.sub("[\u0300-\u036f'’]", "", decomposed))


def _parts(text: str) -> list[str]:
    """Bank lines are lists: UPI/DR/4031…/SWIGGY/YESB or NEFT-N123-ACME TECH-SALARY. A hyphen separates parts
    only in a bank line without slashes, so COCA-COLA stays together."""
    if "/" in text or "|" in text:
        return re.split(r"[/|]", text)
    first = re.match(r"\s*([A-Z0-9]+)", text)
    if first and first[1] in _CHANNELS:
        return text.split("-")
    return [text]


def _words(part: str) -> list[str]:
    # letters, marks and numbers stay (in every script), and & for H&M; everything else separates words
    spaced = "".join(c if c == "&" or unicodedata.category(c)[0] in "LMN" else " " for c in part)
    return [word for word in spaced.split() if _is_meaningful(word)]


def _is_meaningful(word: str) -> bool:
    if len(word) == 1 or word in _NOISE or _MASKED.fullmatch(word):
        return False
    digits = sum(c.isdigit() for c in word)
    return digits < 3 and digits < len(word)  # a reference number; 1MG and A2B are names


def _key(words: list[str]) -> str:
    return " ".join(words[:MAX_WORDS])[:MAX_LENGTH].rstrip()
