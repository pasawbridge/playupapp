from test_stage1b import *
import sqlite3
class Opportunities(unittest.TestCase):
 def test_opportunities_and_sites(self):
  with tempfile.TemporaryDirectory() as tmp:
   db=str(Path(tmp)/'test.sqlite3')
   with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':db,'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HOST':'127.0.0.1','PLAYUP_HTTPS':'0'}
   def launch():return subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   proc=launch();url=f'http://127.0.0.1:{port}'
   def op(*args):subprocess.run([sys.executable,'server.py',*args],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
   def status(cl,path,expected):
    try:cl.get(path);code=200
    except HTTPError as ex:code=ex.code
    assert code==expected,(path,code)
   try:
    o,m,p,q,anon=[Client(url) for _ in range(5)]
    for _ in range(100):
     try:o.get();break
     except OSError:time.sleep(.05)
    for cl,n,role in [(o,'organiser','manager'),(m,'manager','manager'),(p,'parent','parent'),(q,'other','parent')]:cl.register(n+'@example.test',role)
    m.post('team',name='Private Squad Name',age='U10',level=2);op('approve-team','manager@example.test','2');p.post('player',alias='Private Child Name',age='U10',pos='Left winger');q.post('player',alias='Another Child',age='U10',pos='Defender')
    d=(date.today()+timedelta(days=4)).isoformat();end=(date.today()+timedelta(days=5)).isoformat()
    def publish(cl,kind,title,cap=2,age='U10',amount='0',expected=303):cl.post('opp-publish',kind=kind,title=title,area='Liverpool',detail='Fictional offer',age=age,day=d,end_day=end,capacity=cap,amount=amount,expected=expected)
    publish(p,'Holiday camp','Not allowed',expected=400);publish(o,'Football trip','Demo trip',cap=8,amount='35.50');publish(o,'Holiday camp','Demo camp',cap=1);publish(o,'Academy trial','Demo academy');publish(o,'Development session','Demo development');publish(o,'Grassroots discount','Demo discount',age='All ages');publish(o,'Holiday camp','Wrong age',age='U11')
    assert 'Demo academy' not in p.get('/opportunities');p.post('opp-request',listing=3,places=1,expected=400);op('approve-opportunity','3');op('approve-opportunity','4');assert 'Demo academy' in p.get('/opportunities?kind=Academy+trial&area=Liverpool&age=U10');assert 'Demo camp' not in p.get('/opportunities?area=London');p.post('opp-request',listing=6,places=1,expected=400)
    p.post('opp-request',listing=1,places=1,expected=400);m.post('opp-request',listing=1,places=9,expected=400);m.post('opp-request',listing=1,places=8);o.post('opp-decide',request=1,state='accepted');p.post('opp-request',listing=2,places=1);q.post('opp-request',listing=2,places=1);p.post('opp-request',listing=2,places=1,expected=400);q.post('opp-decide',request=2,state='accepted',expected=400);o.post('opp-decide',request=2,state='accepted');o.post('opp-decide',request=3,state='accepted',expected=400);assert 'Request #2' not in q.get('/opportunities');assert 'Private Child Name' not in o.get('/opportunities');o.post('opp-close',listing=2,expected=400);p.post('opp-cancel',request=2);o.post('opp-decide',request=3,state='accepted');p.post('opp-request',listing=3,places=1);o.post('opp-decide',request=4,state='accepted');p.post('opp-request',listing=4,places=1);m.post('opp-request',listing=5,places=1);o.post('opp-close',listing=4);assert 'withdrawn' in p.get('/opportunities');assert 'Net recorded cash £0.00' in m.get('/finance')
    assert 'Demo trip' in m.get('/calendar') and 'Demo academy' in p.get('/calendar') and 'Demo camp' in q.get('/calendar');assert 'Demo camp' not in p.get('/calendar') and 'Demo trip' not in p.get('/calendar') and 'Demo discount' not in m.get('/calendar');assert 'Date range to '+end in p.get('/calendar');q.post('opp-cancel',request=3);assert 'Demo camp' not in q.get('/calendar');print('PASS: accepted opportunities in scoped calendars and cancellation removal, discounts excluded')
    # Multi-child requests are distinct but organizer receives no child identity.
    p.post('add-profile',name='Second Private Child',age='U10',pos='Defender');p.post('select-profile',id=3);p.post('opp-request',listing=3,places=1);assert 'Second Private Child' not in o.get('/opportunities');o.post('opp-decide',request=7,state='accepted')
    m.post('club-create',name='Fictional Club');code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('club-code',club=1,expected=200)).group(1);m.post('club-join',code=code);m.post('club-approve',membership=1)
    fields=dict(club=1,slug='fictional-club',area='Liverpool',about='Welcome <script>bad()</script>',colour='Blue');o.post('site-save',expected=400,**fields);m.post('site-save',**fields);status(anon,'/club-site/fictional-club',404);status(o,'/club-preview?slug=fictional-club',404);body=m.get('/club-preview?slug=fictional-club');assert 'U10' in body and '&lt;script&gt;' in body and '<script>bad()' not in body and 'Private Squad Name' not in body
    m.post('site-publish',club=1,expected=400);m.post('site-publish',club=1,consent=1);body=anon.get('/club-site/fictional-club');assert 'Fictional Club' in body and 'Private Child Name' not in body and 'Private Squad Name' not in body and 'csrf' not in body and 'noindex' in body;o.post('site-hide',club=1,expected=400);m.post('site-save',**{**fields,'about':'Revised'});status(anon,'/club-site/fictional-club',404);m.post('site-publish',club=1,consent=1)
    proc.terminate();proc.wait();proc=launch()
    for _ in range(100):
     try:body=anon.get('/club-site/fictional-club');break
     except OSError:time.sleep(.05)
    assert 'Revised' in body and 'accepted' in p.get('/opportunities');m.post('site-hide',club=1);status(anon,'/club-site/fictional-club',404)
    print('PASS: five opportunity types, filters, approval, capacity, cancellation, role/age checks, multi-child privacy, no ledger charges, club owner controls, draft/preview/publish/edit/unpublish, HTML escaping, public field minimisation, persistence')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
