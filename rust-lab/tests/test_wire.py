import json, os, sys, subprocess, threading, time, unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
EXE=Path(os.environ.get('BOER_RUST_EXE',ROOT/'target/release/boer-buddy-rust-link'))
NONCE='0123456789abcdef'; ALT='fedcba9876543210'
class Wire:
    def __init__(self,cmd,env=None):self.p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
    def send(self,data,fragment=False):
        if fragment:
            for i in range(0,len(data),7):self.p.stdin.write(data[i:i+7]);self.p.stdin.flush()
        else:self.p.stdin.write(data);self.p.stdin.flush()
    def hello(self,n=NONCE):self.send(f'BUSB1 HELLO CROW5 {n}\n'.encode());return self.p.stdout.readline()
    def req(self,i,path,body=None,method=None,nonce=NONCE,fragment=False):
        if method is None:method='G' if body is None else 'P'
        raw=b'' if body is None else body if isinstance(body,bytes) else json.dumps(body).encode()
        self.send(f'BUSB1 REQ {nonce} {i} {method} {path} {len(raw)}\n'.encode()+raw,fragment);return self.read()
    def read(self):
        data=bytearray();head=None
        while True:
            line=self.p.stdout.readline();assert line, 'unexpected EOF'; parts=line.split();kind=parts[1]
            if kind==b'HEAD':head=int(parts[-1])
            elif kind==b'DATA':
                n=int(parts[-1]);assert 0<n<=2048;chunk=self.p.stdout.read(n);assert len(chunk)==n;data+=chunk
            elif kind in (b'END',b'FAIL'):return head,bytes(data),kind.decode()
            else:raise AssertionError(line)
    def close(self):
        if self.p.stdin:self.p.stdin.close()
        try:self.p.wait(timeout=2)
        except subprocess.TimeoutExpired:self.p.kill();self.p.wait()
        self.p.stdout.close();self.p.stderr.close()
class MockTests(unittest.TestCase):
    def setUp(self):self.w=Wire([str(EXE),'--stdio','--mock']);self.addCleanup(self.w.close)
    def init(self):self.assertRegex(self.w.hello(),rb'^BUSB1 READY 0123456789abcdef \d+\n$')
    def test_route_and_replay(self):
        self.init(); x=self.w.req(1,'/status',fragment=True);self.assertEqual(x[0],200);self.assertEqual(json.loads(x[1])['route'],'/status');self.assertEqual(x[2],'END');self.assertEqual(self.w.req(1,'/status')[0],409)
    def test_forbidden_paths(self):
        self.init()
        for i,path in enumerate(['/media/shell','/status/','/screen/private','/v1/foo','/avatar/skin/settings'],1):self.assertEqual(self.w.req(i,path)[0],404)
    def test_invalid_json(self):
        self.init()
        for i,data in enumerate([b'',b'[]',b'{',b'"x"',b'null'],1):self.assertEqual(self.w.req(i,'/media/toggle',data,'P')[0],400)
        self.assertEqual(self.w.req(6,'/status',b'{}','G')[0],400)
    def test_binary_bounds(self):
        self.init()
        for i,path,size in [(1,'/media/artwork/'+'a'*64,96800),(2,'/screen/preview/'+'a'*32,54560)]:
            code,data,kind=self.w.req(i,path);self.assertEqual((code,len(data),kind),(200,size,'END'));self.assertEqual(data,bytes(x%256 for x in range(size)))
    def test_screen_review(self):
        self.init();self.assertEqual(self.w.req(1,'/screen/ask',{'reviewed':False})[0],403)
    def test_bad_nonce_and_id_drained(self):
        self.init();self.w.send(f'BUSB1 REQ {ALT} 1 P /media/toggle 2\n{{}}'.encode());self.w.send(f'BUSB1 REQ {NONCE} 4294967296 P /media/toggle 2\n{{}}'.encode());self.assertEqual(self.w.req(1,'/status')[0],200)
    def test_wrap_and_new_session(self):
        self.init();self.assertEqual(self.w.req(4294967295,'/status')[0],200);self.assertEqual(self.w.req(1,'/status')[0],200);self.assertEqual(self.w.req(4294967295,'/status')[0],409);self.w.hello(ALT);self.assertEqual(self.w.req(1,'/status',nonce=ALT)[0],200)
    def test_noise(self):
        self.w.send(b'x'*4000+b'\n');self.init();self.assertEqual(self.w.req(1,'/media/status')[0],200)
    def test_oversize_disconnect(self):
        self.init();self.w.send(f'BUSB1 REQ {NONCE} 1 P /media/toggle 99999\n'.encode());self.assertNotEqual(self.w.p.wait(timeout=3),0)
    def test_awareness_route(self):
        self.init();self.assertEqual(self.w.req(1,"/pc/awareness",{"intent":"media"})[0],200);self.assertEqual(self.w.req(2,"/pc/awareness")[0],404)
    def test_method_guard(self): self.init();self.assertEqual(self.w.req(1,'/media/obs_start_stream')[0],404);self.assertEqual(self.w.req(2,'/screen/status',{})[0],404)
KEY='abcdef0123456789abcdef0123456789'
class BackendHandler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    calls=[]
    def log_message(self,*a):pass
    def do_GET(self):self.go()
    def do_POST(self):self.go()
    def go(self):
        try:
            body=self.rfile.read(int(self.headers.get('Content-Length',0)))
            self.calls.append((self.command,self.path,self.headers.get('X-Boer-Panel-Key'),body))
            if self.path=='/v1/models':
                self.send_response(200);self.send_header('Transfer-Encoding','chunked');self.end_headers();self.wfile.write(b'3\r\nabc\r\n3\r\ndef\r\n0\r\n\r\n');self.wfile.flush();return
            if self.path=='/claude/v1/models':
                self.send_response(200);self.send_header('Transfer-Encoding','chunked');self.end_headers();self.wfile.write(b'5\r\nxx');self.wfile.flush();self.close_connection=True;return
            if self.path=='/gemini/v1/models':
                self.send_response(302);self.send_header('Location','http://127.0.0.1:1/not-called');self.send_header('Content-Length','0');self.end_headers();return
            if self.path=='/avatar/skin':
                self.send_response(200);self.send_header('Content-Length','9999999');self.end_headers();self.close_connection=True;return
            if self.path=='/screen/status':
                data=b'{}';self.send_response(403)
            else:data=json.dumps({'route':self.path}).encode();self.send_response(200)
            self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);self.wfile.flush()
        except (BrokenPipeError,ConnectionResetError):pass
class RelayTests(unittest.TestCase):
    def setUp(self):
        BackendHandler.calls.clear();self.s=ThreadingHTTPServer(('127.0.0.1',0),BackendHandler);t=threading.Thread(target=self.s.serve_forever,daemon=True);t.start();self.w=Wire([str(EXE),'--port','stdio-test','--backend-port',str(self.s.server_port)],dict(os.environ,BOER_RUST_PANEL_KEY=KEY));self.w.hello();self.addCleanup(self.s.server_close);self.addCleanup(self.s.shutdown);self.addCleanup(self.w.close)
    def test_forward_auth(self):
        x=self.w.req(1,'/media/volume',{'volume':22,'source':'spotify'});self.assertEqual(x[0],200);self.assertEqual(BackendHandler.calls[0][:3],('POST','/media/volume',KEY));self.assertEqual(json.loads(BackendHandler.calls[0][3])['volume'],22)
    def test_stream_existing_chunks(self): self.assertEqual(self.w.req(1,'/v1/models'),(200,b'abcdef','END'))
    def test_truncated_stream(self): self.assertEqual(self.w.req(1,'/claude/v1/models'),(200,b'','FAIL'))
    def test_no_redirect(self):self.assertEqual(self.w.req(1,'/gemini/v1/models')[0],302);self.assertEqual(len(BackendHandler.calls),1)
    def test_limit_before_body(self): self.assertEqual(self.w.req(1,'/avatar/skin')[0],413)
    def test_error_forward(self):self.assertEqual(self.w.req(1,'/screen/status')[0],403)
    def test_denied_does_not_forward(self):self.assertEqual(self.w.req(1,'/media/obs_start_stream')[0],404);self.assertEqual(BackendHandler.calls,[])
if __name__=='__main__':unittest.main(verbosity=2)
