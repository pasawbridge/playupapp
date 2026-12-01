"""Real HTTP integration tests; fictional data only."""
from test_stage1b import BASE,Client,os,sys,tempfile,subprocess,time,socket,re
from pathlib import Path
import json,sqlite3,stat
from urllib.request import Request
from urllib.error import HTTPError
with tempfile.TemporaryDirectory() as tmp:
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 url=f'http://127.0.0.1:{port}';db=Path(tmp)/'db.sqlite3';env={**os.environ,'PLAYUP_DB':str(db),'PLAYUP_TEST_CODE':'test-only-code','PLAYUP_HOST':'127.0.0.1','PORT':str(port),'PLAYUP_HTTPS':'0'}
 proc=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 def operator(*args):return subprocess.check_output([sys.executable,'server.py',*args],cwd=BASE,env=env,text=True)
 try:
  p=Client(url);m=Client(url);other=Client(url);second=Client(url);pw='PrivateTestPassword123';new='NewPrivatePassword456'
  for _ in range(100):
   try:p.get();break
   except OSError:time.sleep(.05)
  p.register('p@example.test','parent');m.register('m@example.test','manager');other.register('other@example.test','parent');p.post('player',alias='Own fictional child',age='U10',pos='Left winger');other.post('player',alias='Another secret child',age='U10',pos='Left winger');m.post('team',name='Demo team',age='U10',level=2);operator('approve-team','m@example.test','2');m.post('hub-member',name='Roster alias',pos='Left winger');code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=1)).group(1);p.post('com-join',code=code);m.post('com-message',link=1,body='Example reportable message')
  p.post('sec-verify',scope='parent:1',reference='fictional verification ticket');p.post('sec-verify',expected=400,scope='parent:2',reference='forged scope');p.post('sec-verify',expected=400,scope='parent:1',reference='duplicate');operator('verification-review','1','test-approved');assert 'test-approved' in p.get('/account-security');assert 'test-approved' not in other.get('/account-security');print('PASS verification scope, duplicate prevention, operator review, privacy')
  other.post('sec-report-message',expected=400,source='team',message=1,detail='forged report');p.post('sec-report-message',source='team',message=1,detail='fictional concern');p.post('sec-report-message',expected=400,source='team',message=1,detail='duplicate');assert 'Report 1' in p.get('/safety') and 'Report 1' not in other.get('/safety');assert "'message_id': 1" in operator('message-report-list');operator('safety-close','1');assert 'closed' in p.get('/safety');print('PASS scoped reporting, evidence reference, duplicate prevention, private report status')
  export=json.loads(p.get('/account-export.json'));assert export['players'][0]['alias']=='Own fictional child' and not export['teams'];serialized=json.dumps(export);assert 'Another secret child' not in serialized and 'password' not in serialized and 'csrf' not in serialized;assert 'fictional concern' in serialized;print('PASS partial account export isolates owned records, excludes secrets')
  p.post('sec-delete-request',expected=400,current='wrong-password',confirm='1');p.post('sec-delete-request',current=pw,confirm='1');assert 'pending' in p.get('/account-security');p.post('sec-delete-cancel');assert 'cancelled' in p.get('/account-security');p.post('sec-delete-request',current=pw,confirm='1');operator('erasure-review','p@example.test');assert 'review-required' in p.get('/account-security');assert 'Own fictional child' in p.get('/account-export.json');print('PASS reauthenticated deletion request, withdrawal, review; records retained by design')
  second.get();second.post('login',email='p@example.test',password=pw);second.get();p.post('sec-password',expected=400,current=pw,new=new,confirm='mismatch');p.post('sec-password',current=pw,new=new,confirm=new);p.get();assert 'Welcome to PlayUp' in second.get();second.post('login',expected=400,email='p@example.test',password=pw);second.post('login',email='p@example.test',password=new);second.get();p.post('sec-sessions',current=new);p.get();assert 'Welcome to PlayUp' in second.get();print('PASS password change, old password invalid, other sessions revoked twice')
  operator('account-suspend','p@example.test');assert 'Welcome to PlayUp' in p.get();p.post('login',expected=400,email='p@example.test',password=new);operator('account-restore','p@example.test');p.post('login',email='p@example.test',password=new);p.get();assert 'Own fictional child' in p.get();print('PASS operator suspension, session revocation and restore')
  # Fresh anonymous session after each rejection is not needed; failed attempts persist even across restarts.
  attacker=Client(url);attacker.get()
  for i in range(8):attacker.post('login',expected=400,email='nonexistent@example.test',password=pw)
  attacker.post('login',expected=429,email='nonexistent@example.test',password=pw)
  with sqlite3.connect(db) as c:assert c.execute('SELECT count(*) FROM sec_attempt').fetchone()[0]>0
  backup=Path(tmp)/'copy.sqlite3';operator('backup',str(backup));assert stat.S_IMODE(backup.stat().st_mode)==0o600
  with sqlite3.connect(backup) as c:assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and c.execute('SELECT count(*) FROM account').fetchone()[0]==3
  bad=subprocess.run([sys.executable,'server.py','backup',str(backup)],cwd=BASE,env=env,capture_output=True);assert bad.returncode!=0
  audit=operator('audit-list');assert 'password_changed' in audit and 'account_suspended' in audit and new not in audit and pw not in audit
  proc.terminate();proc.wait();proc=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  for _ in range(100):
   try:attacker.get();break
   except OSError:time.sleep(.05)
  attacker.post('login',expected=429,email='nonexistent@example.test',password=pw);print('PASS rate limit persists across rejected requests and restart; restricted backup, integrity check, no overwrite, secret-free audit events')
  with p.op.open(url+'/account-security') as r:assert 'no-store' in r.headers['Cache-Control'] and 'frame-ancestors' in r.headers['Content-Security-Policy'] and 'camera=()' in r.headers['Permissions-Policy']
  print('PASS security response headers')
 finally:proc.terminate();proc.wait()
