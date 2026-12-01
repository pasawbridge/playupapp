from test_stage1b import *
import sqlite3
class Community(unittest.TestCase):
 def test_community(self):
  with tempfile.TemporaryDirectory() as tmp:
   db=str(Path(tmp)/'community.sqlite3')
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':db,'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HOST':'127.0.0.1','PLAYUP_HTTPS':'0'}
   def launch():return subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   proc=launch();url=f'http://127.0.0.1:{port}'
   def read(q):
    with sqlite3.connect(db) as c:c.row_factory=sqlite3.Row;return c.execute(q).fetchall()
   try:
    m,p,sponsor,coach,other=[Client(url) for _ in range(5)]
    for _ in range(100):
     try:m.get();break
     except OSError:time.sleep(.05)
    for x,n,role in [(m,'manager','manager'),(p,'parent','parent'),(sponsor,'sponsor','manager'),(coach,'coach','manager'),(other,'other','manager')]:x.register(n+'@example.test',role)
    m.post('team',name='Demo team',age='U10',level=2);subprocess.run([sys.executable,'server.py','approve-team','manager@example.test','2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    def publish(x,k,title,n=0,expected=303):x.post('community-publish',expected=expected,kind=k,title=title,area='Liverpool',detail='Fictional listing',amount=str(n))
    publish(p,'Sponsorship wanted','Invalid team',500,400);publish(m,'Sponsorship wanted','Kit sponsorship',500);assert 'Kit sponsorship' in sponsor.get('/community?kind=Sponsorship+wanted&area=Liverpool');assert 'Kit sponsorship' not in coach.get('/community?area=London');sponsor.post('community-request',listing=1);sponsor.post('community-request',listing=1,expected=400);other.post('community-request',listing=1);other.post('community-decision',request=1,state='accepted',expected=400);m.post('community-decision',request=1,state='accepted');assert read('SELECT state FROM community_request WHERE id=2')[0]['state']=='withdrawn';assert 'Request #1' not in other.get('/community');m.post('community-income',request=1,expected=400);m.post('community-complete',request=1);sponsor.post('community-income',request=1,expected=400);assert 'Net recorded cash £0.00' in m.get('/finance');m.post('community-income',request=1);m.post('community-income',request=1,expected=400);assert 'Net recorded cash £500.00' in m.get('/finance')
    publish(sponsor,'Sponsorship offered','Local sponsor offer',250);p.post('community-request',listing=2,expected=400);m.post('community-request',listing=2);sponsor.post('community-decision',request=3,state='accepted');sponsor.post('community-complete',request=3);m.post('community-income',request=3);assert 'Net recorded cash £750.00' in m.get('/finance')
    publish(p,'Equipment donation','Free boots',5,400);publish(p,'Equipment donation','Free boots');m.post('community-request',listing=3);coach.post('community-request',listing=3);p.post('community-decision',request=4,state='accepted');p.post('community-decision',request=5,state='accepted',expected=400);m.post('community-cancel',request=4);assert read('SELECT state FROM community_listing WHERE id=3')[0]['state']=='open';coach.post('community-request',listing=3);p.post('community-decision',request=6,state='accepted');p.post('community-complete',request=6);assert 'Free boots' not in sponsor.get('/community');publish(p,'Equipment sale','Training cones',0,400);publish(p,'Equipment sale','Training cones',12.50);m.post('community-request',listing=4);p.post('community-close',listing=4);assert read('SELECT state FROM community_request WHERE id=7')[0]['state']=='withdrawn'
    publish(m,'Coach vacancy','Assistant coach');p.post('community-request',listing=5,expected=400);coach.post('community-request',listing=5);m.post('community-decision',request=8,state='accepted');m.post('community-complete',request=8);publish(coach,'Coach available','Volunteer coach');m.post('community-request',listing=6);coach.post('community-decision',request=9,state='accepted');assert 'Request #9' in m.get('/community') and 'Request #9' not in other.get('/community');assert 'Volunteer coach' not in p.get('/community');assert len(read('SELECT * FROM fin_entry'))==2
    proc.terminate();proc.wait();proc=launch()
    for _ in range(100):
     try:body=m.get('/community');break
     except OSError:time.sleep(.05)
    assert 'Kit sponsorship' in body and 'Net recorded cash £750.00' in m.get('/finance');print('PASS: six listing types, role checks, filters, private requests, duplicate request prevention, competing requests, cancellation/reopening, completion, explicit sponsorship income both directions, duplicate income prevention, persistence')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
