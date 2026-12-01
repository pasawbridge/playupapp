from test_stage1b import *
import sqlite3
class Expanded(unittest.TestCase):
 def test_extended(self):
  with tempfile.TemporaryDirectory() as tmp:
   dbpath=str(Path(tmp)/'db.sqlite3')
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':dbpath,'PLAYUP_TEST_CODE':'test-only-code','PLAYUP_HOST':'127.0.0.1','PORT':str(port),'PLAYUP_HTTPS':'0'}
   server=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   try:
    url=f'http://127.0.0.1:{port}'; p,q,m,n,outsider=[Client(url) for _ in range(5)]
    for _ in range(100):
     try:p.get();break
     except OSError:time.sleep(.05)
    for client,email,role in [(p,'p','parent'),(q,'q','parent'),(m,'m','manager'),(n,'n','manager'),(outsider,'o','parent')]:client.register(email+'@example.test',role)
    def op(*a):subprocess.run([sys.executable,'server.py',*a],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    for client,name in [(p,'Player A'),(q,'Player B')]:client.post('player',alias=name,age='U10',pos='Left winger')
    for client,name in [(m,'Club A'),(n,'Club B')]:client.post('team',name=name,age='U10',level=2)
    for a in ['p','q']:op('classify-player',a+'@example.test','2')
    for a in ['m','n']:op('approve-team',a+'@example.test','2')
    d=(date.today()+timedelta(days=1)).isoformat(); fields=dict(day=d,kickoff='10:00',area='Liverpool',pos='Left winger',sos='1',permission='1')
    for client in [p,q]:client.post('availability',day=d,area='Liverpool',start='09:00',end='15:00')
    m.post('vacancy',**fields);m.post('invite',vacancy=1,player=1);m.post('invite',vacancy=1,player=2)
    p.post('accept',id=1);q.post('accept',expected=400,id=2);assert 'withdrawn' in q.get('/inbox');m.post('cancel',id=1);m.post('invite',vacancy=1,player=2);q.post('accept',id=2);assert 'confirmed' in q.get('/inbox');print('PASS vacancy capacity, withdrawal, reopening and re-invitation')
    p.post('add-profile',name='Second child',age='U11',pos='Defender');assert 'Second child' in p.get();p.post('select-profile',expected=400,id=2);p.post('select-profile',id=1);m.post('add-profile',name='Second team',age='U11',level=2);assert 'Second team' in m.get();m.post('select-profile',expected=400,id=2);m.post('select-profile',id=1);print('PASS multiple profiles, switching, cross-account isolation')
    p.post('recruit-player',area='Liverpool',active='1');m.post('recruit-team',area='Liverpool',pos='Left winger',active='1');assert 'Club A' in p.get('/transfer');assert 'Player A' in m.get('/transfer');m.post('trial-send',player=1,day=d,kickoff='11:00');outsider.post('trial-answer',expected=400,id=1,answer='accepted');p.post('trial-answer',id=1,answer='accepted');assert 'accepted' in m.get('/transfer');print('PASS recruitment opt-in, trial invite, acceptance, permissions')
    m.post('friendly-post',day=d,kickoff='11:00',area='Liverpool',format='7v7');assert 'Club A' in n.get('/friendlies');n.post('friendly-send',id=1);n.post('friendly-answer',expected=400,id=1,answer='accepted');m.post('friendly-answer',id=1,answer='accepted');assert 'accepted' in n.get('/friendlies');n.post('friendly-post',expected=400,day=d,kickoff='12:00',area='Liverpool',format='7v7');print('PASS friendly posting, request, host acceptance and booking lock')
    # Historical fictional completed matches are seeded, but all assessments use authenticated HTTP.
    coaches=[]
    for j in range(6):
     z=Client(url);z.register(f'coach{j}@example.test','manager');z.post('team',name=f'Coach {j}',age='U10',level=4);op('approve-team',f'coach{j}@example.test','4');coaches.append(z)
    def evidence_cycle(tier,offset):
     ids=[]
     with sqlite3.connect(dbpath) as c:
      for j in range(6):
       tid=c.execute('SELECT t.id FROM team t JOIN account a ON a.id=t.manager_id WHERE a.email=?',(f'coach{j}@example.test',)).fetchone()[0]; day=(date.today()-timedelta(days=offset+j)).isoformat(); vid=c.execute('INSERT INTO vacancy(team_id,day,kickoff,area,pos,open) VALUES(?,?,?,?,?,0)',(tid,day,'10:00','Liverpool','Any')).lastrowid; iid=c.execute("INSERT INTO invitation(player_id,vacancy_id,sender,status) VALUES(1,?,'manager','completed')",(vid,)).lastrowid;ids.append(iid)
     for j,z in enumerate(coaches):
      z.post('assess',id=ids[j],level=tier)
      if j==0:z.post('assess',expected=400,id=ids[j],level=tier)
      if j==2:assert 'Provisional '+['Low','Mid','Mid+','High','High+'][tier] in p.get()
     with sqlite3.connect(dbpath) as c:assert c.execute('SELECT level FROM player WHERE id=1').fetchone()[0]==tier
    evidence_cycle(3,10);evidence_cycle(1,30);assert 'Confirmed Mid' in p.get();print('PASS three/six upward and downward ratings, duplicate assessment rejection and automatic confirmation')
   finally:server.terminate();server.wait()
if __name__=='__main__':unittest.main()
