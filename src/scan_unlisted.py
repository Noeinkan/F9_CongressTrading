"""Tell apart, in a scanned filing, the assets that never have a ticker: bonds, bank notes, cash, options.

Typed House filings carry a class code ("[GS]") that says so; paper ones do not, and every city bond
sat on the Review page as a company nobody had recognised. Asked only after the company search found
nothing. What fits no rule stays on the Review page.
"""
from __future__ import annotations

import re

_LINKED = re.compile(r"\b(?:L?INKED|UNKED|UINKED|LNKE?D)\s+T[OD]\b|\bMTN\b", re.I)
_OPTION = re.compile(r"^(?:CA[L1I]{1,2}|PUT)\s*[/(]|^PUT [A-Z]{3,4} .*\d\d$", re.I)
_CASH = re.compile(r"\bSWEEP\b|\b5WEEP\b|MONEY\s?MARKET|\bMM F(?:UN)?D\b|\bTIME DEPOSITS?\b|\bCHASE BANK\s?-\s?USD$|\bBANK CD\b|^JPM 100% US TREAS", re.I)
_FUND = re.compile(r"\bETF\b|\bFUND\b|\bFDS?\b|ISHARES|VANGUARD|PORTFOLIO|\bSPDR\b", re.I)
_TREASURY = re.compile(
    r"\b(?:U\.?\s?S\.?|UNITED (?:STATES|STS))\s*(?:TREAS|TIEAS|TSY)|^TREASURY (?:BILL|NOTE|BOND)|^FEDERAL HOME LOAN BANK", re.I
)
# A coupon or a maturity date; "HYBRID PERPETUAL" is how brokers call a bank's perpetual bond.
_DEBT = re.compile(
    r"\bH[YV]BRI[DO]\b|\bPERPETUAL|\d\s?%|\b\d{1,2}/\d{1,2}/\d{2,4}\b|\bBE/R\b|MUNIC\w*\s+BOND|\bZERO CPN\b", re.I
)
_COMPANY = re.compile(
    r"\b(?:INC|CORP|CORPORATION|CO|COMPANY|CMN|COM|LTD|PLC|LLC|LP|ADR|ADS|ETF|FUND|FD|SHS|TRUST|HOLDINGS?)\b", re.I
)
# A state as bond desks write it. None of these is an ordinary word.
_PLACE = re.compile(
    r"\b(?:CNTYS?|CNTYY|ALA|ARIZ|CALIF|COLO|CONN|FLA|KANS|MICH|MINN|NEB|NEV|OKLA|ORE|TENN|TEX|WASH|WIS|"
    r"HAWAII|ILL|N ?D|N MEX|N ?Y|NYS|OHIO|(?:ALASKA|ARIZONA|ARK|ARKANSAS|COLORADO|CA|CALIFORNIA|CONNECTICUT|CT|DELAWARE|FLORIDA|GEORGIA|"
    r"ILLINOIS|INDIANA|IOWA|KENTUCKY|KY|LOUISIANA|MAINE|MARYLAND|MASSACHUSETTS|MASS|MICHIGAN|MINNESOTA|"
    r"MISSOURI|NEW (?:HAMPSHIRE|JERSEY|MEXICO|YORK)|NEBRASKA|NY|RHODE ISL?|SC|SOUTH DAKOTA|TEXAS|VIRGINIA|"
    r"WASHINGTON|WEST VIRGINIA|WISCONSIN|WYOMING) ST)\b",
    re.I,
)
# What the money is for, or the kind of bond.
_SHORT_PLACE = re.compile(r"\b(?:AR|AZ|CT|FL|GA|HI|IA|IL|IN|KY|MI|MN|NC|NV|OH|PA|SC|TN|TX|VA|WA|HAWAII|IOWA|ILL|DISTRICT COLUMBIA|METRO)\b")
_PURPOSE = re.compile(
    r"\b(?:G ?O|REVS?|RV|BDS|NTS|WTS|CTFS|COPS?|INDPT|(?:UNI |AREA |CITY |PUB )?SCHS?|ISD|ASD|SD|HSG|HSP|HOSP|HLTH|HEA|"
    r"HEALTH|ARPTS?|AIRPORTS|TRANSN|TRANS|TRAN|TPK|TWY|TOLL|EXPWY|SWR|SEW|WTR|WTRWKS|WWTR|WPC|UTILS?|ELEC|ENERGY|EGY|AUTH|AUTHN?Y?|AUTHNY|AT|"
    r"AGY|AGCY|DEV|FING|FIN|EDL|EDA|EDU|TAX|SPL|SAN|FLOOD|CMNTY|COLLEGE|UNIV|MUN|MTG|DORM|TFA|HDC|INFRASTR\S*|"
    r"INFRASTRUCTURE|IMPT|PURP|CONVENTION|CULTURAL|LIBR|AVTN|SLS|SALES|SECURITIZATION|AREA|SYS|DT|SDH?#?\S*|GEN|PWR|PK|PORT|RDA|COMMN|BRDG|TUNL|DIST|DEPT|DPT|LN|STUD)\b",
    re.I,
)
_PRIVATE = re.compile(
    r"\bALL?[OA]CA?[TE]+\b|ALLOCATE|\b(?:CAPITAL|PARTNERS|PTRS|FUND|FD|INVESTMENTS?|INV|FINANCE|HOLDINGS|AGRIFOOD)\b.*"
    r"\b(?:L\.?P|LLC|[IV1L]{1,3}L?P|[IVX]{2,}|\d)\.?$|\bPRIVATE (?:CREDIT|EQUITY)\b|^HEDGE FUND|^BDT CAPITAL|\bVENTURES?\b",
    re.I,
)


# As stored in ``transactions.asset_type``; cash and private funds keep the type their name gives them.
ASSET_TYPES = {"option": "option", "structured_note": "structured_note", "bond": "bond"}


def unlisted_kind(name: str) -> str | None:
    """``option``, ``structured_note``, ``cash``, ``bond`` or ``private_fund``; None when it may be listed."""
    text = " ".join((name or "").split())
    if _OPTION.search(text):
        return "option"
    if _LINKED.search(text):
        return "structured_note"
    if _CASH.search(text):
        return "cash"
    fund = bool(_FUND.search(text))
    # "KING CO WA": a county; "CLARK CNTY NEV LTD TAX": a limited tax.
    company = bool(_COMPANY.search(re.sub(r"\bCO (?=(?:AZ|IL|IN|KY|SC|WA|WASH|OPT)\b)|\bLTD TAX\b", "", text)))
    if not fund and (_TREASURY.search(text) or _DEBT.search(text)):
        return "bond"
    if not fund and not company:
        place = bool(_PLACE.search(text))
        purposes = len(set(_PURPOSE.findall(text)))
        if place or purposes >= 2 or (purposes and _SHORT_PLACE.search(text)):
            return "bond"
    if _PRIVATE.search(text) and not re.search(r"\b(?:CMN|COM|ETF|VANGUARD|DFA|ADMIRAL|INSTL)\b", text, re.I):
        return "private_fund"
    return None
