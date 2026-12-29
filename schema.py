"""SQLite persistence and conservative entity merging."""
from __future__ import annotations
from datetime import date
from decimal import Decimal
from typing import Optional
import hashlib,re
from pydantic import BaseModel,Field,field_validator
from sqlmodel import SQLModel,Field as DBField,Session,create_engine,select

def norm(s:str)->str: return re.sub(r"[^a-z0-9]+","",s.lower())
class SubscriptionInput(BaseModel):
    vendor:str=Field(min_length=1,max_length=100)
    plan_name:str=Field(default="Unknown",max_length=100)
    billing_cycle:str="unknown"
    amount:Decimal|None=None
    currency:str="USD"
    next_renewal_date:date|None=None
    trial_end_date:date|None=None
    status:str="candidate"
    confidence_score:float=Field(default=.5,ge=0,le=1)
    cancel_url:str|None=None
    source:str="manual"
    evidence_id:str=""
    @field_validator("billing_cycle")
    @classmethod
    def cycle(cls,x):
        if x not in ("monthly","annual","weekly","unknown"): raise ValueError("Unsupported billing cycle")
        return x
    @field_validator("status")
    @classmethod
    def status_check(cls,x):
        if x not in ("candidate","active","trial","canceled"): raise ValueError("Unsupported status")
        return x
    @field_validator("currency")
    @classmethod
    def currency_check(cls,x):
        if not re.fullmatch(r"[A-Za-z]{3}",x): raise ValueError("Expected ISO currency code")
        return x.upper()
    @field_validator("amount")
    @classmethod
    def amount_check(cls,x):
        if x is not None and (not x.is_finite() or x<0 or x>Decimal("1000000")): raise ValueError("Invalid amount")
        return x

class Subscription(SQLModel,table=True):
    id:Optional[int]=DBField(default=None,primary_key=True)
    vendor:str
    plan_name:str
    billing_cycle:str
    amount_cents:Optional[int]=None
    currency:str
    next_renewal_date:Optional[date]=None
    trial_end_date:Optional[date]=None
    status:str
    confidence_score:float
    cancel_url:Optional[str]=None
    entity_key:str=DBField(index=True,unique=True)
    evidence_count:int=1
class Evidence(SQLModel,table=True):
    id:Optional[int]=DBField(default=None,primary_key=True)
    fingerprint:str=DBField(index=True,unique=True)
    subscription_id:int=DBField(foreign_key="subscription.id")
    source:str
def key(item:SubscriptionInput)->str:
    # Distinct confirmed plans/cycles/currencies remain distinct; unknown plans also key on amount.
    amount=str(item.amount.quantize(Decimal(".01"))) if item.amount is not None and norm(item.plan_name)=="unknown" else ""
    return "|".join((norm(item.vendor),norm(item.plan_name),item.billing_cycle,item.currency,amount))
def fingerprint(item:SubscriptionInput)->str:
    return hashlib.sha256((item.source+"|"+(item.evidence_id or item.model_dump_json())).encode()).hexdigest()
class Repository:
    def __init__(self,url="sqlite:///subsentinel.db"):
        self.engine=create_engine(url,connect_args={"check_same_thread":False})
        SQLModel.metadata.create_all(self.engine)
    def ingest(self,items:list[SubscriptionInput]):
        added=merged=skipped=0
        with Session(self.engine) as s:
            for item in items:
                fp=fingerprint(item)
                if s.exec(select(Evidence).where(Evidence.fingerprint==fp)).first(): skipped+=1;continue
                k=key(item); row=s.exec(select(Subscription).where(Subscription.entity_key==k)).first()
                values=item.model_dump(exclude={"source","evidence_id","amount"})
                cents=int(item.amount*100) if item.amount is not None else None
                if row is None:
                    row=Subscription(**values,amount_cents=cents,entity_key=k)
                    s.add(row);s.flush();added+=1
                else:
                    row.evidence_count+=1;merged+=1
                    # Preserve explicit review status and retain the best available data.
                    if item.confidence_score>=row.confidence_score:
                        for field in ("next_renewal_date","trial_end_date","cancel_url"):
                            if values.get(field) is not None:setattr(row,field,values[field])
                        if cents is not None:row.amount_cents=cents
                        row.confidence_score=item.confidence_score
                s.add(Evidence(fingerprint=fp,subscription_id=row.id,source=item.source));s.commit()
        return {"added":added,"merged":merged,"skipped":skipped}
    def list(self):
        with Session(self.engine) as s:return s.exec(select(Subscription)).all()
    def review(self,ident:int,status:str):
        if status not in ("active","trial","canceled","candidate"):raise ValueError("Invalid status")
        with Session(self.engine) as s:
            row=s.get(Subscription,ident)
            if row is None:raise KeyError("Unknown subscription")
            row.status=status;s.add(row);s.commit();s.refresh(row);return row
