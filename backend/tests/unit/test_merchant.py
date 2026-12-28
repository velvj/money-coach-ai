"""extract_merchant() on sample descriptions (PRD MM4: 30 or more). All names and numbers are made up."""

import pytest

from app.modules.transactions.merchant import MAX_LENGTH, extract_merchant

SAMPLES = [
    # bank lines
    ("UPI/SWIGGY/4031XXXX/Payment", "SWIGGY"),  # the example in the PRD
    ("UPI/DR/403112345678/SWIGGY/YESB/swiggy@ybl/Payment", "SWIGGY"),
    ("UPI-SWIGGY-SWIGGY@YBL-YESB0000123-403112345678-PAYMENT", "SWIGGY"),
    ("UPI/403112345678/swiggy@ybl", "SWIGGY"),
    ("UPI/P2M/403112345678/Zomato Limited/Paid", "ZOMATO"),
    ("UPI/DR/12-11-2026/BIG BASKET/HDFC", "BIG BASKET"),
    ("NEFT-N123456789-ACME TECHNOLOGIES PVT LTD-SALARY", "ACME TECHNOLOGIES"),
    ("NEFT CR-HDFC0001234-ACME TECHNOLOGIES-NOV SALARY", "ACME TECHNOLOGIES"),
    ("NEFT-ACME CORP-SALARY-05/12/2026", "ACME"),  # the slashes of a date are not separators
    ("IMPS/P2A/403112345678/MR RAVI KUMAR/HDFC", "RAVI KUMAR"),
    ("POS 4123XXXXXXXX1234 AMAZON PAY INDIA PVT", "AMAZON PAY"),
    ("POS/DECATHLON CHENNAI/05DEC26", "DECATHLON CHENNAI"),
    ("BIL/ONL/000123456/AIRTEL", "AIRTEL"),
    ("ACH D- HDFC LTD-12345678", "HDFC"),
    ("TO TRANSFER-UPI/DR/403112345678/Uber India", "UBER INDIA"),
    ("ATM WDL 05/12/2026 14:32", ""),
    ("ATM/CASH WITHDRAWAL/4123XX1234", ""),
    ("UPI/403112345678/Payment", ""),
    # typed by hand
    ("Swiggy dinner", "SWIGGY"),
    ("  swiggy   LUNCH order ", "SWIGGY"),
    ("Refund from Swiggy", "SWIGGY"),
    ("Dinner", "DINNER"),
    ("Tea", "TEA"),
    ("Rent for December", "RENT"),
    ("Rent - 5 Dec", "RENT"),
    ("Rent 5Dec", "RENT"),
    ("Netflix.com monthly subscription", "NETFLIX"),
    ("GROWW SIP", "GROWW SIP"),
    ("Big Bazaar 2026-12-05", "BIG BAZAAR"),
    ("Paid to Lakshmi Stores, invoice #88121", "LAKSHMI STORES"),
    ("Lunch w/ Ravi", "RAVI"),
    ("Payment", ""),
    # names with signs, digits or other scripts
    ("Coca-Cola", "COCA COLA"),
    ("McDonald's", "MCDONALDS"),
    ("H&M Phoenix Mall", "H&M PHOENIX"),
    ("Tata 1mg order", "TATA 1MG"),
    ("A2B Restaurant", "A2B RESTAURANT"),
    ("Café Mocha", "CAFE MOCHA"),
    ("சரவணா ஸ்டோர்ஸ் 1200", "சரவணா ஸ்டோர்ஸ்"),
    ("किराना दुकान", "किराना दुकान"),
    # nothing there
    ("", ""),
    ("12345 / 05-12-2026 / ---", ""),
    ("🎉🎉", ""),
]


@pytest.mark.parametrize(("description", "key"), SAMPLES)
def test_extract_merchant(description: str, key: str) -> None:
    assert extract_merchant(description) == key


def test_there_are_enough_samples() -> None:
    assert len({description for description, _ in SAMPLES}) >= 30


@pytest.mark.parametrize("key", sorted({key for _, key in SAMPLES}))
def test_a_key_is_its_own_key(key: str) -> None:
    """Typing the shop's name exactly as the app shows it must match."""
    assert extract_merchant(key) == key


@pytest.mark.parametrize("text", ["a" * 500, "\ufdfa" * 500, "க்ஷ" * 160, "@" * 500, "1/" * 250])
def test_an_odd_description_never_gives_a_long_key(text: str) -> None:
    """The key is indexed: an index entry that is too big would make the INSERT fail (PRD BR-I5)."""
    assert len(extract_merchant(text)) <= MAX_LENGTH
