import sys,unittest
from test_wire import EXE,ROOT,Wire
sys.path.insert(0,str(ROOT/'legacy'/'companion'))
import usb_link
class RouteParity(unittest.TestCase):
    def test_exact_all_routes(self):
        w=Wire([str(EXE),'--stdio','--mock']);self.addCleanup(w.close);w.hello();i=0
        for meth,paths in [('G',sorted(usb_link.GET_ROUTES)),('P',sorted(usb_link.POST_ROUTES))]:
            for path in paths:
                i+=1;code,_,end=w.req(i,path,{} if meth=='P' else None,meth)
                self.assertEqual(end,'END');self.assertEqual(code,403 if path=='/screen/ask' else 200)
                if not usb_link.allowed('POST' if meth=='G' else 'GET',path):
                    i+=1;code,_,_=w.req(i,path,{} if meth=='G' else None,'P' if meth=='G' else 'G');self.assertEqual(code,404)
if __name__=='__main__':unittest.main(verbosity=2)
