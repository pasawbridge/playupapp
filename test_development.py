from test_stage1b import *
class Development(unittest.TestCase):
 def test_career(self):
  with tempfile.TemporaryDirectory() as tmp:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':str(Path(tmp)/'db.sqlite3'),'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HTTPS':'0','PLAYUP_HOST':'127.0.0.1'}
   def launch():return subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   proc=launch()
   try:
    m,n,p,q=[Client(f'http://127.0.0.1:{port}') for _ in range(4)]
    for _ in range(100):
     try:m.get();break
     except OSError:time.sleep(.05)
    for cl,name,role in [(m,'manager','manager'),(n,'other','manager'),(p,'parent','parent'),(q,'otherparent','parent')]:cl.register(name+'@example.test',role)
    for cl,name in [(m,'manager'),(n,'other')]:
     cl.post('team',name='Demo '+name,age='U10',level=2);subprocess.run([sys.executable,'server.py','approve-team',name+'@example.test','2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    p.post('player',alias='Demo Player',age='U10',pos='Left winger');q.post('player',alias='Other Player',age='U10',pos='Left winger')
    for cl,name in [(m,'Player One'),(n,'Player Two')]:cl.post('hub-member',name=name,pos='Left winger');cl.post('hub-season',name='2026/27')
    def code(cl,mid):return re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',cl.post('com-link',expected=200,member=mid)).group(1)
    p.post('com-join',code=code(m,1));p.post('com-join',code=code(n,2));d=date.today().isoformat()
    for cl,sid in [(m,1),(n,2)]:
     cl.post('hub-fixture',season=sid,opponent='Demo opponents',day=d,kickoff='10:00',venue='Demo pitch',kind='League');cl.post('hub-result',fixture=sid,gf=2,ga=0,report='Example match');cl.post('hub-stat',fixture=sid,member=sid,goals=sid,assists=1,minutes=40,clean=0,coach=1,parent=0)
    assert '2 apps · 3 goals · 2 assists · 80 min' in p.get('/development');assert '3 goals' not in q.get('/development');p.post('dev-archive');assert '2 apps · 3 goals · 2 assists · 80 min' in p.get('/development')
    report=dict(member=1,season=1,title='Private progress',strengths='Passing <script>alert(1)</script>',focus='Use both feet',goals='Practise first touch')
    m.post('dev-report',**report);n.post('dev-report',expected=400,**report);p.post('dev-report',expected=400,**report);assert 'Private progress' not in p.get('/development');assert '&lt;script&gt;alert(1)&lt;/script&gt;' in m.get('/development');n.post('dev-release',expected=400,report=1,published=1);m.post('dev-release',report=1,published=1);assert 'Private progress' in p.get('/development') and 'Private progress' not in q.get('/development');m.post('dev-release',report=1,published=0);assert 'Private progress' not in p.get('/development');m.post('dev-release',report=1,published=1)
    award=dict(member=1,season=1,title='Tournament champions',kind='Trophy',day=d,note='Excellent team effort')
    m.post('dev-award',**award);m.post('dev-award',expected=400,**award);n.post('dev-award',expected=400,**award);assert 'Tournament champions' in p.get('/development');assert 'Tournament champions' in p.get('/development-print?kind=award&id=1');assert '1 apps · 1 goals' in p.get('/development-print?kind=season&member=1&season=1')
    def denied(cl,path):
     try:cl.get(path);raise AssertionError('Expected rejection '+path)
     except HTTPError as ex:assert ex.code==400,ex.code
    denied(q,'/development-print?kind=award&id=1');denied(n,'/development-print?kind=season&member=1&season=1');denied(p,'/training')
    m.post('dev-plan',title='Tuesday passing',objective='Improve movement');m.post('dev-drill',plan=1,preset='Passing gates');m.post('dev-drill',plan=1,preset='Custom',title='Finishing game',minutes=15,steps='Rotate safely');assert 'Total 25 min' in m.get('/training');assert 'Tuesday passing' not in n.get('/training');n.post('dev-drill',expected=400,plan=1,preset='Passing gates');m.post('dev-drill',expected=400,plan=1,preset='Custom',title='Bad duration',minutes=0,steps='Test');m.post('dev-remove-drill',plan=1,drill=2);assert 'Total 10 min' in m.get('/training')
    m.post('com-revoke',link=1);body=p.get('/development');assert '2 apps · 3 goals' in body and 'not live' in body and 'Private progress' not in body and 'Tournament champions' not in body;denied(p,'/development-print?kind=award&id=1')
    q.post('com-join',code=code(m,1));assert 'Private progress' not in q.get('/development') and 'Tournament champions' not in q.get('/development');denied(q,'/development-print?kind=award&id=1')
    proc.terminate();proc.wait();proc=launch()
    for _ in range(100):
     try:body=p.get('/development');break
     except OSError:time.sleep(.05)
    assert '2 apps · 3 goals' in body;assert 'Total 10 min' in m.get('/training');p.post('dev-forget',member=1,season=1);assert '1 apps · 2 goals' in p.get('/development');m.post('dev-delete-plan',plan=1);assert 'Tuesday passing' not in m.get('/training')
    print('PASS: two-team career totals, snapshot deduplication, report draft/release/withdraw, awards and printable records, training library/custom drills and totals, access restrictions, revoked access, reused squad slot isolation, restart persistence, deletion')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
