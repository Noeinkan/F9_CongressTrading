"""Securities whose broker spelling no rule can undo: each line was looked up by hand.

Checked on 1 Jan 2027 against the name Yahoo gives the symbol; companies since taken over (Infinera,
WestRock, Beacon Roofing...) keep the symbol they traded under. Add one only after the same check.
"""
from __future__ import annotations

import re

# Broker name -> ticker, compared through ``broker_names.loose_key``.
BROKER_ALIASES: dict[str, str] = {
    "3M": "MMM", "3I GROUP ADR": "TGOPY", "AMERISOURCEBERGEN": "COR", "APPLIED INDLTECHNOLOGIES": "AIT",
    "APPLIED INDUSTRIAL TECHNOLOGIES": "AIT", "ARCADIUM LITHIUM": "ALTM", "ARM HOLDINGS": "ARM",
    "ATKORE": "ATKR", "AVANTOR FUNDING": "AVTR", "AXA UAP AMERICAN DEPOSITARY SHARES": "AXAHY",
    "BAYER": "BAYRY", "BEACON ROOFING SUPPLY": "BECN", "BEACON ROOFINGSUPPLY": "BECN",
    "BLACKROCK FUNDING": "BLK", "BLACKSTONE GROUP": "BX", "CAP GEMINI": "CGEMY", "CERIDIAN HCM HOLDING": "DAY",
    "CHARLES RIVER LABORATORIES INT": "CRL", "CHUBB": "CB", "CIGNA": "CI",
    "COCA-COLA EUROPEAN PARTNERS PL": "CCEP", "COGNIZANT TECHNOLOGY SOLUTIONS": "CTSH", "COMERICA": "CMA",
    "CROWN CASTLE INTL": "CCI", "DISNEY WALT": "DIS", "DOLLAR TREE STORES": "DLTR",
    "EQUITY RESIDENTIAL": "EQR", "EXPEDITORS INTERNATIONAL OF WA": "EXPD",
    "FORTUNE BRANDS HOME & SECURITY": "FBIN", "GALLAGHER ARTHUR J": "AJG", "HANESBRANDS": "HBI",
    "HEALTHPEAK OP": "DOC", "IBERDROLA SOCIEDAD ANONIMA": "IBDRY", "INDUSTRIA DE DISENO TEXTIL": "IDEXY",
    "INFINERA": "INFN", "INFOSYS LTD SPON ADR EACH REP 1 ORD SHS": "INFY", "INTERPUBLIC GROUP": "IPG",
    "INTERPUBLIC GROUPCOS": "IPG", "INTLFLAVORS & FRAGRANCE": "IFF", "JACK HENRY & ASSOC": "JKHY",
    "KINSALE CAP GROUP": "KNSL", "LABORATORY CORPORATION OF AMER": "LH", "LAM RESH": "LRCX",
    "LENNAR CORP-A": "LEN", "LIVENT": "LTHM", "LONDON STOCK EXCHG": "LSEGY", "LONDON STOCK EX GRP": "LSEGY",
    "LVMH MOET HENNESSY LOUIS VUITTON ADR": "LVMUY", "MARSH & MCLENNAN": "MRSH", "MCDONALD SCORP": "MCD",
    "NASPERS": "NPSNY", "NOVO NORDISK A SADR": "NVO", "ORACLE": "ORCL", "PARAMOUNT GLOBAL CLASS B": "PARA",
    "PT BANK CENTRAL ASIA TBK": "PBCRY", "PT BANK CENTRALASIA TBK": "PBCRY", "RIO TINTO": "RIO",
    "ROBERT HALF INTERNATIONAL": "RHI",
    "ROYAL CARIBBEAN GROUP": "RCL", "SCHEIN HENRY": "HSIC", "SEMPRA ENERGY": "SRE",
    "SIEMENS AKTIENGESELLSCHAFT SPONSORED ADR": "SIEGY", "SIEMENS ENERGY AG SPON ADS": "SMNEY",
    "TAIWAN SEMICONDUCTOR": "TSM", "TAIWAN SEMICONDUCTOR MFG ADS LTD ADS 1ADS EQUALS 5ORDS": "TSM",
    "TAKE-TWO INTERACTIVE": "TTWO", "THE BANK OF NY MELLON": "BNY", "TOPGOLF CALLAWAY BRANDS": "CALY",
    "TRITON INTERNATIONAL LTD ORDINARY SHARES": "TRTN", "UNIVERSAL HEALTH SVC": "UHS", "WESTROCK": "WRK",
    "ZIONS BANCORP": "ZION",
}

# Funds: what the name must say, the share class included when it decides the symbol.
_FUNDS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.I), ticker)
    for pattern, ticker in (
        (r"^VANGUARD.*TOTAL ST(?:OC)?K\s?(?:MARKET|MKT) ETF", "VTI"),
        (r"^VANGUARD INDEX F[A-Z]*\s?S&P [5S][0OSD]{2}\s?ETF", "VOO"),
        (r"^VANGUARD SPEC[A-Z]+ F[A-Z]+ DIV APPF? ETF", "VIG"),
        (r"^VANGUARD (?:MUNI? (?:BD|BOND) )?(?:FDS\s?)?TAX[- ]EXEMPT (?:BD|BOND)(?: INDEX\s?FD)?(?: ETF)?$", "VTEB"),
        (r"^VANGUARD MUNI BD TAX-EXEMPT ETF$", "VTEB"),
        (r"^VANGUARD TOTAL STOCK MARKET INDEX (?:FUND |FD )?ADM", "VTSAX"),
        (r"^VANGUARD TOTAL STOCK MARKET (?:INDEX )?(?:FUND )?INST(?:L|ITUTIONAL)(?: SHARES)?$", "VITSX"),
        (r"^VANGUARD LONG[- ]TERM\s?TAX[- ]EXEMPT FUND\s?ADMIRAL", "VWLUX"),
        (r"^DFA EMERGING MARKETS CORE EQUITY (?:2 )?PORTFOLI?O INST", "DFCEX"),
        (r"^DFA INTERNATIONAL CORE EQUITY (?:2 )?PORTFOLI?O INST", "DFIEX"),
        (r"^HARDING LOEVNER INTERNATIONAL EQ(?:UITY PORTFOLIO)? INST", "HLMIX"),
        (r"^DIMENSIONAL ETF TRUST INTERNATIONAL CORE EQUITY 2 ETF", "DFIC"),
        (r"^DIMENSIONAL ETF TR US SM CAP ETF", "DFAS"),
        (r"^NORTHERN INTERMED(?:IATE)? TAX[- ]EXEMPT (?:BOND )?FUND", "NOITX"),
        (r"^NORTHERN TAX[- ]ADVGT ULTRA[- ]SHRT,?\s?FIXED INC", "NTAUX"),
        (r"^ISHARES (?:TR )?[0O]-3 (?:MNTH|MONTH) TREAS", "SGOV"),
        (r"^ISHARES MSCI AUSTRA[LU]", "EWA"),
        (r"^ISHARES,? INC\.?\s?MSCI JAPAN ETF", "EWJ"),
        (r"^ISHARES RUSSELL 1[0O]{3} VALUE", "IWD"),
        (r"^ISHARES PREFERRED & INCOME SECURITIES ETF", "PFF"),
        (r"^SCHWAB SHORT TERM U ?S TREASURY ETF", "SCHO"),
        (r"^STATE STREET SPDR S&P [5S][0O]{2} ETF", "SPY"),
        (r"^POWERSHARES\s?QQQ", "QQQ"),
        (r"^EAGLE CAP SELECT EQUITY ETF", "EAGL"),
    )
)

# A fund family first, its symbol last: "SPDR Ser Tr S&P 400 Mid Cap Gwth-MDYG". Listed one by one
# because a misread letter makes another symbol ("IE I", "ISGB").
_FAMILY = re.compile(
    r"^[I!]?(?:SPDR|S?SPIDER|I?SHARES|VANGUARD|INVESCO|PROSHARES|VANECK|SELECT SECTOR|WORLD GOLD|GLOBAL ?X|"
    r"PACER|PIMCO|BONDBLOXX|AMERICAN CENTY|FRANKLIN|ETF MANAGERS)", re.I
)
_FUND_SYMBOLS = frozenset(
    "SPYG SPYV SPMB SPTI SPSM SPMD SPDW SDY XAR XME MDYG MDYV SLYG SLYV SPHY IEUR IEI TLH HYBB IGSB SHY ITA "
    "SHLD URA CALF XONE XMHQ XSHQ PDBC AVDV FLJP VPL VCLT ZROZ PICK REGL GDX GLDM XLI XLE XLP HACK FXF SPY".split()
)
_LAST_WORD = re.compile(r"[\s(-]([A-Z]{3,4})\)?$")

# Preferred shares listed on an exchange, printed without a symbol: company and series.
_PREFERRED_SERIES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.I), ticker)
    for pattern, ticker in (
        (r"^MORGAN STANLEY PFD .*SERIES E\b", "MS-PE"),
        (r"^MORGAN STANLEY PFD .*SERIES F\b", "MS-PF"),
        (r"^MORGAN STANLEY PFD .*SERIES P\b", "MS-PP"),
        (r"^MORGAN STANLEY PFD .*6\.38%.*SERIES [I1]\b", "MS-PI"),
        (r"^AT&T INC\.? PFD .*SERIES A\b", "T-PA"),
        (r"^SYNCHRONY FINANCIAL PFD .*SERIES A\b", "SYF-PA"),
        (r"^SYNCHRONY FINANCIAL PFD .*SERIES B\b", "SYF-PB"),
        (r"^M&T BANK CORPORATION PFD .*SERIES K\b", "MTB-PK"),
        (r"^ALLSTATE CORPORATION \(THE\) PFD .*SERIES J\b", "ALL-PJ"),
        (r"^APOLLO GLOBAL MANAGEMENT.* PFD 7\.625", "APOS"),
        (r"^KKR & CO\W?\s?INC\.? PFD 6\.875", "KKRT"),
        (r"^US BANCORP PREFERRED SERIES K\b", "USB-PP"),
        (r"^J\.?P\.? ?MORGAN CHASE & CO .*PREFERRED SERIES GG\b", "JPM-PJ"),
        (r"^DUKE ENERGY C\w* 5\.75% PFD SER A\b", "DUK-PA"),
        (r"^KEYCORP .*PFD H\b", "KEY-PL"),
    )
)


def listed_preferred(asset: str) -> str | None:
    """``MORGAN STANLEY PFD USD1.7813 (7.13%) SERIES E`` -> ``MS-PE``."""
    return next((ticker for pattern, ticker in _PREFERRED_SERIES if pattern.search(asset or "")), None)


def known_fund(asset: str) -> str | None:
    """The fund a broker line names, by its own symbol or by its full name."""
    text = " ".join((asset or "").split())
    last = _LAST_WORD.search(text)
    if last and last.group(1) in _FUND_SYMBOLS and _FAMILY.search(text):
        return last.group(1)
    return next((ticker for pattern, ticker in _FUNDS if pattern.search(text)), None)
