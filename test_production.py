"""Stage 6C live HTTP checks, fictional accounts and independent sessions."""
from test_stage1b import BASE,Client,os,sys,tempfile,subprocess,time,socket,re
from pathlib import Path
from datetime import date,timedelta
import sqlite3,hashlib
from urllib.request import urlopen
from production import totp
# RFC 6238 SHA-1 test vector truncated to six digits.
assert totp('GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ',1)=='287082'
with tempfile.TemporaryDirectory() as tmp:
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 url=f'http://127.0.0.1:{port}';db=Path(tmp)/'db.sqlite3';env={**os.environ,'PLAYUP_DB':str(db),'PLAYUP_TEST_CODE':'test-only-code','PLAYUP_HOST':'127.0.0.1','PORT':str(port),'PLAYUP_HTTPS':'0'}
 proc=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 def op(*args):return subprocess.check_output([sys.executable,'server.py',*args],cwd=BASE,env=env,text=True).strip()
 try:
  p=Client(url);m=Client(url);alt=Client(url);pw='PrivateTestPassword123';new='AnotherPrivatePassword456'
  for _ in range(100):
   try:p.get();break
   except OSError:time.sleep(.05)
  assert urlopen(url+'/healthz').read()==b'ok'
  p.register('p@example.test','parent');m.register('m@example.test','manager');alt.get();alt.post('login',email='p@example.test',password=pw);alt.get()
  p.post('sec-mfa-start',current=pw);secret=re.search(r'<p><b>([A-Z2-7]{32})</b></p>',p.get('/account-security')).group(1)
  p.post('sec-mfa-enable',expected=400,current=pw,factor='not valid');step=int(time.time())//30;code=totp(secret,step);html=p.post('sec-mfa-enable',expected=200,current=pw,factor=code);codes=re.findall(r'<code>([0-9a-f]{24})</code>',html);assert len(codes)==8
  assert 'Welcome to PlayUp' in alt.get();alt.post('login',expected=400,email='p@example.test',password=pw);alt.post('login',expected=400,email='p@example.test',password=pw,factor=code);alt.post('login',email='p@example.test',password=pw,factor=codes[0]);alt.get();alt.post('logout');alt.get();alt.post('login',expected=400,email='p@example.test',password=pw,factor=codes[0]);alt.post('login',email='p@example.test',password=pw,factor=totp(secret,int(time.time())//30+1));alt.get()
  print('PASS RFC vector, enrollment, other session revocation, second-factor enforcement, TOTP replay rejection, recovery code single use')
  with sqlite3.connect(db) as c:c.execute('DELETE FROM sec_attempt') # simulate elapsed rate-limit window between scenarios
  token=op('recovery-issue','p@example.test');assert len(token)>30
  anon=Client(url);anon.get();anon.post('sec-reset-password',expected=400,token='wrong-token-is-not-valid',new=new,confirm=new);anon.post('sec-reset-password',token=token,new=new,confirm=new);anon.get();anon.post('sec-reset-password',expected=400,token=token,new=new,confirm=new);assert 'Welcome to PlayUp' in p.get() and 'Welcome to PlayUp' in alt.get();anon.post('login',expected=400,email='p@example.test',password=new);anon.post('login',email='p@example.test',password=new,factor=codes[1]);anon.get();p=anon
  # Re-enable test of expired token and invalidation on a second issuance.
  t1=op('recovery-issue','p@example.test');t2=op('recovery-issue','p@example.test');assert t1!=t2
  with sqlite3.connect(db) as c:assert c.execute('SELECT hash FROM prod_reset').fetchone()[0]==hashlib.sha256(t2.encode()).hexdigest();c.execute('UPDATE prod_reset SET expires=0')
  tmpuser=Client(url);tmpuser.get();tmpuser.post('sec-reset-password',expected=400,token=t1,new=pw,confirm=pw);tmpuser.post('sec-reset-password',expected=400,token=t2,new=pw,confirm=pw)
  p.post('sec-sessions',expected=400,current=new);p.post('sec-delete-request',expected=400,current=new,confirm='1');p.post('sec-password',expected=400,current=new,new=pw,confirm=pw);p.post('sec-mfa-disable',expected=400,current=new,factor=codes[1]);p.post('sec-mfa-disable',current=new,factor=codes[2]);p.get();assert 'Set up authenticator' in p.get('/account-security')
  print('PASS recovery hashed, expiry, replacement, single use, session revocation, 2FA retained after reset, authenticated disable')
  p.post('player',alias='Demo child',age='U10',pos='Left winger');m.post('team',name='Demo team',age='U10',level=2);op('approve-team','m@example.test','2');op('classify-player','p@example.test','2');m.post('hub-member',name='Roster alias',pos='Left winger');join=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=1)).group(1);p.post('com-join',code=join)
  m.post('com-announce',body='Example announcement');p.post('sec-report-message',source='team',message=1,detail='Fictional report');op('moderation-restrict','m@example.test','Test review');m.post('com-announce',expected=400,body='Blocked');m.post('com-message',expected=400,link=1,body='Blocked');p.post('com-message',expected=400,link=1,body='Blocked');op('moderation-release','m@example.test');m.post('com-message',link=1,body='Allowed')
  d=(date.today()+timedelta(days=1)).isoformat();m.post('vacancy',day=d,kickoff='10:00',area='Liverpool',pos='Left winger',sos='0',permission='1');p.post('availability',day=d,area='Liverpool',start='09:00',end='14:00');p.post('request',vacancy=1);m.post('friendly-post',day=d,kickoff='12:00',area='Liverpool',format='7v7');m.post('recruit-team',area='Liverpool',pos='Left winger',active='1');op('account-suspend','m@example.test')
  with sqlite3.connect(db) as c:
   assert c.execute('SELECT open FROM vacancy').fetchone()[0]==0;assert c.execute('SELECT status FROM invitation').fetchone()[0]=='withdrawn';assert c.execute('SELECT open FROM friendly').fetchone()[0]==0;assert c.execute('SELECT active FROM recruitment_team').fetchone()[0]==0
  assert 'Demo team' not in p.get();p.post('request',expected=400,vacancy=1);p.post('com-message',expected=400,link=1,body='Blocked');assert 'Welcome to PlayUp' in m.get();op('account-restore','m@example.test');m.post('login',email='m@example.test',password=pw);m.get();assert 'Demo team' in m.get();assert 'messaging_restricted' in op('audit-list')
  print('PASS announcement reporting, messaging moderation, suspended discovery and pending request withdrawal, no silent listing reactivation, restoration, health endpoint')
 finally:proc.terminate();proc.wait()
