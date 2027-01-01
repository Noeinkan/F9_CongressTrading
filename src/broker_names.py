"""Undo what broker statements do to a company name: "AUTODESK INC DEL PV$O.01", "NVRINCCMN", "METUFE".

Used for scanned filings, after the strict comparison in ``scan_names`` found nothing. Both sides of
the comparison go through :func:`loose_key`, and only an identical key counts, so a name is either
recognised whole or not at all.
"""
from __future__ import annotations

import re

_WORDS = {
    "INTL": "INTERNATIONAL", "INTERNTL": "INTERNATIONAL", "HLDG": "HOLDINGS", "HLDGS": "HOLDINGS",
    "HLDGCO": "HOLDINGS", "HOLDING": "HOLDINGS", "GRP": "GROUP", "FINL": "FINANCIAL", "SVCS": "SERVICES",
    "SVC": "SERVICES", "SVS": "SERVICES", "SRVCS": "SERVICES", "NATL": "NATIONAL", "INFO": "INFORMATION",
    "LABS": "LABORATORIES", "LAB": "LABORATORIES", "MFG": "MANUFACTURING", "PAC": "PACIFIC",
    "ELECTRS": "ELECTRONICS", "INDS": "INDUSTRIES", "INDL": "INDUSTRIAL", "MACH": "MACHINES",
    "BUS": "BUSINESS", "RIV": "RIVER", "WHSL": "WHOLESALE", "EST": "ESTATE", "EQTS": "EQUITIES",
    "EQUITIE": "EQUITIES", "SYS": "SYSTEMS", "CAP": "CAPITAL", "MTNS": "MOUNTAINS", "COS": "COMPANIES",
    "ADVNCD": "ADVANCED", "MICRO": "MICRO", "D": "DEVICES", "NAT": "NATIONAL", "INS": "INSURANCE",
    "PPTYS": "PROPERTIES", "PPTY": "PROPERTY", "TR": "TRUST", "AMER": "AMERICA", "EXCHG": "EXCHANGE",
    "TECH": "TECHNOLOGY", "ENTMT": "ENTERTAINMENT", "PRODS": "PRODUCTS", "RES": "RESOURCES",
    "COMMUNCTNS": "COMMUNICATIONS", "MTRS": "MOTORS", "RLTY": "REALTY", "LTG": "LIGHTING",
}
# Say nothing about which company it is.
_NOISE = frozenset(
    "THE INC INCORPORATED CORP CORPORATION CORPOR CO COMPANY LTD LIMITED PLC LLC SA NV AG SE AB SPA KGAA "
    "CMN CMV CVN CMI CM COM COMMON STOCK STK CAP SHS SHRS SHARES SHARE ST ORD ORDINARY NEW REG ADR ADS SPON SPONS "
    "SPND SPONSORED UNSPON UNSP UNSPONSORED UNSPONSORD SP REIT NON VTG VOTING UNIT UNITS AND DE DEL DELAWARE "
    "WISC WISCONSIN MINNESOTA MINN NJ PENN OHIO MD NEV NPV PV N V S A".split()
)
_CLASS = re.compile(r"\b(?:CLASS|CL)[\s\-]*([A-Z8])\b")
_ENDINGS = r"INCORPORATED|INC|CORPORATION|CORP|PLC|LTD|LLC|NV|AG|AB"


def _clean(name: str) -> str:
    text = name.upper().replace("\u2019", "'").replace("1NC", "INC").replace("'", "")
    text = re.sub(r"\bNETFLIX ING\b|\bNETFUX ING\b", "NETFLIX INC", text)
    text = re.sub(r"\b(?:ISIN|SEDOL|CUSIP|REGOFF|INV\d+)\b.*$", " ", text)
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]|/[A-Z]{2,3}/?(?=\s|$)|/NEW", " ", text)
    # Par value: "PV$O.01", "USDO 001", "EURO.001", "$1"
    text = re.sub(r"\s(?:PV\s?[$S]?|USD|EURO?|\$)[\sOD0-9.]*(?:CT)?(?=\s|$)", " ", text)
    # Words run together: "NVRINCCMN", "WORKDAY INCCLA", "VISA INC CLA SHRS"
    text = re.sub(r"C\s?M\s?N(?=\s|$|CL)", " CMN ", text)
    text = re.sub(rf"({_ENDINGS}|CO|COMPANY|OIL|ON)\.?(COM|SHS)\s?(?=CL|\s|$)", r"\1 \2 ", text)
    text = re.sub(rf"(?:(?<=\s)|(?<={'|'.join(['INC', 'COM', 'SHS', 'RP '])}))(?:CLASS|CL)\s?([A-C8])(?=\s|$|SHRS|SHS)", r" CLASS \1 ", text)
    text = re.sub(rf"(?<=[A-Z0-9]{{2}})(?<!BAN)({_ENDINGS})(?=[\s.,]|$)", r" \1", text)
    text = re.sub(r"\bPUB[A-Z]*\s+[LU][A-Z]*(?:\s+COMP[A-Z]*)?", " ", text)  # Public Limited Company, cut or misread
    return re.sub(r"[^A-Z0-9 ]", " ", text)


def share_class(name: str) -> str | None:
    found = _CLASS.search(_clean(name))
    return found.group(1).replace("8", "B") if found else None


def loose_key(name: str) -> str:
    """What is left of a name once spelling habits and the usual scanning slips are taken out."""
    text = _CLASS.sub(" ", _clean(name))
    key = "".join(_WORDS.get(word, word) for word in text.split() if word not in _NOISE)
    # Letters a scan mixes up, written one way on both sides: LINDE comes out as UNDE or UINDE.
    for wrong, right in (("UI", "U"), ("LI", "U"), ("0", "O"), ("1", "I"), ("5", "S"), ("8", "B")):
        key = key.replace(wrong, right)
    return key
