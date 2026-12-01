from test_stage1b import Client, BASE, date, os, sys, tempfile, socket, subprocess, time, unittest, Path, re
import sqlite3
from contextlib import closing
from xml.etree import ElementTree
from urllib.error import HTTPError
class Matchday(unittest.TestCase):
 def test_matchday(self):
  with tempfile.TemporaryDirectory() as tmp:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   env={**os.environ,'PLAYUP_DB':str(Path(tmp)/'db.sqlite3'),'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HTTPS':'0','PLAYUP_HOST':'127.0.0.1'}
   proc=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   try:
    m,n,p,q,r=[Client(f'http://127.0.0.1:{port}') for _ in range(5)]
    for _ in range(100):
     try:m.get();break
     except OSError:time.sleep(.05)
    for cl,name,role in [(m,'manager','manager'),(n,'other','manager'),(p,'parent','parent'),(q,'second','parent'),(r,'stranger','parent')]:cl.register(name+'@example.test',role)
    for cl,name in [(m,'manager'),(n,'other')]:
     cl.post('team',name='Demo '+name,age='U10',level=2);subprocess.run([sys.executable,'server.py','approve-team',name+'@example.test','2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
    for i in range(1,13):m.post('hub-member',name='Demo Player '+str(i),pos='Goalkeeper' if i==1 else 'Left winger')
    n.post('hub-member',name='Other secret',pos='Left winger');m.post('hub-season',name='2026/27');d=date.today().isoformat();m.post('hub-fixture',season=1,opponent='Demo rivals',day=d,kickoff='10:00',venue='Private pitch',kind='Friendly')
    for cl,i in [(p,1),(q,2)]:
     cl.post('player',alias='Alias '+str(i),age='U10',pos='Left winger');code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=i)).group(1);cl.post('com-join',code=code)
    for fmt,shape in [('5v5','2-1-1'),('7v7','2-3-1'),('9v9','3-3-2'),('11v11','4-4-2')]:
     size=int(fmt.split('v')[0]);setup=dict(fixture=1,format=fmt,shape=shape,duration=50,**{'slot'+str(i):i+1 for i in range(size)});m.post('md-setup',**setup);assert 'Football formation' in m.get('/matchday');m.post('md-setup',expected=400,**{**setup,'slot1':1});m.post('md-setup',expected=400,**{**setup,'slot1':13});m.post('md-setup',expected=400,**{**setup,'shape':'1-1'});n.post('md-setup',expected=400,**setup)
    m.post('md-setup',fixture=1,format='7v7',shape='2-3-1',duration=50,**{'slot'+str(i):i+1 for i in range(7)});m.post('md-bench',fixture=1,member=12,enabled=0);m.post('md-plan',expected=400,fixture=1,minute=5,out=2,**{'in':12});m.post('md-rotation',fixture=1,interval=10);assert '10′' in m.get('/matchday');m.post('md-plan',expected=400,fixture=1,minute=5,out=2,**{'in':8});m.post('md-rotation',fixture=1,interval=50);m.post('md-plan',fixture=1,minute=20,out=2,**{'in':8});m.post('md-plan',expected=400,fixture=1,minute=21,out=2,**{'in':9});m.post('md-start',fixture=1);m.post('hub-result',expected=400,fixture=1,gf=0,ga=0);m.post('md-event',fixture=1,minute=10,kind='goal',member=2,other=3);m.post('md-event',fixture=1,minute=20,kind='sub',member=2,other=8);m.post('md-event',expected=400,fixture=1,minute=21,kind='goal',member=2,other=3);m.post('md-event',expected=400,fixture=1,minute=19,kind='against');m.post('md-event',fixture=1,minute=25,kind='against');m.post('md-undo',fixture=1);m.post('md-event',fixture=1,minute=30,kind='goal',member=8,other=0);m.post('md-finish',fixture=1,minute=50);m.post('md-finish',expected=400,fixture=1,minute=50)
    assert 'Played 1 · Won 1' in m.get('/teamhub');assert '2–0' in m.get('/matchday');assert 'Demo rivals' in p.get('/calendar')
    with closing(sqlite3.connect(env['PLAYUP_DB'])) as db:
     rows=dict((r[0],r[1:]) for r in db.execute('SELECT member_id,goals,assists,minutes,clean FROM hub_stat WHERE fixture_id=1'));assert rows[1]==(0,0,50,1) and rows[2]==(1,0,20,0) and rows[3]==(0,1,50,0) and rows[8]==(1,0,30,0);assert sum(v[2] for v in rows.values())==350
    m.post('md-poll',fixture=1);assert 'Parents’ MOTM' in p.get('/matchday');assert 'Demo rivals' not in r.get('/matchday');r.post('md-vote',expected=400,fixture=1,member=2);p.post('md-vote',expected=400,fixture=1,member=9);p.post('md-vote',fixture=1,member=2);p.post('md-vote',fixture=1,member=3);q.post('md-vote',fixture=1,member=3);m.post('md-close',expected=400,fixture=1,member=2);m.post('md-close',fixture=1,member=3);p.post('md-vote',expected=400,fixture=1,member=2)
    with closing(sqlite3.connect(env['PLAYUP_DB'])) as db:assert db.execute('SELECT member_id FROM hub_stat WHERE fixture_id=1 AND parent=1').fetchone()==(3,)
    m.post('md-brand',primary='#143345',accent='#EFCA55',initials='DA');m.post('md-brand',expected=400,primary='javascript:alert(1)',accent='#EFCA55',initials='DA');svg=m.get('/matchgraphic?fixture=1&kind=result');assert '#143345' in svg and '2 – 0' in svg and 'Demo Player' not in svg;ElementTree.fromstring(svg)
    for cl in [p,n,r]:
     try:cl.get('/matchgraphic?fixture=1&kind=result');raise AssertionError('Unauthorized graphics access')
     except HTTPError as ex:assert ex.code==400
    (BASE/'example-match-result.svg').write_text(svg)
    from PIL import Image
    from io import BytesIO
    with m.op.open(m.url+'/matchgraphic?fixture=1&kind=result&file=png') as resp:
     assert resp.headers['Content-Type']=='image/png';png=resp.read();assert Image.open(BytesIO(png)).size==(1080,1080);(BASE/'example-match-result.png').write_bytes(png)
    m.post('hub-fixture',season=1,opponent='Abandoned example',day=d,kickoff='14:00',venue='Private pitch',kind='Friendly');m.post('md-setup',fixture=2,format='5v5',shape='2-1-1',duration=50,**{'slot'+str(i):i+1 for i in range(5)});m.post('md-start',fixture=2);m.post('md-event',fixture=2,minute=10,kind='goal',member=2,other=3);m.post('md-abandon',fixture=2);assert 'Played 1 · Won 1' in m.get('/teamhub');assert 'abandoned' in m.get('/matchday')
    # Keeper role tests: a half-time keeper swap yields no full-match keeper award.
    m.post('hub-fixture',season=1,opponent='Keeper swap',day=d,kickoff='15:00',venue='Private pitch',kind='Friendly')
    m.post('md-setup',fixture=3,format='5v5',shape='2-1-1',duration=40,**{'slot'+str(i):i+1 for i in range(5)});m.post('md-start',fixture=3);m.post('md-event',fixture=3,minute=20,kind='sub',member=1,other=6);m.post('md-finish',fixture=3,minute=40)
    with closing(sqlite3.connect(env['PLAYUP_DB'])) as db:assert db.execute('SELECT sum(clean) FROM hub_stat WHERE fixture_id=3').fetchone()==(0,)
    # Swap at kick-off and at the final whistle: only the player covering actual minutes qualifies.
    m.post('hub-fixture',season=1,opponent='Keeper zero-minute swap',day=d,kickoff='16:00',venue='Private pitch',kind='Friendly')
    m.post('md-setup',fixture=4,format='5v5',shape='2-1-1',duration=40,**{'slot'+str(i):i+1 for i in range(5)});m.post('md-start',fixture=4);m.post('md-event',fixture=4,minute=0,kind='sub',member=1,other=6);m.post('md-event',fixture=4,minute=35,kind='sub',member=6,other=1);m.post('md-finish',fixture=4,minute=35)
    with closing(sqlite3.connect(env['PLAYUP_DB'])) as db:assert db.execute('SELECT member_id,clean FROM hub_stat WHERE fixture_id=4 AND clean=1').fetchall()==[(6,1)]
    m.post('hub-stat',fixture=4,member=6,goals=0,assists=0,minutes=35,clean=1,coach=0,parent=0)
    print('PASS keeper swaps, zero-minute swaps and early finish: actual goalkeeper minutes determine full-match clean sheet')
    print('PASS all formats, valid formation, duplicate / foreign player rejection, rotation and chronological substitutions, live goals/assists, undo, final score, actual minutes, clean sheet, season and calendar integration, parent voting and access restrictions, bench exclusion, abandonment without statistics, branded SVG and PNG downloads')
   finally:proc.terminate();proc.wait()
if __name__=='__main__':unittest.main()
