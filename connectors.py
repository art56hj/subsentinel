"""Read-only opt-in connectors. No mailbox credentials stored in SQLite."""
import os,base64,imaplib,ssl,email,asyncio
import httpx
from email import policy
GMAIL="https://gmail.googleapis.com/gmail/v1/users/me"
def _text_parts(payload):
    parts=[]
    if payload.get("mimeType")=="text/plain":
        data=payload.get("body",{}).get("data","")
        try:parts.append(base64.urlsafe_b64decode(data+"="*(-len(data)%4)).decode("utf-8","replace"))
        except ValueError:pass
    for p in payload.get("parts",[]):parts.extend(_text_parts(p))
    return parts
async def gmail_messages(limit=20,client=None):
    token=os.getenv("SUBSENTINEL_GMAIL_TOKEN")
    if not token:raise ValueError("Set a Gmail OAuth token with gmail.readonly scope.")
    async def fetch(c):
        headers={"Authorization":"Bearer "+token}
        result=await c.get(GMAIL+"/messages",params={"q":"newer_than:365d (receipt OR renewal OR subscription OR trial)","maxResults":min(limit,50)},headers=headers)
        result.raise_for_status();out=[]
        for item in result.json().get("messages",[])[:limit]:
            r=await c.get(GMAIL+"/messages/"+item["id"],params={"format":"full"},headers=headers);r.raise_for_status()
            d=r.json();p=d.get("payload",{});subject=next((h["value"] for h in p.get("headers",[]) if h["name"].lower()=="subject"),"")
            out.append((subject,"\n".join(_text_parts(p))[:12000],"gmail:"+item["id"]))
        return out
    if client is not None:return await fetch(client)
    async with httpx.AsyncClient(timeout=20) as c:return await fetch(c)
def _imap(limit):
    host=os.getenv("SUBSENTINEL_IMAP_HOST");user=os.getenv("SUBSENTINEL_IMAP_USER");password=os.getenv("SUBSENTINEL_IMAP_APP_PASSWORD")
    if not all((host,user,password)):raise ValueError("Set IMAP host, user and app password in environment.")
    out=[]
    with imaplib.IMAP4_SSL(host,ssl_context=ssl.create_default_context(),timeout=20) as c:
        c.login(user,password);status,_=c.select("INBOX",readonly=True)
        if status!="OK":raise ValueError("Cannot open inbox read-only")
        status,data=c.uid("search",None,"OR","SUBJECT","subscription","OR","SUBJECT","renewal","SUBJECT","receipt")
        if status!="OK":raise ValueError("IMAP search failed")
        for uid in data[0].split()[-min(limit,50):]:
            status,parts=c.uid("fetch",uid,"(BODY.PEEK[]<0.48000>)")
            if status!="OK":continue
            raw=next((p[1] for p in parts if isinstance(p,tuple)),b"")
            msg=email.message_from_bytes(raw,policy=policy.default)
            text=msg.get_body(preferencelist=("plain",)) if msg.is_multipart() else msg
            body=text.get_content() if text and text.get_content_type()=="text/plain" else ""
            out.append((str(msg.get("Subject","")),body[:12000],"imap:"+uid.decode()))
    return out
async def imap_messages(limit=20):return await asyncio.to_thread(_imap,limit)
