"""Render real authenticated HTML in an isolated browser; bridge fetch to HTTP client.
Not a real network navigation or full browser E2E test (environment blocks it)."""
from test_stage1b import BASE,Client,os,sys,tempfile,subprocess,time,socket,re
from pathlib import Path
from playwright.sync_api import sync_playwright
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
   b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage']);page=b.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   paths=['/','/inbox','/transfer','/friendlies','/teamhub','/calendar','/messages','/finance','/clubs','/matchday','/development','/ecosystem','/community','/opportunities','/club-sites','/safety','/account-security']
   for cl,role in [(p,'parent'),(m,'manager')]:
    for path in paths+(['/training'] if role=='manager' else []):
     html=cl.get(path);page.set_content(html.replace('<script src="/messages.js" defer></script>',''));assert page.locator('main h1').count()==1,path
    print('PASS: actual authenticated HTML rendered on mobile-sized Chromium for all main '+role+' pages')
   page.set_content(p.get('/messages').replace('<script src="/messages.js" defer></script>',''));page.expose_function('getCurrentMessages',lambda:p.get('/messages'));page.evaluate("window.fetch=async()=>({ok:true,text:()=>window.getCurrentMessages()}); const actualInterval=window.setInterval; window.setInterval=(f,n)=>actualInterval(f,250);");page.evaluate(p.get('/messages.js'));page.locator('textarea').fill('Unsent draft');m.post('com-message',link=1,body='New live message');page.get_by_text('New live message',exact=False).wait_for(timeout=10000);assert page.locator('textarea').input_value()=='Unsent draft';print('PASS: actual polling JavaScript with real authenticated responses preserves draft')
   m.post('com-revoke',link=1);page.get_by_text('Access changed. Refresh this page.',exact=True).first.wait_for(timeout=10000);assert page.locator('textarea').is_disabled();assert 'New live message' not in page.locator('main').inner_text();assert not errors,errors;print('PASS: revocation clears feed and disables stale forms; no page JavaScript errors in isolated harness');b.close()
 finally:proc.terminate();proc.wait()
