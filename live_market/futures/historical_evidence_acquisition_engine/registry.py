"""Local evidence store. Approval is human attestation, not automatic authentication."""
import json, hashlib, urllib.request
from urllib.parse import urlparse
from pathlib import Path
from datetime import datetime, timezone
from ..historical_evidence_certification_engine_v2.registry import utc, ROOT

def sha(b): return hashlib.sha256(b).hexdigest()
def official(url):
    u=urlparse(url); return u.scheme=='https' and u.hostname in ('www.cmegroup.com','cmegroup.com','databento.com','www.databento.com') and not u.username and not u.password
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not official(newurl): raise ValueError('unapproved redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def acquire(folder):
    folder.mkdir(parents=True,exist_ok=True); results=[]
    for r in json.loads((ROOT/'sources.json').read_text()):
        try:
            if not official(r['url']): raise ValueError('source URL')
            with urllib.request.build_opener(Redirect()).open(urllib.request.Request(r['url'],headers={'User-Agent':'TradingEdge evidence research'}),timeout=30) as f:
                b=f.read(30_000_001); url=f.geturl(); mime=f.headers.get_content_type()
            if not b or len(b)>30_000_000 or not official(url): raise ValueError('invalid response')
            if mime not in ('application/pdf','text/html','text/plain'): raise ValueError('unsupported content')
            h=sha(b); (folder/h).write_bytes(b)
            results.append(dict(id=r['id'],url=url,requested_url=r['url'],sha256=h,mime=mime,retrieved_at=datetime.now(timezone.utc).isoformat(),status='CANDIDATE'))
        except Exception as e: results.append(dict(id=r['id'],status='FAILED',error=str(e)))
    (folder/'acquisition.json').write_text(json.dumps(results,indent=2)); return results

def load(folder):
    p=folder/'approvals.json'; rows=json.loads(p.read_text()) if p.exists() else []; out=[]
    for r in rows:
        h=r['sha256']; a,b=utc(r['start']),utc(r['end']); lo,hi=utc(r['effective_from']),utc(r['effective_to'])
        if len(h)!=64 or any(c not in '0123456789abcdef' for c in h) or sha((folder/h).read_bytes())!=h: raise ValueError('artifact hash')
        if not official(r['url']) or not lo<=a<b<=hi or r['root'] not in ('ES','MNG','NG') or r['state'] not in ('OPEN','CLOSED'): raise ValueError('scope/range')
        if any(t.second or t.microsecond for t in (a,b)): raise ValueError('minute alignment')
        if not all(str(r.get(k,'')).strip() for k in ('reviewer','locator','rationale')) or r.get('approved') is not True: raise ValueError('review required')
        utc(r['reviewed_at']); out.append(r)
    for i,r in enumerate(out):
        for s in out[:i]:
            if r['root']==s['root'] and r['state']!=s['state'] and max(utc(r['start']),utc(s['start']))<min(utc(r['end']),utc(s['end'])): raise ValueError('conflicting evidence')
    return out

def closed(rows,root,a,b):
    if a>=b:return False
    for x,y in sorted((utc(r['start']),utc(r['end'])) for r in rows if r['root']==root and r['state']=='CLOSED'):
        if x<=a<y:a=y
        if a>=b:return True
    return False
