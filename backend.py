from datetime import date,timedelta
from decimal import Decimal
import os,json
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field
from schema import Repository,SubscriptionInput
from ingest import import_bank,import_browser,clean,extract_email,PLAYBOOKS
from connectors import gmail_messages,imap_messages
app=FastAPI(title="SubSentinel",version="1.0")
repo=Repository(os.getenv("SUBSENTINEL_DB_URL","sqlite:///subsentinel.db"))
class ImportRequest(BaseModel):
    kind:str;content:str=Field(max_length=500000)
class EmailRequest(BaseModel):
    kind:str;consent:bool=False;limit:int=Field(default=10,ge=1,le=30)
class Review(BaseModel):
    status:str;confirmed:bool=False
@app.get("/api/subscriptions")
def list_subscriptions():return repo.list()
@app.get("/api/playbooks")
def playbooks():return [{"vendor":k,"url":v[0],"instructions":v[1]} for k,v in PLAYBOOKS.items()]
@app.post("/api/import")
def ingest(req:ImportRequest):
    try:return repo.ingest(import_browser(req.content) if req.kind=="browser" else import_bank(req.content) if req.kind=="bank" else [clean(SubscriptionInput.model_validate_json(req.content))] if req.kind=="manual" else (_ for _ in ()).throw(ValueError("Unsupported import")))
    except (ValueError,KeyError,ArithmeticError) as e:raise HTTPException(400,detail="Invalid import. Check documented format.") from e
@app.post("/api/email")
async def ingest_mail(req:EmailRequest):
    if not req.consent:raise HTTPException(400,detail="Explicit consent to read relevant email is required.")
    try:
        if req.kind not in ("gmail","imap"):raise ValueError()
        rows=await (gmail_messages(req.limit) if req.kind=="gmail" else imap_messages(req.limit))
        candidates=[]
        for subject,body,ident in rows:
            item=await extract_email(subject,body,ident)
            if item:candidates.append(item)
        return repo.ingest(candidates)
    except Exception as e:raise HTTPException(502,detail="Connector or local extraction unavailable; check configuration. No raw email was stored.") from e
@app.post("/api/subscriptions/{ident}/review")
def review(ident:int,req:Review):
    if not req.confirmed:raise HTTPException(400,detail="Review confirmation required. Cancellation status is user-reported, not provider verified.")
    try:return repo.review(ident,req.status)
    except (ValueError,KeyError) as e:raise HTTPException(400,detail=str(e)) from e
@app.get("/demo")
def demo():
    return [{"vendor":"Netflix","plan_name":"Demo Standard","billing_cycle":"monthly","amount":"15.49","currency":"USD","status":"active","confidence_score":.95,"next_renewal_date":str(date.today()+timedelta(days=12))},{"vendor":"Spotify","plan_name":"Demo Trial","billing_cycle":"monthly","amount":"10.99","currency":"USD","status":"trial","confidence_score":.9,"trial_end_date":str(date.today()+timedelta(days=5))},{"vendor":"Adobe","plan_name":"Demo Plan","billing_cycle":"annual","amount":"120","currency":"USD","status":"canceled","confidence_score":.85}]
@app.get("/api/kpis")
def kpis():
    result={}
    for row in repo.list():
        if row.amount_cents is None or row.billing_cycle=="unknown" or row.status not in ("active","trial","canceled"):continue
        amount=row.amount_cents/100*({"monthly":1,"annual":1/12,"weekly":52/12}[row.billing_cycle])
        totals=result.setdefault(row.currency,{"active_monthly":0,"trial_monthly":0,"canceled_monthly":0})
        totals[{"active":"active_monthly","trial":"trial_monthly","canceled":"canceled_monthly"}[row.status]]+=amount
    return {k:{a:round(b,2) for a,b in v.items()} for k,v in result.items()}
