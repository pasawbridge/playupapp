from test_stage1b import *
import sqlite3
class Ecosystem(unittest.TestCase):
 def test_tournaments_and_bookings(self):
  with tempfile.TemporaryDirectory() as tmp:
   db=str(Path(tmp)/'eco.sqlite3')
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':db,'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HOST':'127.0.0.1','PLAYUP_HTTPS':'0'}
   def launch():return subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   proc=launch();url=f'http://127.0.0.1:{port}'
   def read(q):
    with sqlite3.connect(db) as c:c.row_factory=sqlite3.Row;return c.execute(q).fetchall()
   try:
    teams=[Client(url) for _ in range(7)];p,ref,pitch=[Client(url) for _ in range(3)]
    for _ in range(100):
     try:p.get();break
     except OSError:time.sleep(.05)
    for i,t in enumerate(teams):
     email=f't{i}@example.test';t.register(email,'manager');t.post('team',name=f'Demo team {i}',age='U10',level=2 if i<6 else 3);subprocess.run([sys.executable,'server.py','approve-team',email,str(2 if i<6 else 3)],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    m=teams[0];p.register('p@example.test','parent');p.post('player',alias='Demo child',age='U10',pos='Left winger');m.post('hub-member',name='Roster child',pos='Left winger');code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=1)).group(1);p.post('com-join',code=code)
    today=date.today().isoformat();m.post('eco-create',name='Demo cup',age='U10',level=2,area='Liverpool',day=today,start='09:00',duration=15,capacity=6,groups=2,fee='25.00');assert 'Demo cup' in teams[1].get('/ecosystem?area=Liverpool');assert 'Demo cup' not in teams[1].get('/ecosystem?area=London');assert 'Demo cup' not in p.get('/ecosystem')
    teams[6].post('eco-enter',expected=400,tournament=1);p.post('eco-enter',expected=400,tournament=1)
    for t in teams[:6]:t.post('eco-enter',tournament=1)
    m.post('eco-enter',expected=400,tournament=1);teams[1].post('eco-entry',expected=400,tournament=1,entry=1,state='accepted');m.post('eco-draw',expected=400,tournament=1)
    for i in range(1,7):m.post('eco-entry',tournament=1,entry=i,state='accepted')
    m.post('eco-draw',tournament=1);m.post('eco-draw',expected=400,tournament=1);assert len(read('SELECT * FROM eco_game'))==6;assert 'Demo cup' in p.get('/calendar');assert 'Group A' in teams[1].get('/ecosystem');m.post('eco-knockout',expected=400,tournament=1)
    for g in read('SELECT * FROM eco_game'):
     teams[1].post('eco-score',expected=400,tournament=1,game=g['id'],home=2,away=0);m.post('eco-score',tournament=1,game=g['id'],home=0,away=0)
    m.post('eco-knockout',expected=400,tournament=1)
    for g in read('SELECT * FROM eco_game'):m.post('eco-score',tournament=1,game=g['id'],home=2,away=0)
    m.post('eco-knockout',tournament=1);assert len(read("SELECT * FROM eco_game WHERE stage='Semi-final'"))==2
    for g in read("SELECT * FROM eco_game WHERE stage='Semi-final'"):
     m.post('eco-score',expected=400,tournament=1,game=g['id'],home=1,away=1,winner=999);m.post('eco-score',tournament=1,game=g['id'],home=1,away=1,winner=g['home'])
    m.post('eco-knockout',tournament=1);g=read("SELECT * FROM eco_game WHERE stage='Final'")[0];m.post('eco-score',tournament=1,game=g['id'],home=2,away=1);m.post('eco-knockout',tournament=1);assert len(read('SELECT * FROM eco_award'))==1;assert 'Champions: Demo team 0' in m.get('/ecosystem');assert 'Demo cup – champions' in m.get('/ecosystem');m.post('eco-knockout',expected=400,tournament=1)
    ref.register('ref@example.test','manager');pitch.register('pitch@example.test','manager');slot=dict(kind='Referee',name='Demo official',detail='Self-declared qualification',area='Liverpool',day=today,start='14:00',end='15:00',fee='30.00');ref.post('eco-service',**slot);ref.post('eco-service',**{**slot,'name':'Overlapping official','start':'14:30','end':'15:30'});pitch.post('eco-service',**{**slot,'kind':'Pitch','name':'Demo 7v7 pitch','detail':'7v7 grass','fee':'45.50'})
    assert 'Demo 7v7 pitch' in m.get('/ecosystem?kind=Pitch&detail=7v7&max_fee=46');assert 'Demo 7v7 pitch' not in m.get('/ecosystem?kind=Pitch&detail=7v7&max_fee=40');assert 'Demo 7v7 pitch' not in m.get('/ecosystem?kind=Pitch&detail=11v11');print('PASS: fee and service detail filters')
    m.post('eco-request',service=1);teams[1].post('eco-request',service=1);teams[2].post('eco-decision',expected=400,booking=1,state='accepted');ref.post('eco-decision',booking=1,state='accepted');ref.post('eco-decision',expected=400,booking=2,state='accepted');assert read('SELECT state FROM eco_booking WHERE id=2')[0]['state']=='withdrawn';teams[1].post('eco-request',service=2);ref.post('eco-decision',expected=400,booking=3,state='accepted')
    m.post('eco-request',service=3);pitch.post('eco-decision',booking=4,state='accepted');assert 'Demo 7v7 pitch' in m.get('/calendar');assert 'Pitch booking' in p.get('/calendar') and 'Demo official' not in p.get('/calendar');assert '£45.50' in m.get('/finance') and 'Net recorded cash £0.00' in m.get('/finance');teams[1].post('eco-expense',expected=400,booking=4);m.post('eco-expense',booking=4);m.post('eco-expense',expected=400,booking=4);assert 'Net recorded cash −£45.50' in m.get('/finance');m.post('eco-cancel',expected=400,booking=4);ref.post('eco-cancel',booking=1);assert 'Demo official' not in m.get('/calendar');ref.post('eco-decision',booking=3,state='accepted');assert 'Overlapping official' in teams[1].get('/calendar')
    proc.terminate();proc.wait();proc=launch()
    for _ in range(100):
     try:body=m.get('/ecosystem');break
     except OSError:time.sleep(.05)
    assert 'Demo cup – champions' in body and 'Net recorded cash −£45.50' in m.get('/finance')
    print('PASS: age/level and ownership checks, group schedule, standings, tie protection, semifinals, shootouts, champion trophy, booking request/accept/cancel, provider overlaps, competing request withdrawal, linked calendar, agreed fee vs paid expense, duplicate payment and persistence')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
