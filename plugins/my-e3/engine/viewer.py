"""Short-lived read-only local view. No disk export and no path-based HTTP serving."""
from __future__ import annotations

from collections import OrderedDict
import gzip
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import os
import re
import secrets
import subprocess
import sys
import threading
import time

from .common import ROOT,canonical,ensure,loads


class Snapshot:
    def __init__(self,args):
        from . import panel
        self.name=args['name']
        self.lock=threading.Lock()
        self.cache=OrderedDict()
        self.bytes=0
        self.parts={}
        self.view_id=None
        if panel.handles(self.name):
            from .panel_view import prepare_view
            self.meta,self.index,self.parts=prepare_view(**args)
        else:
            from . import report
            r=report._source(self.name,args.get('build_id'),args.get('token'),args.get('revision'))
            model=report.payload(self.name,r,args.get('variant'))
            self.index=report.html(model,args.get('references','common'))
            self.meta=dict(identity=r['identity'],revision=r['revision'],build=r['build'],
                current=r.get('current',False),draft=bool(r.get('draft')),profile='compact')
        self.view_id=self.meta['identity']

    def result(self,key):
        if key=='' or (re.fullmatch(r'\?v=[0-9]{1,3}',key) and 'v.'+key[3:]+'.model' in self.parts):
            return 'text/html; charset=utf-8',self.index,False
        if key=='session':
            return 'application/json',canonical(self.meta).encode('utf8'),False
        if not key.startswith('data/') or key[5:]not in self.parts:
            return None
        stage=key[5:]
        with self.lock:
            if stage not in self.cache:
                body=self.parts[stage]()
                payload=gzip.compress(canonical(body).encode('utf8'),compresslevel=2,mtime=0)
                self.cache[stage]=payload
                self.bytes+=len(payload)
                # Keep the resident encoded cache small even for a large model.
                while self.bytes>12*1024*1024 and len(self.cache)>1:
                    self.bytes-=len(self.cache.popitem(last=False)[1])
            self.cache.move_to_end(stage)
            return 'application/json; charset=utf-8',self.cache[stage],True


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address=False
    daemon_threads=True
    request_queue_size=12
    def __init__(self,snapshot,idle):
        super().__init__(('127.0.0.1',0),Handler)
        self.snapshot=snapshot
        self.secret=secrets.token_urlsafe(32)
        self.base='/'+self.secret+'/'
        self.host='127.0.0.1:'+str(self.server_port)
        self.url='http://'+self.host
        self.closed=threading.Event()
        self.timeout=.45
        self.start=time.monotonic()
        self.idle=idle*60
        self.touch()
    def touch(self):
        self.last=time.monotonic()
    def spin(self):
        while (not self.closed.is_set() and time.monotonic()-self.last<self.idle
               and time.monotonic()-self.start<12*3600):
            self.handle_request()
    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(8)
        return sock,addr
    def handle_error(self,*args):
        pass  # A disconnected viewer may not write to MCP stdout or disclose its URL.


class Handler(BaseHTTPRequestHandler):
    server_version='MY-E3'
    sys_version=''
    def log_message(self,*_):
        pass
    def key(self):
        srv=self.server
        if self.client_address[0]!='127.0.0.1' or self.headers.get_all('Host',[])!=[srv.host]:return None
        if self.headers.get('Origin',srv.url)!=srv.url:return None
        if self.headers.get('Sec-Fetch-Site','none')not in ('same-origin','none'):return None
        if not self.path.startswith(srv.base):return None
        return self.path[len(srv.base):]
    def send(self,code=404,mime='text/plain',body=b'',compressed=False):
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        if compressed:self.send_header('Content-Encoding','gzip')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cache-Control','private, no-store, max-age=0')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Connection','close')
        self.end_headers()
        if self.command!='HEAD':self.wfile.write(body)
    def do_GET(self):
        key=self.key()
        if key is None:
            self.send();return
        try:payload=self.server.snapshot.result(key)
        except Exception:
            self.send(500);return
        if payload is None:
            self.send();return
        self.server.touch()
        mime,binary,zipped=payload
        if zipped and 'gzip' not in self.headers.get('Accept-Encoding',''):
            binary=gzip.decompress(binary);zipped=False
        self.send(200,mime,binary,zipped)
    do_HEAD=do_GET
    def do_POST(self):
        if self.key()!='close' or self.headers.get('X-My-E3')!='close':
            self.send();return
        self.send(204)
        self.server.closed.set()


def worker():
    """One immutable project snapshot. Command line contains no project path or secret."""
    try:
        request=loads(sys.stdin.buffer.read(8193).decode('utf8'))
        ensure(isinstance(request,dict),'Не переданы параметры')
        keep=request.pop('idle_minutes',40)
        ensure(type(keep)is int and 1<=keep<=180,'Срок бездействия 1–180 минут')
        snap=Snapshot(request)
        srv=LocalServer(snap,keep)
    except Exception as exc:
        print(canonical(dict(error=str(exc)[:480])),flush=True)
        return
    with srv:
        print(canonical(dict(**snap.meta,url=srv.url+srv.base,session=str(srv.server_port)+'.'+srv.secret,
            idle_minutes=keep,read_only=True,exported=False)),flush=True)
        sys.stdout.close()
        srv.spin()


class Session:
    def __init__(self,child,receipt):
        self.child=child
        self.receipt=receipt

    def request(self,method):
        return _call(self.receipt['session'],method)


def _call(token,method):
    parts=re.fullmatch(r'([1-9][0-9]{3,4})\.([a-zA-Z0-9_-]{43})',token)
    ensure(parts and 1024<=int(parts[1])<=65535,'Укажите session из квитанции MY E3')
    con=http.client.HTTPConnection('127.0.0.1',int(parts[1]),timeout=2)
    try:
        con.request(method,'/'+parts[2]+('/close' if method=='POST' else '/session'),
                    headers={'X-My-E3':'close'} if method=='POST' else {})
        answer=con.getresponse()
        if method=='POST':
            ensure(answer.status==204,'Локальная сессия не найдена')
            return dict(closed=True)
        ensure(answer.status==200,'Ошибка локального просмотра')
        return loads(answer.read(16384).decode('utf8'))
    finally:
        con.close()


_sessions={}
def close(session):
    try:
        result=_call(session,'POST')
    except (OSError,http.client.HTTPException):
        return dict(closed=False,expired=True)
    for k,s in list(_sessions.items()):
        if s.receipt['session']==session:
            _sessions.pop(k,None)
            try:s.child.wait(timeout=2)
            except subprocess.TimeoutExpired:pass
    return result


def view(name,**options):
    import setup_engine
    from . import storage as st
    from .common import digest
    with st.opened(name)as db:
        head=st.revision(db)
        latest=db.execute('SELECT max(id) FROM build').fetchone()[0]
    key=digest([name,options,head['fingerprint'],latest])
    for k,s in list(_sessions.items()):
        if s.child.poll()is not None:_sessions.pop(k,None)
    if key in _sessions:
        s=_sessions[key]
        try:
            if s.request('GET')['identity']==s.receipt['identity']:
                return dict(s.receipt,reused=True)
        except (OSError,ValueError,http.client.HTTPException):
            _sessions.pop(key,None)
    raw=canonical(dict(name=name,**options)).encode('utf8')
    ensure(len(raw)<=8192,'Слишком длинное описание вида')
    child=subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(ROOT/'server.py'),'--inside','--viewer'],
                  cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                  env=setup_engine.child_env(),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        with child.stdin:child.stdin.write(raw)
        with child.stdout:line=child.stdout.readline(16384)
        ensure(line,'Просмотр завершился до открытия')
        response=loads(line.decode('utf8'))
        ensure('error'not in response,response.get('error','Не удалось открыть просмотр'))
        s=Session(child,response)
        ensure(s.request('GET')['identity']==response['identity'],'Сеанс возвращает другую сборку')
        _sessions[key]=s
        return dict(response,reused=False)
    except Exception:
        if child.poll()is None:child.terminate()
        child.wait(timeout=5)
        raise
