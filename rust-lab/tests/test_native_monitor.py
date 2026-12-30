import json,time,unittest
from test_wire import EXE,Wire
class MonitorTests(unittest.TestCase):
    def setUp(self): self.w=Wire([str(EXE),'--stdio','--native-monitor']);self.addCleanup(self.w.close);self.w.hello()
    def test_real_monitor(self):
        time.sleep(.4);code,raw,kind=self.w.req(1,'/status');self.assertEqual((code,kind),(200,'END'));v=json.loads(raw)
        for k in ('cpu','memory'):self.assertIsInstance(v[k],int);self.assertTrue(0<=v[k]<=100)
        if v['disk'] is not None:self.assertTrue(0<=v['disk']<=100)
        self.assertLess(abs(time.time()-v['clock_epoch']),5);self.assertTrue(-720<=v['clock_offset_minutes']<=840);self.assertTrue(v['lab_mode']);self.assertFalse(v['media_ready']);self.assertFalse(v['voice_ready'])
    def test_no_side_effects(self):
        for i,route in enumerate(['/media/obs_start_stream','/deck/launch','/voice/start','/screen/capture','/media/volume','/v1/chat/completions'],1):self.assertEqual(self.w.req(i,route,{})[0],501)
    def test_status_and_disabled_features(self):
        code,raw,kind=self.w.req(1,'/pc/status');self.assertEqual(code,200);self.assertEqual(json.loads(raw)['protocol'],4);self.assertFalse(json.loads(raw)['usb_connected']);self.assertEqual(self.w.req(2,'/avatar/skin')[0],501);self.assertEqual(self.w.req(3,'/voice/preferences')[0],200)
if __name__=='__main__':unittest.main(verbosity=2)
