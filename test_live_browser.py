"""Local browser integration. Forward localhost requests through urllib if browser sandbox denies network."""
from test_stage1b import BASE,Client,os,sys,tempfile,subprocess,time,socket,re
from playwright.sync_api import sync_playwright
from urllib.request import Request,build_opener
from urllib.error import HTTPError
from test_stage1b import NoRedirect
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 url=f'http://127.0.0.1:{port}';env={**os.environ,'PLAYUP_DB':str(Path(tmp)/'db.sqlite3'),'PLAYUP_TEST_CODE':'test-only-code','PLAYUP_HOST':'127.0.0.1','PORT':str(port),'PLAYUP_HTTPS':'0'};proc=subprocess.Popen([sys.executable,'server.py'],cwd=BASE,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  p=Client(url);m=Client(url)
  for _ in range(100):
   try:p.get();break
   except OSError:time.sleep(.05)
  p.register('p@example.test','parent');m.register('m@example.test','manager');p.post('player',alias='Demo child',age='U10',pos='Left winger');m.post('team',name='Demo team',age='U10',level=2);subprocess.run([sys.executable,'server.py','approve-team','m@example.test','2'],cwd=BASE,env=env,check=True,stdout=subprocess.DEVNULL);m.post('hub-member',name='Roster child',pos='Left winger');m.post('hub-season',name='2026/27');code=re.search(r'<p><b>([A-Za-z0-9_-]{24})</b></p>',m.post('com-link',expected=200,member=1)).group(1);p.post('com-join',code=code)
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage','--no-proxy-server']);context=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   token=next(c.value for h in p.op.handlers if hasattr(h,'cookiejar') for c in h.cookiejar if c.name=='playup');context.add_cookies([{'name':'playup','value':token,'url':url}])
   mode='direct localhost'
   try:
    r=page.goto(url+'/messages',timeout=5000);assert r.status==200 and page.locator('[data-feed]').count()>0
   except Exception:
    mode='isolated test origin, requests forwarded to local server through Playwright route harness'
    local_url=url;origin='https://playup-demo.test';context.add_cookies([{'name':'playup','value':token,'url':origin}])
    op=build_opener(NoRedirect())
    def forward(route):
     req=route.request;hdr={k:v for k,v in req.all_headers().items() if k.lower() not in ('host','content-length','accept-encoding')};q=Request(req.url.replace(origin,local_url,1),headers=hdr,data=req.post_data_buffer if req.method=='POST' else None,method=req.method)
     try:r=op.open(q,timeout=10)
     except HTTPError as ex:r=ex
     with r:route.fulfill(status=r.code,headers=dict(r.headers),body=r.read())
    context.route(origin+'/**',forward);page.goto(origin+'/messages',timeout=10000);assert page.locator('[data-feed]').count()>0;url=origin
   print('Browser transport:',mode)
   page.locator('textarea').fill('Unsent draft');m.post('com-message',link=1,body='New live message');page.get_by_text('New live message',exact=False).wait_for(timeout=18000);assert page.locator('textarea').input_value()=='Unsent draft';page.get_by_role('button',name='Send message').click();assert 'Unsent draft' in m.get('/messages');print('PASS: browser polling receives new private message, preserves draft, actual send button posts to backend')
   for path in ['/','/inbox','/transfer','/friendlies','/teamhub','/calendar','/finance','/clubs','/matchday','/development','/safety']:
    r=page.goto(url+path,timeout=10000);assert r.status==200 and page.locator('main h1').count()==1,path
   print('PASS: all main parent navigation pages render on mobile-sized Chromium')
   page.goto(url+'/messages');m.post('com-revoke',link=1);page.get_by_text('Access changed. Refresh this page.',exact=True).first.wait_for(timeout=18000);assert page.locator('textarea').is_disabled();assert 'New live message' not in page.locator('main').inner_text();assert not errors,errors;print('PASS: browser removes revoked message feed and disables stale send form; no JavaScript errors')
   mt=next(c.value for h in m.op.handlers if hasattr(h,'cookiejar') for c in h.cookiejar if c.name=='playup');context.add_cookies([{'name':'playup','value':mt,'url':url}])
   for path in ['/','/inbox','/transfer','/friendlies','/teamhub','/calendar','/messages','/finance','/clubs','/matchday','/development','/training','/safety']:
    r=page.goto(url+path,timeout=10000);assert r.status==200 and page.locator('main h1').count()==1,path
   assert not errors,errors;print('PASS: all main approved-manager navigation pages render on mobile-sized Chromium')
   browser.close()
 finally:proc.terminate();proc.wait()
