import argparse,json,mimetypes,re,secrets,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import unquote,urlsplit
from dashboard.runtime import ROOT,HOME,Controller

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,port):
        super().__init__(('127.0.0.1',port),Handler)
        self.controller=Controller();self.token=secrets.token_urlsafe(32)
        self.hosts={f'127.0.0.1:{port}',f'localhost:{port}'}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        super().end_headers()
    def valid_host(self):return self.headers.get('Host') in self.server.hosts
    def json(self,data,status=200):
        body=json.dumps(data,allow_nan=False).encode();self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        if not self.valid_host():return self.json({'error':'Invalid host'},403)
        origin=self.headers.get('Origin')
        if origin not in {'http://'+host for host in self.server.hosts} or not secrets.compare_digest(self.headers.get('X-Gold-Token',''),self.server.token):
            return self.json({'error':'Reload the dashboard before using its controls.'},403)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<4096:raise ValueError('Invalid request size')
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):raise ValueError('Expected an object')
            if self.path.startswith('/api/search/'):
                from policy_lab import control
                if self.path=='/api/search/start':return self.json(control.start(data),202)
                if self.path=='/api/search/stop':return self.json(control.stop(),202)
            if self.path=='/api/start':return self.json(self.server.controller.start(data),202)
            if self.path=='/api/stop':return self.json(self.server.controller.stop(data.get('id')),202)
            return self.json({'error':'Not found'},404)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
        except ValueError as e:return self.json({'error':str(e)},400)
        except RuntimeError as e:return self.json({'error':str(e)},409)
        except Exception as e:return self.json({'error':str(e)},500)
    def do_GET(self):
        if not self.valid_host():return self.json({'error':'Invalid host'},403)
        path=unquote(urlsplit(self.path).path)
        try:
            if path=='/api/health':return self.json({'app':'pokemon-gold-dashboard','version':1})
            if path=='/api/search/state':
                from policy_lab import control
                from dashboard.runtime import file_url
                state=control.snapshot();state['token']=self.server.token
                links={}
                def walk(value):
                    if isinstance(value,dict):
                        for v in list(value.values()):walk(v)
                    elif isinstance(value,list):
                        for v in value:walk(v)
                    elif isinstance(value,str):
                        try:
                            from pathlib import Path
                            p=Path(value)
                            if p.is_absolute() and p.resolve().is_relative_to(ROOT.resolve()):links[value]=file_url(p)
                        except (OSError,ValueError):pass
                walk(state);state['file_urls']=links
                return self.json(state)
            if path=='/api/state':
                state=self.server.controller.snapshot();state['token']=self.server.token;return self.json(state)
            if path.startswith('/files/'):
                file=(ROOT/path[7:]).resolve()
                if not file.is_relative_to(ROOT.resolve()) or file.suffix.lower() not in {'.mp4','.png','.txt','.html','.log','.json'}:
                    return self.json({'error':'Not found'},404)
                if any(p.startswith('.') for p in file.relative_to(ROOT).parts):return self.json({'error':'Not found'},404)
            else:
                assets={'/':'index.html','/app.js':'app.js','/style.css':'style.css','/favicon.svg':'favicon.svg',
                        '/policy-search':'search.html','/search.js':'search.js','/search.css':'search.css'}
                if path not in assets:return self.json({'error':'Not found'},404)
                file=HOME/'static'/assets[path]
            if not file.is_file():return self.json({'error':'Not found'},404)
            size=file.stat().st_size;start=0;end=size-1;partial=False
            range_header=self.headers.get('Range')
            if range_header:
                match=re.fullmatch(r'bytes=(\d*)-(\d*)',range_header)
                if not match or not any(match.groups()):return self.json({'error':'Invalid range'},416)
                left,right=match.groups()
                if not left:start=max(0,size-int(right))
                else:start=int(left);end=min(int(right),end) if right else end
                if start>end or start>=size:return self.json({'error':'Invalid range'},416)
                partial=True
            self.send_response(206 if partial else 200)
            self.send_header('Content-Type',mimetypes.guess_type(file.name)[0] or 'text/plain')
            self.send_header('Cache-Control','no-cache');self.send_header('Accept-Ranges','bytes')
            self.send_header('Content-Length',str(end-start+1))
            if partial:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
            if path in ('/','/policy-search'):self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            with file.open('rb') as handle:
                handle.seek(start);remaining=end-start+1
                while remaining:
                    block=handle.read(min(65536,remaining))
                    if not block:break
                    self.wfile.write(block);remaining-=len(block)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
        except Exception as e:
            print('Request failed:',e,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8791);args=p.parse_args()
    server=Server(args.port);print(f'Gold dashboard: http://127.0.0.1:{args.port}',flush=True);server.serve_forever()
