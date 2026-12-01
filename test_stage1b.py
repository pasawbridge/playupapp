"""Private integration test. Uses temporary DB, real HTTP and separate sessions."""
import os, sys, tempfile, subprocess, time, socket, unittest
from datetime import date, timedelta
from urllib.request import build_opener, HTTPCookieProcessor, HTTPRedirectHandler, Request
from urllib.error import HTTPError
from urllib.parse import urlencode
from http.cookiejar import CookieJar
import re
from pathlib import Path
BASE=Path(__file__).resolve().parent
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**k): return None
class Client:
    def __init__(self,url): self.url=url; self.op=build_opener(HTTPCookieProcessor(CookieJar()),NoRedirect()); self.csrf=''
    def get(self,path='/'):
        with self.op.open(self.url+path) as r: body=r.read().decode()
        m=re.search('name="csrf" value="([^"]+)"',body)
        if m:self.csrf=m[1]
        return body
    def post(self,path,expected=303,**data):
        if not self.csrf:self.get()
        try: r=self.op.open(Request(self.url+'/'+path,data=urlencode({'csrf':self.csrf,**data}).encode()))
        except HTTPError as ex:r=ex
        with r: status=r.code; body=r.read().decode()
        assert status==expected,(path,status,body[:500]); return body
    def register(self,email,role):self.post('register',email=email,password='PrivateTestPassword123',role=role,code='test-only-code');self.get()
class Integration(unittest.TestCase):
    def test_shared_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
            env={**os.environ,'PLAYUP_DB':str(Path(tmp)/'db.sqlite3'),'PLAYUP_TEST_CODE':'test-only-code','PLAYUP_HOST':'127.0.0.1','PORT':str(port),'PLAYUP_HTTPS':'0'}
            server=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                url=f'http://127.0.0.1:{port}'; p=Client(url); m=Client(url); low=Client(url); stranger=Client(url)
                for _ in range(100):
                    try:p.get();break
                    except OSError:time.sleep(.05)
                p.register('parent@example.test','parent');m.register('manager@example.test','manager');low.register('low@example.test','manager');stranger.register('stranger@example.test','parent')
                p.post('player',alias='Demo Winger',age='U10',pos='Left winger');m.post('team',name='Demo Athletic',age='U10',level=2);low.post('team',name='Demo Low',age='U10',level=1)
                d=(date.today()+timedelta(days=1)).isoformat()
                fields=dict(day=d,kickoff='10:00',area='Liverpool',pos='Left winger',sos='0',permission='1')
                m.post('vacancy',expected=400,**fields)
                for args in [('approve-team','manager@example.test','2'),('approve-team','low@example.test','1'),('classify-player','parent@example.test','2')]:subprocess.run([sys.executable,'server.py',*args],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
                p.post('availability',day=d,area='Liverpool',start='09:00',end='15:00');m.post('vacancy',**fields);low.post('vacancy',**fields)
                assert 'Demo Athletic' in p.get() and 'Demo Low' not in p.get()
                assert 'Demo Winger' in m.get() and 'Demo Winger' not in low.get()
                low.post('invite',expected=400,vacancy=2,player=1);low.post('invite',expected=400,vacancy=1,player=1)
                m.post('invite',vacancy=1,player=1);assert 'Demo Athletic' in p.get('/inbox');stranger.post('accept',expected=400,id=1)
                m.post('accept',expected=400,id=1);p.post('accept',id=1);assert 'confirmed' in m.get('/inbox')
                p.post('availability',expected=400,day=d,area='Liverpool',start='09:00',end='15:00');m.post('complete',expected=400,id=1)
                # restart server and confirm persisted records and session
                server.terminate();server.wait();server=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                for _ in range(100):
                    try:body=m.get('/inbox');break
                    except OSError:time.sleep(.05)
                assert 'confirmed' in body
                print('PASS: separate accounts, approval gate, level filter, forged invite blocked, cross-account access blocked, recipient acceptance, double booking blocked, future completion blocked, persistence after restart')
            finally:server.terminate();server.wait()
if __name__=='__main__':unittest.main()
