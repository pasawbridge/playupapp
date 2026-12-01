"""Stage 7A: test actual authenticated HTML in Chromium and live asset responses.
No claim of real-device installation or full browser-to-server navigation."""
from test_stage1b import BASE,Client,os,sys,tempfile,subprocess,time,socket,re
from pathlib import Path
from datetime import date,timedelta
from urllib.request import urlopen
from io import BytesIO
from PIL import Image
import json
from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory() as tmp:
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 url=f'http://127.0.0.1:{port}';env={**os.environ,'PLAYUP_DB':str(Path(tmp)/'db.sqlite3'),'PLAYUP_TEST_CODE':'test-only-code','PLAYUP_HOST':'127.0.0.1','PORT':str(port),'PLAYUP_HTTPS':'0'}
 proc=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  p=Client(url);m=Client(url)
  for _ in range(100):
   try:p.get();break
   except OSError:time.sleep(.05)
  for path in ('/manifest.webmanifest','/app-icon-192.png','/app-icon-512.png'):
   with urlopen(url+path) as r:
    assert r.headers['Cache-Control']=='no-store';data=r.read();assert 'Set-Cookie' not in r.headers
    if path.endswith('webmanifest'):
     manifest=json.loads(data);assert manifest['start_url']=='/' and manifest['display']=='standalone' and len(manifest['icons'])==2;assert 'application/manifest+json' in r.headers['Content-Type']
    else:
     size=int(path.split('-')[-1].split('.')[0]);assert Image.open(BytesIO(data)).size==(size,size)
  print('PASS public manifest and correctly sized PNG icons; no account/session data or caching')
  p.register('parent@example.test','parent');m.register('manager@example.test','manager');p.post('player',alias='Demo Winger',age='U10',pos='Left winger');m.post('team',name='Demo Athletic U10s',age='U10',level=2)
  for args in [('approve-team','manager@example.test','2'),('classify-player','parent@example.test','2')]:subprocess.run([sys.executable,'server.py',*args],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL)
  m.post('hub-member',name='Demo squad member',pos='Left winger');m.post('hub-season',name='2026/27');code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=1)).group(1);p.post('com-join',code=code)
  d=(date.today()+timedelta(days=1)).isoformat();p.post('availability',day=d,area='Liverpool',start='09:00',end='15:00');m.post('vacancy',day=d,kickoff='10:00',area='Liverpool',pos='Left winger',sos='1',permission='1')
  paths=['/','/inbox','/transfer','/friendlies','/teamhub','/calendar','/messages','/finance','/clubs','/matchday','/development','/ecosystem','/community','/opportunities','/club-sites','/safety','/account-security','/menu']
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage']);errors=[]
   page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);page.on('pageerror',lambda e:errors.append(str(e)))
   def render(html):page.set_content(html.replace('<script src="/messages.js" defer></script>',''))
   for client,role in [(p,'parent'),(m,'manager')]:
    pages={path:client.get(path) for path in paths+(['/training'] if role=='manager' else [])}
    for width in (320,390,1100):
     page.set_viewport_size({'width':width,'height':844})
     for path,html in pages.items():
      render(html);assert page.locator('main h1').count()==1,(role,path)
      assert page.locator('nav[aria-label="All PlayUp tools"]').count()==1
      assert page.locator('.bottom').is_visible()==(width<=760),(role,path,width)
      assert page.locator('.side').is_visible()==(width>760 or path=='/menu'),(role,path,width)
      assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(role,path,width,page.evaluate('document.documentElement.scrollWidth'))
      if path=='/':assert page.locator('.quick a').count()==3
      if path=='/menu':
       for destination in paths[:-1]:assert page.locator(f'.side a[href="{destination}"]').is_visible(),(role,destination,width)
      if width==390 and path in ('/','/menu'):
       page.screenshot(path=str(BASE/f'ui-{role}-{"menu" if path=="/menu" else "home"}.png'))
     print(f'PASS {role}: {len(pages)} real server pages at {width}px; navigation, shortcuts and no horizontal page overflow')
   page.set_viewport_size({'width':390,'height':844});render(p.get('/'));assert page.locator('.bottom a[aria-current=page]').get_attribute('href')=='/'
   # Drive actual form controls, then forward the DOM form data using the real authenticated client.
   request=page.locator('form[action="/request"]');assert request.count()==1
   data=request.evaluate('(form)=>Object.fromEntries(new FormData(form))');csrf=data.pop('csrf');assert csrf==p.csrf;p.post('request',**data)
   render(m.get('/inbox'));assert 'Demo Winger' in page.locator('main').inner_text();form=page.locator('form[action="/accept"]');data=form.evaluate('(form)=>Object.fromEntries(new FormData(form))');data.pop('csrf');m.post('accept',**data)
   render(p.get('/inbox'));assert 'confirmed' in page.locator('main').inner_text();page.screenshot(path=str(BASE/'ui-confirmed.png'));print('PASS real guest request and acceptance using fields from redesigned UI and two authenticated server accounts')
   assert not errors,errors;browser.close()
 finally:proc.terminate();proc.wait()
