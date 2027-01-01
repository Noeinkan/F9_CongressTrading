"""The reader of the House's 2014-2020 filings, on lines as those PDFs print them."""
from src.parse_ptr_history import count_printed, printed_ticker, trades_in_pages

HEAD = "tranSactionS\niD owner asset transaction Date notification amount\ntype Date\n"
TAIL = "\ninitial Public offeringS\nnmlkj Yes nmlkji No\ncertification anD Signature\nDigitally Signed: A Member , 01/13/2014"


def test_a_sale_printed_in_small_letters_is_read():
    page = HEAD + "sP Hill International, Inc. (HIl) s 12/26/2013 12/30/2013 $15,001 - $50,000\nFIlINg sTATus: New" + TAIL
    [trade] = trades_in_pages([page])
    assert (trade["transaction_type"], trade["owner_code"], trade["printed_ticker"]) == ("S", "SP", "HIL")
    assert (trade["asset"], trade["amount_range"]) == ("Hill International, Inc. (HIl)", "$15,001 - $50,000")
    assert (trade["transaction_date"], trade["notification_date"]) == ("2013-12-26", "2013-12-30")
    assert trade["filing_status"] == "New"


def test_name_and_upper_amount_on_the_second_line():
    page = (HEAD + "JT Accenture plc Class A ordinary P 11/19/2019 12/06/2019 $15,001 - gfedc\nShares (ACN) [ST] $50,000\n"
            "FILINg STATUS: New\nSUBHoLDINg oF: Stocks, Bonds\nDESCRIPTIoN: 25 units\nof Accenture PLC\n"
            "Alphabet Inc. (goog) S (partial) 11/20/2019 12/06/2019 $1,001 - $15,000\nFILINg STATUS: Amended" + TAIL)
    first, second = trades_in_pages([page])
    assert (first["asset"], first["printed_ticker"]) == ("Accenture plc Class A ordinary Shares (ACN) [ST]", "ACN")
    assert first["amount_range"] == "$15,001 - $50,000"
    assert first["details"] == "SUBHoLDINg oF: Stocks, Bonds DESCRIPTIoN: 25 units of Accenture PLC"
    assert (second["transaction_type"], second["filing_status"]) == ("S (partial)", "Amended")


def test_an_open_ended_amount_on_the_second_line():
    page = HEAD + "SP Big Fund P 11/19/2019 12/06/2019 Spouse/DC Over gfedc\nLimited $1,000,000\nFILINg STATUS: New" + TAIL
    [trade] = trades_in_pages([page])
    assert (trade["asset"], trade["amount_range"]) == ("Big Fund Limited", "Spouse/DC Over $1,000,000")


def test_a_trade_split_by_a_page_and_equal_lines_are_all_kept():
    line = "Apple Inc. - Common P 01/02/2018 01/05/2018 $1,001 - $15,000"
    pages = [HEAD + line, "iD owner asset transaction Date notification amount\nStock (AAPL)\nFILINg STATUS: New\n" + line
             + "\nStock (AAPL)\nFILINg STATUS: New" + TAIL]
    assert [t["printed_ticker"] for t in trades_in_pages(pages)] == ["AAPL", "AAPL"]
    assert count_printed("\n".join(pages)) == 2


def test_symbol_in_brackets():
    assert printed_ticker("Dow Chemical Company (The) (DoW)") == "DOW"
    assert printed_ticker("Berkshire Hathaway (BRK.b)") == "BRK.B"
    assert printed_ticker("Campbell Court-Nob Hill - Real Estate") == ""


def test_the_newer_filings_print_half_labels_and_are_counted_too():
    assert count_printed("F\x00\x00 S\x00\x00: New\nS\x00 O\x00: LIVTR\nF\x00 S\x00: Amended") == 2
