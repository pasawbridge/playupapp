from test_stage1b import Client,BASE,os,sys,tempfile,subprocess,time,socket,unittest,date,timedelta,re,HTTPError
import sqlite3
class IntegrationImprovements(unittest.TestCase):
 def test_improvements(self):
  with tempfile.TemporaryDirectory() as tmp:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   dbpath=str(__import__('pathlib').Path(tmp)/'db.sqlite3');env={**os.environ,'PLAYUP_DB':dbpath,'PLAYUP_TEST_CODE':'test-only-code','PLAYUP_HOST':'127.0.0.1','PORT':str(port),'PLAYUP_HTTPS':'0'}
   proc=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   try:
    url=f'http://127.0.0.1:{port}';p,q,m,n=[Client(url) for _ in range(4)]
    for _ in range(100):
     try:p.get();break
     except OSError:time.sleep(.05)
    def op(*a):return subprocess.check_output([sys.executable,'server.py',*a],cwd=BASE,env=env,text=True)
    for cl,tag,role in [(p,'p','parent'),(q,'q','parent'),(m,'m','manager'),(n,'n','manager')]:cl.register(tag+'@example.test',role)
    for cl,tag in [(p,'p'),(q,'q')]:cl.post('player',alias='Alias '+tag,age='U10',pos='Left winger');op('classify-player',tag+'@example.test','2')
    for cl,tag in [(m,'m'),(n,'n')]:cl.post('team',name='Team '+tag,age='U10',level=2);op('approve-team',tag+'@example.test','2')
    m.post('hub-member',name='Roster p',pos='Left winger');m.post('hub-season',name='2026/27');code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=1)).group(1);p.post('com-join',code=code)
    today=date.today().isoformat();d=(date.today()+timedelta(days=2)).isoformat();d2=(date.today()+timedelta(days=3)).isoformat()
    m.post('hub-fixture',season=1,opponent='History',day=today,kickoff='09:00',venue='Example',kind='League');m.post('hub-result',fixture=1,gf=1,ga=0,report='Match');m.post('hub-stat',fixture=1,member=1,goals=1,assists=0,minutes=40,clean=0,coach=0,parent=0)
    m.post('com-event',title='Training',kind='Training',day=d,start='10:00',end='11:00',venue='Demo');p.post('availability',day=d,area='Liverpool',start='09:00',end='15:00');n.post('vacancy',day=d,kickoff='10:30',area='Liverpool',pos='Any',sos=0,permission=1);n.post('invite',expected=400,vacancy=1,player=1)
    n.post('vacancy',day=d,kickoff='12:00',area='Liverpool',pos='Any',sos=0,permission=1);n.post('invite',vacancy=2,player=1);p.post('accept',id=1);assert 'Guest appearance: Alias p' in p.get('/calendar') and 'Guest appearance: Alias p' in n.get('/calendar');assert 'Guest appearance: Alias p' not in q.get('/calendar') and 'Guest appearance: Alias p' not in m.get('/calendar')
    p.post('recruit-player',area='Liverpool',active=1);n.post('recruit-team',area='Liverpool',active=1,pos='Any');n.post('trial-send',player=1,day=d,kickoff='12:00');p.post('trial-answer',expected=400,id=1,answer='accepted');p.post('cancel',id=1);assert 'Guest appearance: Alias p' not in p.get('/calendar');p.post('trial-answer',id=1,answer='accepted');assert 'Training trial: Alias p' in p.get('/calendar');assert 'Training trial: Alias p' not in q.get('/calendar');n.post('invite',expected=400,vacancy=2,player=1)
    m.post('friendly-post',day=d2,kickoff='10:00',area='Liverpool',format='7v7');n.post('friendly-send',id=1);m.post('friendly-answer',id=1,answer='accepted');assert 'Team m v Team n' in p.get('/calendar') and 'Team m v Team n' in n.get('/calendar') and 'Team m v Team n' not in q.get('/calendar')
    print('PASS: accepted guest, trial and friendly calendar entries; cancellation; parent/manager scope; training and identical-start conflict checks')
    q.post('trial-answer',id=1,answer='cancelled',expected=400);p.post('trial-answer',id=1,answer='cancelled');assert 'Training trial: Alias p' not in p.get('/calendar');n.post('trial-send',player=1,day=d,kickoff='12:00');p.post('trial-answer',id=2,answer='accepted');n.post('trial-answer',id=2,answer='cancelled')
    n.post('friendly-answer',id=1,answer='cancelled');assert 'Team m v Team n' not in p.get('/calendar');n.post('friendly-send',id=1);m.post('com-event',title='Conflict',kind='Training',day=d2,start='09:30',end='11:00',venue='Demo');m.post('friendly-answer',id=1,answer='accepted',expected=400);m.post('com-event-status',event=2,status='cancelled');m.post('friendly-answer',id=1,answer='accepted');m.post('friendly-answer',id=1,answer='cancelled');assert 'Team m v Team n' not in p.get('/calendar');print('PASS: accepted trial and friendly cancellation by either party, private access, calendar removal, rebooking and team conflict protection')
    # Complete a new guest appearance today through normal authenticated endpoints.
    p.post('availability',day=today,area='Liverpool',start='10:00',end='16:00');n.post('vacancy',day=today,kickoff='12:00',area='Liverpool',pos='Any',sos=0,permission=1);n.post('invite',vacancy=3,player=1);p.post('accept',id=2);n.post('complete',id=2);n.post('guest-stat',id=2,goals=2,assists=1,minutes=35);m.post('guest-stat',expected=400,id=2,goals=1,assists=1,minutes=35);p.post('guest-stat',expected=400,id=2,goals=1,assists=1,minutes=35);assert '1 completed guest appearances · 2 goals · 1 assists · 35 minutes' in p.get('/development');assert '2 goals · 1 assists · 35 minutes' not in q.get('/development');assert '1 apps · 1 goals' in p.get('/development')
    m.post('com-revoke',link=1);assert '1 apps · 1 goals' in p.get('/development') and 'not live' in p.get('/development');assert 'History' not in p.get('/calendar');assert '2 goals · 1 assists · 35 minutes' in p.get('/development');print('PASS: separate guest statistics, permissions, automatic career snapshot without manual save, private access withdrawal')
    p.post('safety-report',category='Harassment',detail='Fictional safety case');assert 'Harassment · open' in p.get('/safety');assert 'Harassment · open' not in q.get('/safety');assert 'Fictional safety case' in op('safety-list');op('safety-close','1');assert 'Harassment · closed' in p.get('/safety');print('PASS: private safety reports and operator closure')
    # Real generated image payloads (no child names) for both templates.
    with m.op.open(url+'/matchgraphic?fixture=1&kind=result&file=png') as r:a=r.read()
    with m.op.open(url+'/matchgraphic?fixture=1&kind=result&file=png&template=bold') as r:b=r.read()
    assert a.startswith(b'\x89PNG') and b.startswith(b'\x89PNG') and a!=b;print('PASS: distinct classic and bold graphic exports')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
