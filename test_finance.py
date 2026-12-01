from test_stage1b import *
class Finance(unittest.TestCase):
 def test_finances_and_clubs(self):
  with tempfile.TemporaryDirectory() as tmp:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':str(Path(tmp)/'finance.sqlite3'),'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HOST':'127.0.0.1','PLAYUP_HTTPS':'0'}
   def launch():return subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   proc=launch()
   try:
    m,n,p,q,cl=[Client(f'http://127.0.0.1:{port}') for _ in range(5)]
    for _ in range(100):
     try:m.get();break
     except OSError:time.sleep(.05)
    for c,name,role in [(m,'m','manager'),(n,'n','manager'),(p,'p','parent'),(q,'q','parent'),(cl,'club','manager')]:c.register(name+'@example.test',role)
    for c,name in [(m,'m'),(n,'n')]:
     c.post('team',name='Demo '+name,age='U10',level=2);subprocess.run([sys.executable,'server.py','approve-team',name+'@example.test','2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    p.post('player',alias='Player A',age='U10',pos='Left winger');q.post('player',alias='Player B',age='U10',pos='Left winger')
    m.post('hub-member',name='Private A',pos='Left winger');m.post('hub-member',name='Private B',pos='Left winger');n.post('hub-member',name='Other slot',pos='Left winger')
    def code(member):return re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=member)).group(1)
    p.post('com-join',code=code(1));q.post('com-join',code=code(2));d=date.today().isoformat();fields=dict(member=1,title='December subs',category='Team subs',due=d,amount='20.00')
    m.post('fin-charge',**fields);m.post('fin-charge',expected=400,**fields);n.post('fin-charge',expected=400,**fields);p.post('fin-charge',expected=400,**fields);m.post('fin-charge',expected=400,**{**fields,'amount':'1.001'});m.post('fin-charge',expected=400,**{**fields,'amount':'-2'});m.post('fin-charge',**{**fields,'member':2,'title':'Private tournament','amount':'10.00','category':'Tournament fees'})
    assert 'December subs' in p.get('/finance') and 'Private tournament' not in p.get('/finance');assert 'December subs' not in q.get('/finance') and 'Private tournament' in q.get('/finance');assert 'December subs' not in n.get('/finance')
    pay=dict(charge=1,amount='7.50',day=d,note='Test received');m.post('fin-payment',**pay);m.post('fin-payment',expected=400,**{**pay,'amount':'12.51'});n.post('fin-payment',expected=400,**pay);m.post('fin-void-charge',expected=400,charge=1);assert '£12.50 outstanding' in p.get('/finance');m.post('fin-payment',**{**pay,'amount':'12.50'});assert '£0.00 outstanding' in p.get('/finance');m.post('fin-void-payment',payment=2);assert '£12.50 outstanding' in p.get('/finance');m.post('fin-payment',**{**pay,'amount':'12.50'})
    entry=dict(direction='Expense',category='Pitch hire',title='Pitch booking',day=d,amount='8.30');m.post('fin-entry',**entry);m.post('fin-entry',**{**entry,'direction':'Income','category':'Sponsorship','title':'Sponsor','amount':'50.00'});assert 'Net recorded cash £61.70' in m.get('/finance');n.post('fin-void-entry',expected=400,entry=1);m.post('fin-void-entry',entry=1);assert 'Net recorded cash £70.00' in m.get('/finance');m.post('fin-entry',**entry)
    cl.post('club-create',name='Demo club');p.post('club-create',expected=400,name='Forged');n.post('club-code',expected=400,club=1)
    def club_code():return re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',cl.post('club-code',expected=200,club=1)).group(1)
    c=club_code();m.post('club-join',code=c);n.post('club-join',expected=400,code=c);assert 'pending' in cl.get('/clubs') and '£61.70' not in cl.get('/clubs');n.post('club-approve',expected=400,membership=1);m.post('club-approve',expected=400,membership=1);cl.post('club-approve',membership=1);n.post('club-join',code=club_code());cl.post('club-approve',membership=2)
    n.post('fin-entry',**{**entry,'direction':'Income','title':'Other income','amount':'5.00'});body=cl.get('/clubs');assert 'Net recorded cash £66.70' in body and 'Demo m' in body and 'Demo n' in body and 'Private A' not in body and 'December subs' not in body;assert 'December subs' not in cl.get('/finance');assert 'Demo club' not in p.get('/clubs')
    p.post('com-revoke',link=1);assert 'December subs' not in p.get('/finance');p.post('com-join',code=code(1));assert 'December subs' not in p.get('/finance');m.post('fin-void-charge',charge=2);assert 'Private tournament' not in q.get('/finance');n.post('club-remove',membership=2);assert 'Demo n' not in cl.get('/clubs')
    proc.terminate();proc.wait();proc=launch()
    for _ in range(100):
     try:body=cl.get('/clubs');break
     except OSError:time.sleep(.05)
    assert 'Net recorded cash £61.70' in body and 'Demo m' in body;cl.post('club-remove',membership=1);assert 'Demo m' not in cl.get('/clubs')
    print('PASS: precise GBP totals, partial/full payments, overpayment and invalid amount rejection, void records, duplicate charge protection, private parent balances, revocation/rejoin isolation, one-use club codes, two-party approval, multi-team totals, scope and persistence')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
