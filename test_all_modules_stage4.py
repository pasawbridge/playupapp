from test_stage1b import *
import sqlite3
class FullStage4(unittest.TestCase):
 def test_one_database(self):
  with tempfile.TemporaryDirectory() as tmp:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':str(Path(tmp)/'combined.sqlite3'),'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HTTPS':'0','PLAYUP_HOST':'127.0.0.1'}
   def launch():return subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   proc=launch()
   try:
    m,n,p,cl=[Client(f'http://127.0.0.1:{port}') for _ in range(4)]
    for _ in range(100):
     try:m.get();break
     except OSError:time.sleep(.05)
    for c,name,role in [(m,'home','manager'),(n,'guest','manager'),(p,'parent','parent'),(cl,'club','manager')]:c.register(name+'@example.test',role)
    for c,name in [(m,'home'),(n,'guest')]:
     c.post('team',name='Demo '+name,age='U10',level=2);subprocess.run([sys.executable,'server.py','approve-team',name+'@example.test','2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    p.post('player',alias='Demo winger',age='U10',pos='Left winger');subprocess.run([sys.executable,'server.py','classify-player','parent@example.test','2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    m.post('hub-member',name='Home winger',pos='Left winger');m.post('hub-season',name='2026/27')
    code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=1)).group(1);p.post('com-join',code=code)
    d=(date.today()+timedelta(days=2)).isoformat();today=date.today().isoformat()
    m.post('hub-fixture',season=1,opponent='Historic rivals',day=today,kickoff='10:00',venue='Home pitch',kind='League');m.post('hub-result',fixture=1,gf=2,ga=0,report='Combined match report');m.post('hub-stat',fixture=1,member=1,goals=2,assists=0,minutes=40,clean=0,coach=1,parent=1)
    assert '1 apps · 2 goals' in m.get('/teamhub');assert 'Historic rivals' in p.get('/calendar');print('PASS: same linked squad supports fixture, result, statistics and parent calendar')
    m.post('com-event',title='Home training',kind='Training',day=d,start='17:00',end='18:00',venue='Home pitch');m.post('com-poll',title='Home availability',day=d);p.post('com-vote',poll=1,link=1,answer='Yes');m.post('com-message',link=1,body='Combined private message');assert 'Yes 1' in m.get('/calendar') and 'Home training' in p.get('/calendar') and 'Combined private message' in p.get('/messages')
    m.post('fin-charge',member=1,title='Combined subs',category='Team subs',due=d,amount='20.00');m.post('fin-payment',charge=1,amount='7.50',day=today,note='Received');assert '£12.50 outstanding' in p.get('/finance');assert 'Combined subs' not in n.get('/finance');print('PASS: same parent link supports calendar, poll, private message and private part-paid balance')
    cl.post('club-create',name='Combined club');code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',cl.post('club-code',expected=200,club=1)).group(1);m.post('club-join',code=code);cl.post('club-approve',membership=1);assert 'Net recorded cash £7.50' in cl.get('/clubs');assert 'Combined subs' not in cl.get('/clubs');assert 'Combined private message' not in cl.get('/messages');print('PASS: club aggregates finance without access to private parent details')
    p.post('availability',day=d,area='Liverpool',start='09:00',end='15:00');n.post('vacancy',day=d,kickoff='10:00',area='Liverpool',pos='Left winger',sos='1',permission='1');n.post('invite',vacancy=1,player=1);p.post('accept',id=1);assert 'confirmed' in p.get('/inbox');assert 'Home training' in p.get('/calendar');print('PASS: guest market booking coexists with linked squad, finances and calendar')
    # Existing limitation: guest market does not import bookings into calendar.
    assert 'Guest appearance:' in p.get('/calendar') and 'Demo guest' in p.get('/calendar');print('PASS: accepted guest booking imported into calendar')
    # Add Stage 3 to the same database as all prior modules.
    for i in range(2,7):m.post('hub-member',name='Match alias '+str(i),pos='Goalkeeper' if i==2 else 'Left winger')
    m.post('hub-fixture',season=1,opponent='Matchday combined rivals',day=today,kickoff='12:00',venue='Home pitch',kind='Friendly')
    m.post('md-setup',fixture=2,format='5v5',shape='2-1-1',duration=40,**{'slot'+str(i):i+1 for i in range(5)})
    m.post('md-start',fixture=2);m.post('md-event',fixture=2,minute=10,kind='goal',member=3,other=4);m.post('md-event',fixture=2,minute=20,kind='sub',member=3,other=6);m.post('md-finish',fixture=2,minute=40)
    assert 'Played 2 · Won 2' in m.get('/teamhub') and 'Matchday combined rivals' in p.get('/calendar')
    m.post('md-poll',fixture=2);p.post('md-vote',fixture=2,member=3);m.post('md-close',fixture=2,member=3)
    assert '1–0' in m.get('/matchday') and '1 – 0' in m.get('/matchgraphic?fixture=2&kind=result')
    print('PASS: Stage 3 live result, substitutions, stats, voting, graphics and calendar work with the prior modules on one database')
    with sqlite3.connect(env['PLAYUP_DB']) as db:
     actual=db.execute('SELECT member_id,clean FROM hub_stat WHERE fixture_id=2 AND clean=1').fetchall()
     assert actual==[(1,1)],actual
     print('PASS: clean sheet follows selected matchday goalkeeper, not profile position')
    m.post('hub-stat',fixture=2,member=1,goals=0,assists=0,minutes=40,clean=1,coach=0,parent=0)
    m.post('hub-stat',expected=400,fixture=2,member=2,goals=0,assists=0,minutes=40,clean=1,coach=0,parent=0)
    print('PASS: manual clean-sheet edit honours matchday goalkeeper role')
    # Stage 4 uses actual matchday-generated totals from the preceding workflow.
    assert '2 apps · 2 goals · 0 assists · 80 min · 1 clean sheets' in p.get('/development')
    p.post('dev-archive');assert '2 apps · 2 goals · 0 assists · 80 min' in p.get('/development')
    m.post('dev-report',member=1,season=1,title='Cross-module progress',strengths='Goalkeeping',focus='Passing',goals='Practise distribution')
    assert 'Cross-module progress' not in p.get('/development')
    m.post('dev-release',report=1,published=1);assert 'Cross-module progress' in p.get('/development')
    m.post('dev-award',member=1,season=1,title='Combined award',kind='Medal',day=today,note='Test award')
    assert 'Combined award' in p.get('/development-print?kind=award&id=1')
    m.post('dev-plan',title='Combined training plan',objective='Distribution');m.post('dev-drill',plan=1,preset='Passing gates');assert 'Total 10 min' in m.get('/training')
    # Change an existing match record, confirm live totals override the snapshot.
    m.post('hub-stat',fixture=1,member=1,goals=1,assists=1,minutes=40,clean=0,coach=1,parent=1)
    assert '2 apps · 1 goals · 1 assists · 80 min' in p.get('/development')
    p.post('dev-archive')
    print('PASS: matchday-generated stats feed the parent passport; live edits override saved snapshots; reports, awards and training plans coexist with all prior modules')
    proc.terminate();proc.wait();proc=launch()
    for _ in range(100):
     try:body=p.get('/messages');break
     except OSError:time.sleep(.05)
    assert 'Combined private message' in body and '£12.50 outstanding' in p.get('/finance') and 'confirmed' in p.get('/inbox') and '2 apps · 1 goals' in m.get('/teamhub') and 'Net recorded cash £7.50' in cl.get('/clubs');print('PASS: all modules retain records after server restart on same database')
    assert '1–0' in m.get('/matchday'); print('PASS: matchday state persists after restart')
    assert '2 apps · 1 goals · 1 assists · 80 min' in p.get('/development') and 'Combined award' in p.get('/development') and 'Total 10 min' in m.get('/training')
    p.post('com-revoke',link=1);assert 'Combined private message' not in p.get('/messages') and 'Combined subs' not in p.get('/finance') and 'Home training' not in p.get('/calendar');assert 'confirmed' in p.get('/inbox');print('PASS: membership revocation blocks team calendar, messaging, finance; independent guest booking remains')
    body=p.get('/development');assert '2 apps · 1 goals · 1 assists · 80 min' in body and 'not live' in body and 'Cross-module progress' not in body and 'Combined award' not in body
    assert 'confirmed' in p.get('/inbox')
    print('PASS: restart preserves passport, awards and training; revocation preserves saved career totals but removes live reports and awards while independent guest booking remains')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
