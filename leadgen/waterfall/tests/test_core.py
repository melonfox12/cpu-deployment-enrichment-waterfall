"""Phase 1 checks on synthetic fixtures (made-up names, 555 numbers). Run: python tests/test_core.py"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.cache import Cache
from core.db import DB
from core.extract import extract_page, score_page
from core.normalize import business_norm, domain_norm, phone10, street_core, zip5

STAFF_CARD = """<html><body><div class="team"><div class="card"><h3>Jane Testperson</h3>
<p>Office Manager</p><p>Cell: (860) 555-0142</p><a href="mailto:jtestperson@examplepractice.test">email</a></div>
<div class="card"><h3>Dr. Bob Sample</h3><p>Dentist</p></div></div></body></html>"""
FOOTER = """<html><body><footer>Example Practice LLC, 12 Main Street, Suite 4, Hartford, CT 06103.
Phone: 860-555-0100 Fax: 860-555-0101 <a href="tel:+18605550100">call</a></footer></body></html>"""
JSONLD = """<html><head><script type="application/ld+json">{"@type":"Dentist","name":"Example Practice",
"telephone":"860-555-0100","employee":{"@type":"Person","name":"Sam Fixture","jobTitle":"Practice Manager",
"email":"mailto:sam@examplepractice.test"}}</script></head><body>hi</body></html>"""


def check(c, msg):
    print(("ok   " if c else "FAIL ") + msg)
    return c


def main():
    ok = True
    ok &= check(phone10("+1 (860) 555-0142") == "8605550142", "phone10")
    ok &= check(domain_norm("https://www.Foo.com/x") == "foo.com" and domain_norm("a@b.com") == "b.com", "domain_norm")
    ok &= check(business_norm("Smith Dental, LLC.") == "smith dental", "business_norm")
    ok &= check(street_core("12 Main Street, Suite 4") == "12 main st", "street_core")
    ok &= check(zip5("6103") == "06103", "zip5")
    r = extract_page(STAFF_CARD)
    vals = {(i["attr"], i["value"]) for i in r["items"]}
    ok &= check(("person_name", "Jane Testperson") in vals and ("person_title", "Office Manager") in vals, "staff card person+title")
    ok &= check(("phone", "8605550142") in vals and ("email", "jtestperson@examplepractice.test") in vals, "staff card phone+email")
    ph = [i for i in r["items"] if i["value"] == "8605550142"][0]
    ok &= check(ph["phone_hint"] == "mobile", "cell hint")
    ok &= check(len(r["links"]) >= 3, f"same_card links ({len(r['links'])})")
    r = extract_page(FOOTER)
    ph = {i["value"]: i["phone_hint"] for i in r["items"] if i["attr"] == "phone"}
    ok &= check(ph.get("8605550100") in ("office", "none") and ph.get("8605550101") == "fax", "footer phones + fax hint")
    r = extract_page(JSONLD)
    vals = {(i["attr"], i["value"]) for i in r["items"]}
    ok &= check(("person_name", "Sam Fixture") in vals and ("email", "sam@examplepractice.test") in vals, "json-ld person")
    s, hits, rej = score_page(FOOTER, [(1, "phone", "8605550100"), (2, "street", "12 main st")])
    ok &= check(s == 180 and not rej, "score_page phone+street")
    s, hits, rej = score_page("nothing relevant", [(1, "phone", "8605550100")])
    ok &= check(s == -50, "score_page none = -50")
    with tempfile.TemporaryDirectory() as t:
        db = DB(Path(t) / "t.db")
        sid = db.source_id("fixture")
        c = Cache(Path(t) / "c")
        k = c.key("fixture", "u")
        c.put(k, "body")
        ok &= check(c.get(k) == "body" and sid == 1, "cache + db")
        db.conn.close()
    print("ALL OK" if ok else "FAILURES")
    sys.exit(0 if ok else 1)


main()
