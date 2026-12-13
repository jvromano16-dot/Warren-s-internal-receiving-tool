import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]
os.environ["OPENROUTER_API_KEY"] = "sk-test"
from unittest import mock
import streamlit as st
from streamlit.testing.v1 import AppTest
from test_receiving import sample_order

class FakeUpload:
    name = "usfoods_order.pdf"; size = 1234
    def getvalue(self): return b"%PDF-1.4 fake"

order = sample_order(5, vendor_order_number="12345", expected_units=99)  # mismatch to trigger warning
with mock.patch.object(st, "file_uploader", return_value=FakeUpload()), \
     mock.patch("receiving.extract_order", return_value=(order, {"model_used": "x"})), \
     mock.patch("receiving.extract.extract_order", return_value=(order, {"model_used": "x"})):
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    at.button[0].click().run()   # "Read order"
    assert not at.exception, at.exception
    print("text inputs:", [t.value for t in at.text_input])
    print("warnings:", [w.value[:80] for w in at.warning])
    print("errors:", [e.value for e in at.error])
    at.number_input[0].set_value(10.0).run()   # fix expected units
    print("after fix success:", [s.value for s in at.success], "warnings:", len(at.warning))
    print("buttons:", [b.label for b in at.button])
