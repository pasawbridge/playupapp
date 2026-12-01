"""Stage 5B adult-only community listings and structured requests; no money movement."""
from datetime import date
from decimal import Decimal
import re
KINDS=['Sponsorship wanted','Sponsorship offered','Equipment sale','Equipment donation','Coach vacancy','Coach available']
TEAM_KINDS={'Sponsorship wanted','Coach vacancy'}
ACTIONS=set('community-publish community-request community-decision community-cancel community-close community-complete community-income'.split())
def bind(ns): globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','owner','text','number','choice','e','sel','opts','label','inp','form','hidden','card','pill','page'}})
def init(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS community_listing(id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES account(id), team_id INTEGER REFERENCES team(id), kind TEXT NOT NULL,title TEXT NOT NULL,area TEXT NOT NULL,detail TEXT NOT NULL,pence INTEGER NOT NULL CHECK(pence>=0),state TEXT NOT NULL DEFAULT 'open',created TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS community_request(id INTEGER PRIMARY KEY, listing_id INTEGER NOT NULL REFERENCES community_listing(id), requester INTEGER NOT NULL REFERENCES account(id), team_id INTEGER REFERENCES team(id),state TEXT NOT NULL DEFAULT 'pending',income_id INTEGER REFERENCES fin_entry(id));
 CREATE UNIQUE INDEX IF NOT EXISTS community_one_active_request ON community_request(listing_id,requester) WHERE state IN ('pending','accepted','completed');
 CREATE UNIQUE INDEX IF NOT EXISTS community_one_match ON community_request(listing_id) WHERE state IN ('accepted','completed');
 ''')
def approved(u,own): return u['role']=='manager' and own and own['approved']
def money(n):return f'£{n/100:,.2f}'
def amount(f):
 v=f.get('amount','0');check(bool(re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,2})?',v)),'Enter a valid GBP amount.');return int(Decimal(v)*100)
def action(c,u,csrf,a,f,own):
 aid=u['id']
 if a=='community-publish':
  kind=choice(f,'kind',KINDS);n=amount(f);check(kind not in ('Equipment donation','Coach vacancy','Coach available') or n==0,'Donations and coaching listings must have zero price.');check(kind!='Equipment sale' or n>0,'Enter a sale price.');check(kind not in TEAM_KINDS or approved(u,own),'Approved team required.');tid=own['id'] if kind in TEAM_KINDS else None
  c.execute('INSERT INTO community_listing(owner_id,team_id,kind,title,area,detail,pence,created) VALUES(?,?,?,?,?,?,?,?)',(aid,tid,kind,text(f,'title',80),text(f,'area',80),text(f,'detail',500),n,date.today().isoformat()))
 elif a in ('community-request','community-close'):
  l=one(c,'SELECT * FROM community_listing WHERE id=?',number(f,'listing'));check(l and l['state']=='open','Listing not open.')
  if a=='community-close':
   check(l['owner_id']==aid,'Listing owner only.');c.execute("UPDATE community_listing SET state='closed' WHERE id=?",(l['id'],));c.execute("UPDATE community_request SET state='withdrawn' WHERE listing_id=? AND state='pending'",(l['id'],))
  else:
   check(l['owner_id']!=aid,'Cannot request your own listing.');kind=l['kind'];check(kind not in ('Sponsorship offered','Coach available','Coach vacancy') or u['role']=='manager','Adult manager/test provider account required.');check(kind not in ('Sponsorship offered','Coach available') or approved(u,own),'Approved team required.');check(not one(c,"SELECT id FROM community_request WHERE listing_id=? AND requester=? AND state IN ('pending','accepted','completed')",l['id'],aid),'Already requested.');tid=own['id'] if kind in ('Sponsorship offered','Coach available') else None
   c.execute('INSERT INTO community_request(listing_id,requester,team_id) VALUES(?,?,?)',(l['id'],aid,tid))
 else:
  r=one(c,'SELECT r.*,l.owner_id,l.team_id listing_team,l.kind,l.title,l.pence,l.state listing_state FROM community_request r JOIN community_listing l ON l.id=r.listing_id WHERE r.id=?',number(f,'request'));check(r and aid in (r['owner_id'],r['requester']),'Request not accessible.')
  if a=='community-decision':
   check(aid==r['owner_id'] and r['state']=='pending' and r['listing_state']=='open','Listing owner and pending request required.');state=choice(f,'state',['accepted','declined']);c.execute('UPDATE community_request SET state=? WHERE id=?',(state,r['id']))
   if state=='accepted':
    c.execute("UPDATE community_listing SET state='matched' WHERE id=?",(r['listing_id'],));c.execute("UPDATE community_request SET state='withdrawn' WHERE listing_id=? AND state='pending'",(r['listing_id'],))
  elif a=='community-cancel':
   check(r['state'] in ('pending','accepted') and not r['income_id'],'Request cannot be cancelled.');c.execute("UPDATE community_request SET state='cancelled' WHERE id=?",(r['id'],))
   if r['state']=='accepted':
    from security import suspended
    c.execute('UPDATE community_listing SET state=? WHERE id=?',('closed' if suspended(c,r['owner_id']) else 'open',r['listing_id']))
  elif a=='community-complete':
   check(aid==r['owner_id'] and r['state']=='accepted','Listing owner and accepted request required.');c.execute("UPDATE community_request SET state='completed' WHERE id=?",(r['id'],));c.execute("UPDATE community_listing SET state='completed' WHERE id=?",(r['listing_id'],))
  elif a=='community-income':
   tid=r['listing_team'] if r['kind']=='Sponsorship wanted' else r['team_id'];check(r['kind'] in ('Sponsorship wanted','Sponsorship offered') and r['state']=='completed' and not r['income_id'] and r['pence']>0 and tid and approved(u,own) and own['id']==tid,'Completed sponsorship and receiving team required.');check(one(c,'SELECT id FROM team WHERE id=? AND manager_id=? AND approved=1',tid,aid),'Receiving manager only.');cur=c.execute("INSERT INTO fin_entry(team_id,direction,category,title,day,pence) VALUES(?,'Income','Sponsorship',?,?,?)",(tid,'Sponsorship: '+r['title'],date.today().isoformat(),r['pence']));c.execute('UPDATE community_request SET income_id=? WHERE id=?',(cur.lastrowid,r['id']))
 return ('redirect','/community')
def community_page(c,u,csrf,query):
 import refinements
 aid=u['id'];own=owner(c,u['role'],aid);kind=query.get('kind','');area=query.get('area','').strip().lower()
 def act(a,fields,caption):return form(csrf,a,''.join(hidden(k,v) for k,v in fields.items()),caption)
 b='<p class="note">Adult account test listings only. No real child details, contact details, payment processing or arranged meetings through the prototype. Coaching credentials and sponsors are unverified. An accepted request is an expression of interest, not an appointment or contract. <a href="/safety">Report a concern</a>.</p>'
 b+='<form method="get" action="/community">'+label('Type',sel('kind',[('','All categories')]+opts(KINDS),kind))+label('Area','<input name="area" value="'+e(query.get('area',''))+'">')+'<button>Search listings</button></form>'
 available=[k for k in KINDS if k not in TEAM_KINDS or approved(u,own)]
 b+=card('Publish a listing',form(csrf,'community-publish',label('Type',sel('kind',opts(available)))+label('Title',inp('title'))+label('Area',inp('area'))+label('Description (no personal or contact details)','<textarea name="detail" maxlength="500" required></textarea>')+label('Price / proposed sponsorship (£; zero for donation or coaching)',inp('amount','0','number','min="0" step="0.01"')),'Publish listing'))
 for l in allr(c,'SELECT l.*,t.name team_name FROM community_listing l LEFT JOIN team t ON t.id=l.team_id ORDER BY l.id DESC'):
  mine=l['owner_id']==aid;rs=allr(c,'SELECT r.*,t.name team_name FROM community_request r LEFT JOIN team t ON t.id=r.team_id WHERE listing_id=? ORDER BY r.id',l['id']);visible=[r for r in rs if mine or r['requester']==aid]
  if not mine and not visible and (l['state']!='open' or (kind and kind!=l['kind']) or (area and area not in l['area'].lower())):continue
  s=f'<p>{e(l["kind"])} · {e(l["area"])} · {pill(l["state"])}</p><p>{e(l["detail"])}</p>'
  if l['kind'].startswith('Equipment'):s+=refinements.media_panel(c,u,csrf,'photo',l['id'])
  if l['team_name']:s+='<p>Team: '+e(l['team_name'])+'</p>'
  if l['kind'].startswith('Equipment') or l['kind'].startswith('Sponsorship'):s+='<p>'+money(l['pence'])+(' proposed' if l['kind'].startswith('Sponsorship') else '')+'</p>'
  if l['state']=='open':
   if mine:s+=act('community-close',{'listing':l['id']},'Close listing')
   elif not any(r['state'] in ('pending','accepted','completed') for r in visible) and (l['kind'] not in ('Sponsorship offered','Coach available') or approved(u,own)) and (l['kind']!='Coach vacancy' or u['role']=='manager'):s+=act('community-request',{'listing':l['id']},'Express interest')
  for r in visible:
   s+=f'<p>Request #{r["id"]} · {pill(r["state"])}'+(' · '+e(r['team_name']) if r['team_name'] else '')+'</p>';fields={'request':r['id']}
   s+=refinements.thread_panel(c,u,csrf,r['id'])
   if mine and r['state']=='pending' and l['state']=='open':
    for st in ('accepted','declined'):s+=act('community-decision',{**fields,'state':st},st.title())
   if r['state'] in ('pending','accepted'):s+=act('community-cancel',fields,'Cancel request')
   if mine and r['state']=='accepted':s+=act('community-complete',fields,'Mark completed')
   tid=l['team_id'] if l['kind']=='Sponsorship wanted' else r['team_id']
   if r['income_id']:s+='<p>Sponsorship income recorded.</p>'
   elif l['kind'].startswith('Sponsorship') and r['state']=='completed' and l['pence'] and approved(u,own) and tid==own['id']:s+=act('community-income',fields,'Record full sponsorship actually received')
  b+=card(l['title'],s)
 return page('Community marketplace',b,csrf,u)
