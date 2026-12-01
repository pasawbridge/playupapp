from test_stage1b import Client, BASE, date, os, sys, tempfile, socket, subprocess, time, Path, re, Request, HTTPError
import sqlite3, io, csv
from PIL import Image

def main():
 with tempfile.TemporaryDirectory() as tmp:
  db=str(Path(tmp)/'test.sqlite3')
  with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
  env={**os.environ,'PLAYUP_DB':db,'PLAYUP_TEST_CODE':'test-only-code','PORT':str(port),'PLAYUP_HOST':'127.0.0.1','PLAYUP_HTTPS':'0'}
  proc=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);url=f'http://127.0.0.1:{port}'
  def read(q):
   with sqlite3.connect(db) as c:c.row_factory=sqlite3.Row;return c.execute(q).fetchall()
  def fetch(cl,path,status=200):
   try:r=cl.op.open(url+path)
   except HTTPError as e:r=e
   with r:assert r.code==status,(path,r.code,r.read()[:200]);return r.read()
  def upload(cl,kind,oid,data,status=303):
   cl.get();bd='PlayUpTestBoundary';body=b''
   for k,v in [('csrf',cl.csrf),('id',str(oid))]:body+=f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
   body+=f'--{bd}\r\nContent-Disposition: form-data; name="image"; filename="test.png"\r\nContent-Type: image/png\r\n\r\n'.encode()+data+f'\r\n--{bd}--\r\n'.encode()
   try:r=cl.op.open(Request(url+'/ref-'+kind,data=body,headers={'Content-Type':'multipart/form-data; boundary='+bd}))
   except HTTPError as e:r=e
   with r:assert r.code==status,(kind,r.code,r.read()[:200])
  try:
   teams=[Client(url) for _ in range(4)];m,n=teams[:2];p,q=Client(url),Client(url)
   for _ in range(100):
    try:p.get();break
    except OSError:time.sleep(.05)
   for i,t in enumerate(teams):
    email=f't{i}@example.test';t.register(email,'manager');t.post('team',name=f'Demo {i}',age='U10',level=2);subprocess.run([sys.executable,'server.py','approve-team',email,'2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
   p.register('p@example.test','parent');q.register('q@example.test','parent');p.post('player',alias='Test player',age='U10',pos='Left winger')
   for i in range(5):m.post('hub-member',name='Demo '+str(i),pos='Goalkeeper' if i==0 else 'Left winger')
   m.post('hub-member',name='=SUM(1+1)',pos='Left winger');m.post('hub-season',name='2026/27');code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=1)).group(1);p.post('com-join',code=code)
   buf=io.BytesIO();Image.new('RGBA',(64,64),(255,0,0,255)).save(buf,format='PNG');png=buf.getvalue()
   upload(m,'badge',1,png);upload(n,'badge',1,png,400);upload(m,'badge',1,b'<svg/>',400);assert Image.open(io.BytesIO(fetch(m,'/ref-media?kind=badge&id=1'))).size==(64,64);fetch(p,'/ref-media?kind=badge&id=1',400)
   p.post('community-publish',kind='Equipment donation',title='Boots',area='Liverpool',detail='Test item',amount=0);upload(p,'photo',1,png);assert fetch(q,'/ref-media?kind=photo&id=1').startswith(b'\x89PNG');upload(q,'photo',1,png,400);m.post('community-request',listing=1);m.post('ref-thread',request=1,body='Is this still available?');p.post('ref-thread',request=1,body='Yes it is');q.post('ref-thread',expected=400,request=1,body='Unauthorised');m.post('ref-thread',expected=400,request=1,body='email a@b.com');assert 'Yes it is' in m.get('/community') and 'Yes it is' not in q.get('/community');p.post('community-decision',request=1,state='accepted');m.post('community-cancel',request=1);m.post('ref-thread',expected=400,request=1,body='Closed');p.post('ref-media-remove',kind='photo',id=1);fetch(q,'/ref-media?kind=photo&id=1',400)
   m.post('ref-subs',month='2027-02',due_day=31,amount='20');m.post('ref-subs',month='2027-02',due_day=31,amount='20');assert len(read('SELECT * FROM fin_charge'))==6;assert read('SELECT due FROM fin_charge')[0][0]=='2027-02-28';assert 'Monthly subs 2027-02' in p.get('/finance');assert 'Monthly subs 2027-02' not in q.get('/finance');data=fetch(m,'/ref-finance.csv').decode('utf-8-sig');assert "'=SUM(1+1)" in data;fetch(p,'/ref-finance.csv',400);assert 'Monthly subs' not in fetch(n,'/ref-finance.csv').decode()
   d=date.today().isoformat();m.post('hub-fixture',season=1,opponent='Demo rivals',day=d,kickoff='17:00',venue='Test pitch',kind='Friendly');m.post('md-setup',fixture=1,format='5v5',shape='2-1-1',duration=50,**{'slot'+str(i):i+1 for i in range(5)});assert 'Download squad PNG' in m.get('/matchday');base='/ref-graphic?fixture=1&kind=squad';fetch(m,base,400);fetch(n,base+'&confirm=1',400);im=Image.open(io.BytesIO(fetch(m,base+'&confirm=1')));assert im.size==(1080,1080) and im.getpixel((540,135))==(255,0,0);
   if os.environ.get('PLAYUP_EXAMPLE_DIR'):im.save(Path(os.environ['PLAYUP_EXAMPLE_DIR'])/'PlayUp_Stage_6A_2_Example_Squad.png')
   m.post('md-start',fixture=1);m.post('md-event',fixture=1,minute=10,kind='goal',member=2,other=3);m.post('md-finish',fixture=1,minute=50);m.post('hub-stat',fixture=1,member=2,goals=1,assists=0,minutes=50,clean=0,coach=1,parent=0);m.post('md-poll',fixture=1);p.post('md-vote',fixture=1,member=2);m.post('md-close',fixture=1,member=2)
   for k in ('coach','parent'):
    award=Image.open(io.BytesIO(fetch(m,'/ref-graphic?fixture=1&kind='+k+'&confirm=1')));assert award.size==(1080,1080)
    if k=='coach' and os.environ.get('PLAYUP_EXAMPLE_DIR'):award.save(Path(os.environ['PLAYUP_EXAMPLE_DIR'])/'PlayUp_Stage_6A_2_Example_MOTM.png')
   im=Image.open(io.BytesIO(fetch(m,'/matchgraphic?fixture=1&kind=result&file=png')));assert im.getpixel((540,180))==(255,0,0)
   m.post('eco-create',name='Two pitch cup',age='U10',level=2,area='Liverpool',day=d,start='09:00',duration=15,capacity=4,groups=1,pitches=2,fee=0)
   for t in teams:t.post('eco-enter',tournament=1)
   for i in range(1,5):m.post('eco-entry',tournament=1,entry=i,state='accepted')
   m.post('eco-draw',tournament=1);games=read('SELECT * FROM eco_game');assert len(games)==6;assert len({g['kickoff'] for g in games})<6;assert any(g['pitch']==2 for g in games)
   for slot in {g['kickoff'] for g in games}:
    gs=[g for g in games if g['kickoff']==slot];assert len({g['pitch'] for g in gs})==len(gs);assert len({x for g in gs for x in (g['home'],g['away'])})==2*len(gs)
   game=next(g for g in games if g['home']==1);m.post('eco-score',tournament=1,game=game['id'],home=2,away=0);m.post('ref-tstat',game=game['id'],member=1,goals=1,assists=1,minutes=15);m.post('ref-tstat',game=game['id'],member=1,goals=1,assists=1,minutes=15);m.post('ref-tstat',expected=400,game=game['id'],member=2,goals=2,assists=0,minutes=15);m.post('eco-score',expected=400,tournament=1,game=game['id'],home=0,away=0);n.post('ref-tstat',expected=400,game=game['id'],member=1,goals=1,assists=0,minutes=15);assert '1 appearances · 1 goals · 1 assists · 15 minutes' in p.get('/development');assert 'Two pitch cup' not in q.get('/development');assert 'Pitch 1' in p.get('/calendar');p.post('com-revoke',link=1);assert '1 appearances · 1 goals · 1 assists · 15 minutes' in p.get('/development')
   print('PASS: authenticated multipart media, invalid media and ownership checks, private threads and closure, month-end/idempotent charges, CSV formula neutralisation and scope, actual squad/MOTM/result PNGs with badge, multi-pitch non-overlap, tournament stats score limits and private retained passport records')
  finally:proc.terminate();proc.wait()
if __name__=='__main__':main()
