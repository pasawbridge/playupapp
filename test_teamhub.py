from test_stage1b import *
class TeamHub(unittest.TestCase):
 def test_hub(self):
  with tempfile.TemporaryDirectory() as tmp:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':str(Path(tmp)/'db.sqlite3'),'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HTTPS':'0'}
   proc=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   try:
    m,n,p=[Client(f'http://127.0.0.1:{port}') for _ in range(3)]
    for _ in range(100):
     try:m.get();break
     except OSError:time.sleep(.05)
    for cl,name in [(m,'manager'),(n,'other'),(p,'parent')]:cl.register(name+'@example.test','parent' if cl is p else 'manager')
    for cl,name in [(m,'Demo Athletic'),(n,'Demo United')]:
     cl.post('team',name=name,age='U10',level=2)
     subprocess.run([sys.executable,'server.py','approve-team',('manager' if cl is m else 'other')+'@example.test','2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    m.post('hub-member',name='Demo winger',pos='Left winger');m.post('hub-member',name='Demo keeper',pos='Goalkeeper');m.post('hub-season',name='2026/27');n.post('hub-member',name='Other player',pos='Defender');n.post('hub-season',name='2026/27')
    d=date.today().isoformat(); fields=dict(season=1,opponent='Demo rivals',day=d,kickoff='10:00',venue='Demo pitch',kind='League')
    n.post('hub-fixture',expected=400,**fields);m.post('hub-fixture',**fields);m.post('hub-result',fixture=1,gf=3,ga=0,report='Good team effort');p.post('hub-result',expected=400,fixture=1,gf=5,ga=0);n.post('hub-result',expected=400,fixture=1,gf=5,ga=0)
    stats=dict(fixture=1,member=1,goals=2,assists=1,minutes=40,clean=0,coach=1,parent=0)
    m.post('hub-stat',**stats);m.post('hub-stat',**{**stats,'member':2,'goals':0,'assists':0,'clean':1,'coach':0,'parent':1});m.post('hub-stat',expected=400,**{**stats,'member':3});m.post('hub-stat',expected=400,**{**stats,'goals':4});m.post('hub-result',expected=400,fixture=1,gf=1,ga=0);m.post('hub-stat',**{**stats,'goals':1});body=m.get('/teamhub');assert 'Played 1 · Won 1 · Drawn 0 · Lost 0' in body and '1 apps · 1 goals · 1 assists' in body and '1 clean sheets' in body and 'Good team effort' in body;assert 'Demo winger' not in p.get('/teamhub') and 'Demo winger' not in n.get('/teamhub')
    m.post('hub-season',name='2027/28');assert 'Played 0 · Won 0' in m.get('/teamhub');m.post('hub-fixture',**{**fields,'season':3,'opponent':'Another club'});m.post('hub-status',fixture=2,status='abandoned');assert 'abandoned' in m.get('/teamhub');print('PASS squad, seasons, fixtures, result, stat edits and totals, clean sheets, awards, abandonment, season isolation, access control')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
