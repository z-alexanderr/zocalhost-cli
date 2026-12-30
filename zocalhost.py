#!/usr/bin/env python3
"""Zocalhost: expose explicitly selected loopback HTTP port. No raw TCP tunneling."""
import argparse, asyncio, base64, hashlib, http.client, http.server, json, os, re, secrets, sys, tempfile, time, urllib.error, urllib.parse, urllib.request, webbrowser
from pathlib import Path
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus, ConnectionClosed
ISS = "https://auth.zentr.dev"
RELAY = "https://relay.zocalho.st"
CLIENT = "zocalhost-cli"
REDIRECT = "http://localhost:8765/callback"
CONFIG = Path(os.getenv("XDG_CONFIG_HOME", Path.home()/".config"))/"zocalhost"
SESSION = CONFIG/"session.json"
MAX_REQ = 1024*1024
MAX_RESP = 2*1024*1024
MAX_HEADER = 16384
NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$")
METHODS = {"GET","HEAD","POST","PUT","PATCH","DELETE","OPTIONS"}
HOP = {"connection","keep-alive","proxy-authenticate","proxy-authorization","te","trailer","transfer-encoding","upgrade","content-length","host","expect","forwarded","x-forwarded-for","x-forwarded-host","x-forwarded-proto","x-real-ip"}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
OPENER = urllib.request.build_opener(NoRedirect)
def api(url, *, method="GET", token=None, data=None, form=None):
    headers={"Accept":"application/json","User-Agent":"zocalhost-cli/0.1.0"}
    if token: headers["Authorization"]="Bearer "+token
    if form is not None: data=urllib.parse.urlencode(form).encode();headers["Content-Type"]="application/x-www-form-urlencoded"
    elif data is not None: data=json.dumps(data).encode();headers["Content-Type"]="application/json"
    try:
        with OPENER.open(urllib.request.Request(url,data=data,headers=headers,method=method),timeout=12) as r:
            return json.loads(r.read(65536))
    except urllib.error.HTTPError as e:
        try: message=json.loads(e.read(4096)).get("error","request failed")
        except Exception: message="request failed"
        raise RuntimeError(f"{e.code}: {message}") from None
def b64u(b): return base64.urlsafe_b64encode(b).decode().rstrip("=")
def save_session(value):
    CONFIG.mkdir(mode=0o700,parents=True,exist_ok=True)
    if CONFIG.is_symlink() or not CONFIG.is_dir(): raise RuntimeError("Unsafe config directory")
    os.chmod(CONFIG,0o700)
    fd,path=tempfile.mkstemp(prefix=".session-",dir=CONFIG)
    try:
        with os.fdopen(fd,"w") as f: json.dump(value,f)
        os.chmod(path,0o600)
        os.replace(path,SESSION)
    finally:
        if os.path.exists(path): os.unlink(path)
def session():
    try:
        if SESSION.is_symlink() or not SESSION.is_file(): raise ValueError()
        info=json.loads(SESSION.read_text())
        if not re.fullmatch(r"[-_A-Za-z0-9]{43}",info["token"]) or info["expires_at"]<=time.time()*1000: raise ValueError()
        return info["token"]
    except (OSError,ValueError,KeyError,TypeError): raise RuntimeError("Run zocalhost login first.") from None
def login(no_browser):
    code_verifier=secrets.token_urlsafe(48)
    challenge=b64u(hashlib.sha256(code_verifier.encode()).digest())
    state=secrets.token_urlsafe(32)
    nonce=secrets.token_urlsafe(32)
    result={}
    class Callback(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            u=urllib.parse.urlsplit(self.path)
            q=urllib.parse.parse_qs(u.query)
            if self.headers.get("Host")!="localhost:8765" or u.path!="/callback" or q.get("state")!=[state] or q.get("iss")!=[ISS] or len(q.get("code",[]))!=1 or not q["code"][0] or len(q["code"][0])>1024:
                self.send_response(400);self.end_headers();self.wfile.write(b"Invalid callback. Return to the CLI.");return
            if result:
                self.send_response(409);self.end_headers();return
            result["code"]=q["code"][0]
            self.send_response(200);self.send_header("Content-Type","text/plain; charset=utf-8");self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer");self.end_headers()
            self.wfile.write(b"Sign-in callback received. Return to Zocalhost to finish.")
    params={"response_type":"code","client_id":CLIENT,"redirect_uri":REDIRECT,"scope":"openid","code_challenge":challenge,"code_challenge_method":"S256","state":state,"nonce":nonce}
    url=ISS+"/authorize?"+urllib.parse.urlencode(params)
    try: server=http.server.HTTPServer(("127.0.0.1",8765),Callback)
    except OSError: raise RuntimeError("Port 8765 is busy; close the other login and retry.") from None
    with server:
        server.timeout=1
        print("Open this URL in a browser on this device:\n"+url,flush=True)
        if not no_browser:
            try: webbrowser.open(url)
            except Exception: pass
        deadline=time.monotonic()+180
        while not result and time.monotonic()<deadline: server.handle_request()
    if not result: raise RuntimeError("Sign-in timed out.")
    tokens=api(ISS+"/oauth/token",method="POST",form={"grant_type":"authorization_code","client_id":CLIENT,"redirect_uri":REDIRECT,"code":result["code"],"code_verifier":code_verifier})
    # The relay verifies signature, issuer, client audience and expiry before issuing a scoped session.
    id_token=tokens.get("id_token","")
    try:
        payload=id_token.split(".")[1];claims=json.loads(base64.urlsafe_b64decode(payload+"="*(-len(payload)%4)))
        if claims.get("nonce")!=nonce: raise ValueError()
    except Exception: raise RuntimeError("Invalid sign-in nonce.") from None
    info=api(RELAY+"/v1/session",method="POST",token=id_token)
    if not re.fullmatch(r"[-_A-Za-z0-9]{43}",info.get("token","")): raise RuntimeError("Invalid relay session")
    save_session(info)
    print("Signed in. Session valid for 24 hours.")
def error_response(id,message,status=502):
    return {"type":"response","id":id,"status":status,"headers":[["content-type","text/plain; charset=utf-8"]],"body":base64.b64encode(message.encode()).decode()}
def forward_local(message,port):
    id=message.get("id","")
    try:
        if not isinstance(id,str) or len(id)>64: raise ValueError()
        method=message.get("method");path=message.get("path");host=message.get("host")
        if method not in METHODS or not isinstance(path,str) or not path.startswith("/") or path.startswith("//") or len(path)>8192 or any(c in path for c in "\r\n\x00"): raise ValueError()
        if not isinstance(host,str) or not host.endswith(".zocalho.st") or not NAME.fullmatch(host[:-len(".zocalho.st")]): raise ValueError()
        raw=message.get("body","")
        if not isinstance(raw,str) or len(raw)>((MAX_REQ+2)//3)*4: return error_response(id,"Request too large",413)
        body=base64.b64decode(raw,validate=True)
        if len(body)>MAX_REQ:return error_response(id,"Request too large",413)
        items=message.get("headers");pairs=[];size=0
        if not isinstance(items,list) or len(items)>160:raise ValueError()
        for item in items:
            if not isinstance(item,list) or len(item)!=2 or not all(isinstance(x,str) for x in item):raise ValueError()
            k,v=item;low=k.lower()
            if low in HOP or low.startswith(("cf-","x-zocalhost-")):continue
            size+=len(k)+len(v)
            if size>MAX_HEADER or not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+",k) or any(c in v for c in "\r\n\x00"): raise ValueError()
            pairs.append((k,v))
        # Never use a hostname or port supplied by a remote request.
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=12)
        try:
            conn.putrequest(method,path,skip_host=True,skip_accept_encoding=True)
            conn.putheader("Host",f"127.0.0.1:{port}")
            conn.putheader("X-Forwarded-Host",host)
            conn.putheader("X-Forwarded-Proto","https")
            for k,v in pairs: conn.putheader(k,v)
            conn.putheader("Content-Length",str(len(body)))
            conn.endheaders(body)
            res=conn.getresponse()
            if res.status<200 or res.status>599: return error_response(id,"Unsupported local status")
            if res.length is not None and res.length>MAX_RESP and method!="HEAD":return error_response(id,"Local response exceeds 2 MiB",502)
            result=res.read(MAX_RESP+1)
            if len(result)>MAX_RESP:return error_response(id,"Local response exceeds 2 MiB",502)
            hdrs=res.getheaders()
            if len(hdrs)>160 or sum(len(k)+len(v) for k,v in hdrs)>MAX_HEADER:return error_response(id,"Local response headers too large",502)
            return {"type":"response","id":id,"status":res.status,"headers":[list(pair) for pair in hdrs],"body":base64.b64encode(result).decode()}
        finally:conn.close()
    except Exception:
        return error_response(id,"Local app unavailable or invalid request")
async def run_tunnel(port,name,token,relay=RELAY):
    address=relay.replace("https://","wss://",1).replace("http://","ws://",1)+"/v1/connect/"+name
    async with connect(address,additional_headers={"Authorization":"Bearer "+token},max_size=3*1024*1024,open_timeout=12,ping_interval=25,ping_timeout=20,compression=None) as ws:
        first=json.loads(await asyncio.wait_for(ws.recv(),10))
        if first.get("type")!="ready" or first.get("url")!="https://"+name+".zocalho.st":raise RuntimeError("Invalid relay response.")
        print("Connected: "+first["url"],flush=True)
        print(f"Forwarding to http://127.0.0.1:{port}. Press Ctrl-C to stop.",flush=True)
        tasks=set()
        async def respond(msg):
            value=await asyncio.to_thread(forward_local,msg,port)
            await ws.send(json.dumps(value,separators=(",",":")))
        try:
            async for raw in ws:
                try: msg=json.loads(raw)
                except (ValueError,TypeError):continue
                if msg.get("type")!="request":continue
                if len(tasks)>=8:
                    await ws.send(json.dumps(error_response(msg.get("id",""),"Tunnel busy",429)));continue
                t=asyncio.create_task(respond(msg));tasks.add(t)
                def finished(t):tasks.discard(t);t.exception() if not t.cancelled() else None
                t.add_done_callback(finished)
        finally:
            for t in tasks:t.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
def main():
    parser=argparse.ArgumentParser(prog="zocalhost",description="Zocalhost local HTTP tunnels (beta)")
    parser.add_argument("--version",action="version",version="zocalhost 0.1.0")
    sub=parser.add_subparsers(dest="command",required=True)
    lg=sub.add_parser("login");lg.add_argument("--no-browser",action="store_true")
    sub.add_parser("logout");sub.add_parser("list")
    ex=sub.add_parser("expose");ex.add_argument("port",type=int);ex.add_argument("--subdomain",required=True)
    args=parser.parse_args()
    try:
        if args.command=="login":login(args.no_browser)
        elif args.command=="logout":
            token=session();api(RELAY+"/v1/logout",method="POST",token=token)
            SESSION.unlink(missing_ok=True);print("Signed out.")
        elif args.command=="list":
            value=api(RELAY+"/v1/reservations",token=session())
            for name in value.get("names",[]):print(name+".zocalho.st")
            if not value.get("names"):print("No reserved names.")
        else:
            if not 1<=args.port<=65535 or not NAME.fullmatch(args.subdomain):parser.error("Use a valid port and lowercase subdomain (1–32 characters).")
            print("Public tunnel: only expose an app you intend to share. Do not expose private/admin services.",flush=True)
            asyncio.run(run_tunnel(args.port,args.subdomain,session()))
        return 0
    except KeyboardInterrupt:print("\nDisconnected.");return 0
    except InvalidStatus as e:print(f"Relay rejected connection ({e.response.status_code}). Check login, name availability and quota.",file=sys.stderr)
    except (RuntimeError,ConnectionClosed,OSError,TimeoutError) as e:print(f"zocalhost: {e}",file=sys.stderr)
    return 1
if __name__=="__main__":sys.exit(main())

