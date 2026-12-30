import json,os,sys,tempfile,threading,unittest,time,http.client
from test_wire import Wire,EXE,ROOT
sys.path.insert(0,str(ROOT/'legacy/companion'));import boer_pc
from rust_link import RustLink
class ExistingServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.old=os.environ.get('LOCALAPPDATA');os.environ['LOCALAPPDATA']=self.tmp.name
        self.addCleanup(self.restore_env);self.svc=boer_pc.Service(boer_pc.Media());self.key='25'*16
        self.server=boer_pc.serve('127.0.0.1',0,{'127.0.0.1'},self.svc,self.key);self.addCleanup(self.server.server_close);t=threading.Thread(target=self.server.serve_forever,daemon=True);t.start();self.addCleanup(self.server.shutdown)
        self.w=Wire([str(EXE),'--port','stdio-test','--backend-port',str(self.server.server_port)],dict(os.environ,BOER_RUST_PANEL_KEY=self.key));self.w.hello();self.addCleanup(self.w.close)
    def restore_env(self):
        if self.old is None:os.environ.pop('LOCALAPPDATA',None)
        else:os.environ['LOCALAPPDATA']=self.old
    def test_real_route_parity(self):
        for i,route in enumerate(['/pc/status','/voice/status','/deck/layout'],1):
            code,data,kind=self.w.req(i,route);self.assertEqual((code,kind),(200,'END'));self.assertEqual(json.loads(data),self.svc.handle('GET',route,{}))
    def test_real_status(self):
        code,data,kind=self.w.req(1,'/status');self.assertEqual((code,kind),(200,'END'));doc=json.loads(data);self.assertTrue({'cpu','memory','disk','protocol','voice_ready','deck_layout','screen_awareness','track'}<=doc.keys())
    def test_auth_enforced(self):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=1);c.request('GET','/pc/status');self.assertEqual(c.getresponse().status,401);c.close()
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=1);c.request('GET','/pc/status',headers={'X-Boer-Panel-Key':self.key,'Origin':'https://invalid.example'});self.assertEqual(c.getresponse().status,403);c.close()
    def test_link_lifecycle(self):
        link=RustLink(self.svc,EXE,port='COM9999' if sys.platform=='win32' else '/dev/boer-not-a-real-device');self.addCleanup(link.stop);link.start();time.sleep(.15);self.assertFalse(link.connected);self.assertIsNone(link._proc.poll());self.assertEqual(link._server.server_address[0],'127.0.0.1');link.stop();self.assertIsNone(link._proc);self.assertFalse(link.connected)
if __name__=='__main__':unittest.main(verbosity=2)
