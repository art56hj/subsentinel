from decimal import Decimal
from schema import Repository,SubscriptionInput
from ingest import import_bank,import_browser,redact,secure_url
from connectors import _text_parts
import base64,json
def repo(tmp_path):return Repository("sqlite:///"+str(tmp_path/"test.db"))
def test_dedup(tmp_path):
    r=repo(tmp_path);a=SubscriptionInput(vendor="Spotify",plan_name="Premium",billing_cycle="monthly",amount=Decimal("10"),evidence_id="a")
    assert r.ingest([a])["added"]==1
    assert r.ingest([a])["skipped"]==1
    assert r.ingest([a.model_copy(update={"evidence_id":"b"})])["merged"]==1
    assert r.list()[0].evidence_count==2
def test_review_preserved(tmp_path):
    r=repo(tmp_path);a=SubscriptionInput(vendor="X",evidence_id="1")
    r.ingest([a]);r.review(r.list()[0].id,"canceled")
    r.ingest([a.model_copy(update={"evidence_id":"2","status":"active"})])
    assert r.list()[0].status=="canceled"
def test_csv_recurrence():
    assert import_bank("vendor,date,amount,currency\nDemo,2026-01-01,9.99,USD\nDemo,2026-02-01,9.99,USD")[0].status=="candidate"
def test_ignore_password_fields():
    row=import_browser(json.dumps([{"vendor":"Spotify","password":"not-stored","cancel_url":"https://evil.example"}]))[0]
    assert "password" not in row.model_dump() and row.cancel_url is None
def test_curated_link():assert secure_url("Netflix",None)=="https://www.netflix.com/account"
def test_redaction():assert "abcdef123" not in redact("token: abcdef123")
def test_gmail_plain_text():assert _text_parts({"mimeType":"text/plain","body":{"data":base64.urlsafe_b64encode(b"receipt").decode()}})==["receipt"]

def test_api(tmp_path,monkeypatch):
    monkeypatch.setenv("SUBSENTINEL_DB_URL","sqlite:///"+str(tmp_path/"api.db"))
    from fastapi.testclient import TestClient
    from backend import app
    c=TestClient(app)
    assert c.get("/demo").status_code==200
    assert c.post("/api/email",json={"kind":"gmail","consent":False}).status_code==400
    sample=[{"vendor":"Demo","plan_name":"Basic","billing_cycle":"monthly","amount":"9.99","status":"candidate"}]
    assert c.post("/api/import",json={"kind":"browser","content":json.dumps(sample)}).json()["added"]==1
    assert len(c.get("/api/subscriptions").json())==1
