from test_stage1b import *
import sqlite3
from contextlib import closing
class Comms(unittest.TestCase):
 def test_calendar_and_messages(self):
  with tempfile.TemporaryDirectory() as tmp:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':str(Path(tmp)/'db.sqlite3'),'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HTTPS':'0','PLAYUP_HOST':'127.0.0.1'}
   def launch():return subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   proc=launch()
   try:
    m,n,p,q,r=[Client(f'http://127.0.0.1:{port}') for _ in range(5)]
    for _ in range(100):
     try:m.get();break
     except OSError:time.sleep(.05)
    for cl,name,role in [(m,'manager','manager'),(n,'other','manager'),(p,'parent','parent'),(q,'second','parent'),(r,'wrongage','parent')]:cl.register(name+'@example.test',role)
    for cl,name in [(m,'manager'),(n,'other')]:
     cl.post('team',name='Demo '+name,age='U10',level=2);subprocess.run([sys.executable,'server.py','approve-team',name+'@example.test','2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    for cl,name,age in [(p,'P1','U10'),(q,'P2','U10'),(r,'P3','U11')]:cl.post('player',alias=name,age=age,pos='Left winger')
    m.post('hub-member',name='Winger A',pos='Left winger');m.post('hub-member',name='Winger B',pos='Left winger');m.post('hub-season',name='2026/27');n.post('com-link',expected=400,member=1)
    def code(member):return re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=member)).group(1)
    old=code(1);new=code(1);p.post('com-join',expected=400,code=old);r.post('com-join',expected=400,code=new);p.post('com-join',code=new);q.post('com-join',expected=400,code=new);q.post('com-join',code=code(2));m.post('com-link',expected=400,member=1)
    d=(date.today()+timedelta(days=7)).isoformat();m.post('hub-fixture',season=1,opponent='Demo opponents',day=d,kickoff='10:00',venue='Private match pitch',kind='League')
    fields=dict(title='Private training',kind='Training',day=d,start='17:00',end='18:00',venue='Private training pitch');m.post('com-event',**fields);m.post('com-event',expected=400,**{**fields,'end':'16:00'});p.post('com-event',expected=400,**fields);n.post('com-event-status',expected=400,event=1,status='cancelled')
    for cl in [p,q,m]:assert 'Private training' in cl.get('/calendar') and 'Demo opponents' in cl.get('/calendar')
    for cl in [n,r]:assert 'Private training' not in cl.get('/calendar') and 'Demo opponents' not in cl.get('/calendar')
    m.post('com-event-status',event=1,status='cancelled');assert 'cancelled' in p.get('/calendar');m.post('com-event-status',event=1,status='scheduled')
    m.post('com-poll',title='Demo availability',day=d);p.post('com-vote',poll=1,link=1,answer='Yes');q.post('com-vote',poll=1,link=2,answer='Maybe');q.post('com-vote',expected=400,poll=1,link=1,answer='No');m.post('com-vote',expected=400,poll=1,link=1,answer='No');p.post('com-vote',poll=1,link=1,answer='No');assert 'Yes 0 · No 1 · Maybe 1 · Awaiting 0' in m.get('/calendar');assert 'Winger B' not in p.get('/calendar');m.post('com-close',poll=1);p.post('com-vote',expected=400,poll=1,link=1,answer='Yes');n.post('com-close',expected=400,poll=1)
    m.post('com-weekly',enabled=1);m.get('/calendar');p.get('/calendar');q.get('/calendar')
    with closing(sqlite3.connect(env['PLAYUP_DB'])) as c:
     count=c.execute('SELECT count(*) FROM com_poll WHERE auto=1').fetchone()[0];assert count==(1 if date.today().weekday()==6 else 2)
    m.post('com-announce',body='Everyone bring a water bottle');m.post('com-message',link=1,body='Private message for parent A');p.post('com-message',link=1,body='Thanks coach <script>alert(1)</script>');q.post('com-message',expected=400,link=1,body='Forged');n.post('com-message',expected=400,link=1,body='Forged');p.post('com-announce',expected=400,body='Forged');assert 'Everyone bring a water bottle' in p.get('/messages') and 'Everyone bring a water bottle' in q.get('/messages');assert 'Private message for parent A' not in q.get('/messages') and 'Private message for parent A' not in r.get('/messages') and 'Private message for parent A' not in n.get('/messages');assert 'Private message for parent A' in p.get('/messages');assert '&lt;script&gt;alert(1)&lt;/script&gt;' in m.get('/messages')
    proc.terminate();proc.wait();proc=launch()
    for _ in range(100):
     try:body=p.get('/messages');break
     except OSError:time.sleep(.05)
    assert 'Private message for parent A' in body;assert 'Private training' in p.get('/calendar');assert 'Yes 0 · No 1 · Maybe 1 · Awaiting 0' in m.get('/calendar')
    p.post('com-revoke',link=1);assert 'Private message for parent A' not in p.get('/messages') and 'Private training' not in p.get('/calendar');p.post('com-message',expected=400,link=1,body='No access');m.post('com-message',expected=400,link=1,body='No access');p.post('com-join',code=code(1));assert 'Private message for parent A' not in p.get('/messages');assert 'Private training' in p.get('/calendar');m.post('com-revoke',link=3);assert 'Private training' not in p.get('/calendar');assert 'Private training' in q.get('/calendar');print('PASS: one-time links, age and ownership checks, calendar/fixtures, cancellation, poll updates and closure, automatic weekly polls without duplicates, private messages, announcements, HTML escaping, persistence, access revocation and rejoin isolation')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
