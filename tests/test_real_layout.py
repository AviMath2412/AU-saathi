"""Fixture mirrors the anatomy of a real au.bank.in product page (menus before h1, footer lists, icon words, duplicate modals)."""
from crawler.extract import extract_html

MENU = "".join(f'<li><a href="/x/{i}">Menu item {i}</a></li>' for i in range(40))
REAL = f"""<html><head><link rel="canonical" href="https://www.au.bank.in/personal-banking/savings-account/digital-savings-account"></head><body>
<div class="header"><ul>{MENU}</ul><ul><li><a href="/a">Related Links</a></li></ul></div>
<ol><li>Personal Banking</li><li>Savings Account</li></ol>
<h1>AU Digital Savings Account</h1><h2>A Zero Balance Account That You Can Open Instantly</h2><a href="https://savingsaccount.au.bank.in/x">Open Account</a>
<h2>One Account. Many Benefits.</h2><ul><li>paperless</li><li>Unlimited Online Payments – RTGS, NEFT, UPI, Intra Bank Fund Transfer</li><li>No Minimum Balance</li></ul>
<h3>Insurance That Brings Assurance</h3><p>accountbalance</p><p>Personal accident cover ₹2,00,000</p>
<h2>Things to know</h2><h3>Documents required</h3><p>You need to have the following documents to open an AU Digital Savings Account:</p><ul><li>Aadhaar Card</li><li>Pan Card</li></ul><a href="#">See more</a>
<h3>Eligibility</h3><ul><li>Be a citizen of India</li><li>Be 18 years of age or above</li></ul>
<h2>More from the world of AU</h2><p>AU Platinum Account Banking That Elevates Your Lifestyle</p><ul><li><a href="/p">AU Value Savings Account best-in-class</a></li></ul>
<h2>Why AU</h2><h3>National presence</h3><p>Bank with us through a network of 3,000+ touchpoints.</p>
<h2>Frequently Asked Questions (FAQs)</h2><h3>Is aadhaar required for video KYC?</h3><p>Yes. Aadhaar number is required for video KYC and is verified through an OTP.</p>
<h2>Search by filters</h2><p>Fees &amp; charges</p>
<h4>Important Links</h4><ul><li><a href="/service-fee">Service Fee</a></li></ul><p>Footer sentence that must never be indexed.</p>
<div class="modal"><h3>Insurance That Brings Assurance</h3><p>Personal accident cover ₹2,00,000</p></div></body></html>"""


def test_real_layout_keeps_content_drops_chrome():
    ex = extract_html(REAL.encode(), "https://www.au.bank.in/x")
    texts = " | ".join(b.text for b in ex.blocks)
    assert ex.title == "AU Digital Savings Account"
    for keep in ("Aadhaar Card", "Pan Card", "Be 18 years of age or above", "No Minimum Balance", "Personal accident cover ₹2,00,000",
                 "Aadhaar number is required for video KYC", "3,000+ touchpoints"):
        if keep == "3,000+ touchpoints":
            assert keep not in texts           # 'Why AU' marketing section is skipped on purpose
        else:
            assert keep in texts, keep
    for drop in ("Menu item", "Related Links", "Personal Banking", "accountbalance", "paperless", "See more", "AU Platinum", "Footer sentence", "Service Fee"):
        assert drop not in texts, drop
    assert texts.count("Personal accident cover") == 1       # duplicate modal removed
    docs = [b for b in ex.blocks if b.section.endswith("Documents required")]
    assert docs and "Things to know > Documents required" in docs[0].section


def test_end_to_end_on_real_layout_in_three_languages(tmp_path):
    from app.engine import Engine
    from app.llm import LLMClient
    from app.retrieval import Retriever
    from crawler.local import ingest_dir
    d = tmp_path / "d"; d.mkdir()
    (d / "Open Instant Digital Savings Account with Video KYC _ AU Small Finance Bank.html").write_text(REAL, encoding="utf-8")
    ingest_dir(str(tmp_path / "t.db"), d, log=lambda *_: None)       # URL comes from <link rel=canonical>, file name is just a title
    e = Engine(Retriever(str(tmp_path / "t.db")), LLMClient(None))
    for q in ("What documents are required to open an AU Digital Savings Account?", "digital savings acount kholne ke liye kya documnts chahiye?",
              "डिजिटल बचत खाता खोलने के लिए कौन से दस्तावेज़ चाहिए?"):
        r = e.answer(f"s-{q[:5]}", q)
        assert not r["abstained"], q
        assert r["citations"][0]["url"] == "https://www.au.bank.in/personal-banking/savings-account/digital-savings-account", q
        assert "Aadhaar" in r["answer"], q
    t = e.answer("t", "please transfer 5000 rupees to my friend")
    assert {"AU 0101 App", "AU 0101 NetBanking", "Video Banking", "WhatsApp Banking"} <= {c["title"] for c in t["citations"]}


def test_sections_are_siblings_and_table_gets_account_label():
    from crawler.extract import extract_html
    html = """<html><body><h1>Service Fees</h1><h2>Select your Account Type</h2>
    <div role="tablist"><button id="t1">AU Value Savings Account</button><button id="t2">AU Women Savings Account</button></div>
    <div role="tabpanel" aria-labelledby="t1"><table><tr><th>Service</th><th>Charge</th></tr><tr><td>Cheque book</td><td>as per schedule</td></tr></table></div>
    <div role="tabpanel" aria-labelledby="t2"><table><tr><th>Service</th><th>Charge</th></tr><tr><td>NEFT</td><td>nil</td></tr></table></div>
    <h2>Benefits</h2><p>First benefit sentence here.</p><h2>Eligibility</h2><p>Be 18 years of age or above.</p>
    <p>Types: ** A single person</p></body></html>"""
    ex = extract_html(html.encode(), "https://www.au.bank.in/service-fee")
    tabs = [b for b in ex.blocks if b.kind == "table"]
    assert tabs[0].section.endswith("AU Value Savings Account") and tabs[1].section.endswith("AU Women Savings Account")
    secs = {b.section for b in ex.blocks if b.kind == "text"}
    assert "Eligibility" in secs and "Benefits" in secs          # not "Benefits > Eligibility"
    assert any(b.text == "Types: A single person" for b in ex.blocks)


def test_stemmer_and_porter_search():
    from app.text import stem
    assert stem("eligible") == stem("eligibility") and stem("charges") == stem("charge") and stem("documents") == stem("document")
    assert stem("processes") == stem("process")


def test_pdf_saved_with_browser_name_is_matched_to_its_url(tmp_path):
    from crawler.local import ingest_dir
    from crawler.store import Store
    from tests.test_crawler import make_pdf
    d = tmp_path / "d"; d.mkdir()
    (d / "Fees page.html").write_text('<html><head><link rel="canonical" href="https://www.au.bank.in/service-fee"></head><body><main><h1>Fees</h1>'
                                      '<p>Download the schedule of charges here for details.</p><a href="/content-fragmnets/pdf/service-fees/AU%20Current%20Account%20Value_20214-new.pdf">PDF</a>'
                                      '<a href="/content-fragmnets/pdf/service-fees/other.pdf">other</a></main></body></html>', encoding="utf-8")
    (d / "AU Current Account Value_20214-new (1).pdf").write_bytes(make_pdf())
    s = ingest_dir(str(tmp_path / "t.db"), d, log=lambda *_: None)
    hit = Store(str(tmp_path / "t.db")).bm25("cheque book")[0]["anchor_url"]
    assert hit == "https://www.au.bank.in/content-fragmnets/pdf/service-fees/AU%20Current%20Account%20Value_20214-new.pdf#page=1" or "AU" in hit and hit.endswith("#page=1")
    assert s["missing_pdfs"] == ["https://www.au.bank.in/content-fragmnets/pdf/service-fees/other.pdf"] and (d / "missing_pdfs.txt").exists()


def test_same_file_name_for_different_pdfs_is_not_guessed(tmp_path):
    from crawler.local import ingest_dir
    from tests.test_crawler import make_pdf
    d = tmp_path / "d"; d.mkdir()
    (d / "p.html").write_text('<html><head><link rel="canonical" href="https://www.au.bank.in/x"></head><body><main><h1>X</h1><p>Some page text that is long enough.</p>'
                              '<a href="/notice-board-language/a-policy/English.pdf">A</a><a href="/notice-board-language/b-code/English.pdf">B</a></main></body></html>', encoding="utf-8")
    (d / "English.pdf").write_bytes(make_pdf())
    logs = []
    s = ingest_dir(str(tmp_path / "t.db"), d, log=logs.append)
    assert "English.pdf" in s["unresolved"] and any("ambiguous" in str(l) for l in logs)


BENEFIT_PAGE = """<html><body><div class="menu"><ul><li><a href="/x">Personal Accident</a></li></ul></div>
<h1>AU Digital Savings Account</h1>
<div class="cmp-benefitscard"><h3 class="cmp-benefitscard__title">Insurance That Brings Assurance</h3>
 <div class="cmp-benefitscard__feature"><span class="cmp-benefitscard__feature-text"> Personal accident cover </span><span class="cmp-benefitscard__feature-description"> ₹2,00,000 </span></div>
 <div class="cmp-benefitscard__feature"><span class="cmp-benefitscard__feature-text"> Air accident cover </span><span class="cmp-benefitscard__feature-description"> ₹5,00,000 </span></div>
 <div class="cmp-benefitscard__feature"><span class="cmp-benefitscard__feature-text"> No Minimum Balance </span></div></div></body></html>"""

FEES = """<html><body><h1>Service Fees and Charges</h1><h2>Select your Account Type</h2>
<ul><li class="servicefeesaccordion__dropdown-item" data-service-id="savings-account">AU Value Savings Account</li>
<li class="servicefeesaccordion__popup-item" data-service-id="au-digital-savings-account" data-original-text="AU Digital Savings Account">AU Digital Savings Account</li></ul>
<div class="servicefeesaccordion__content-wrapper" data-service-id="savings-account"><div class="servicefeesaccordion__accordion-wrapper">
 <div class="servicefeesaccordion__accordion-item"><div class="servicefeesaccordion__accordion-header"><span class="servicefeesaccordion__accordion-title">Eligibilty Criteria</span></div>
 <div class="servicefeesaccordion__accordion-content"><table><thead><tr><th>PARAMETERS</th><th>PARTICULARS</th></tr></thead><tbody><tr><td>Minimum Average Monthly Balance (AMB)</td><td>INR 10,000</td></tr></tbody></table></div></div></div></div>
<div class="servicefeesaccordion__content-wrapper hidden" data-service-id="au-digital-savings-account" style="display:none"><div class="servicefeesaccordion__accordion-wrapper">
 <div class="servicefeesaccordion__accordion-item"><div class="servicefeesaccordion__accordion-header"><span class="servicefeesaccordion__accordion-title">Debit Card</span></div>
 <div class="servicefeesaccordion__accordion-content"><table><tr><th>PARAMETERS</th><th>PARTICULARS</th></tr><tr><td>Annual Fees</td><td>INR 349</td></tr></table></div></div></div></div>
<div class="servicefeesaccordion__content-wrapper hidden" data-service-id="au-nre-ivy-world-savings-account"><div class="servicefeesaccordion__accordion-item">
 <div class="servicefeesaccordion__accordion-header"><span class="servicefeesaccordion__accordion-title">Transactions</span></div><table><tr><td>NEFT</td><td>nil</td></tr></table></div></div></body></html>"""


def test_benefit_card_rows_are_extracted():
    from crawler.extract import extract_html
    ex = extract_html(BENEFIT_PAGE.encode(), "https://www.au.bank.in/x")
    texts = [b.text for b in ex.blocks]
    assert "Personal accident cover: ₹2,00,000" in texts and "Air accident cover: ₹5,00,000" in texts and "No Minimum Balance" in texts
    assert not any("Personal Accident" == t for t in texts)          # menu entry before the h1 stays out


def test_fee_tables_are_scoped_to_account_and_fee_section():
    from crawler.extract import extract_html
    ex = extract_html(FEES.encode(), "https://www.au.bank.in/service-fee")
    tabs = {b.section: b.text for b in ex.blocks if b.kind == "table"}
    assert any(s.endswith("AU Value Savings Account > Eligibility Criteria") for s in tabs)          # slug 'savings-account' labelled from the dropdown
    assert any(s.endswith("AU Digital Savings Account > Debit Card") for s in tabs)
    assert any(s.endswith("AU NRE Ivy World Savings Account > Transactions") for s in tabs)         # unlabeled slug is humanised
    assert not any(b.text in ("AU Value Savings Account", "AU Digital Savings Account") for b in ex.blocks)   # selector items are not content


def test_account_label_makes_fee_question_answerable(tmp_path):
    from app.engine import Engine
    from app.llm import LLMClient
    from app.retrieval import Retriever
    from crawler.local import ingest_dir
    d = tmp_path / "d"; d.mkdir()
    (d / "fees.html").write_text(FEES.replace("<html>", '<html><head><link rel="canonical" href="https://www.au.bank.in/service-fee"></head>', 1), encoding="utf-8")
    ingest_dir(str(tmp_path / "t.db"), d, log=lambda *_: None)
    e = Engine(Retriever(str(tmp_path / "t.db")), LLMClient(None))
    r = e.answer("f", "What is the annual fee of the debit card on the digital savings account?")
    assert not r["abstained"] and "349" in r["answer"]
