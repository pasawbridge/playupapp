"""Stage 5C: fictional adult-managed opportunities and opt-in club microsites."""
from datetime import date
from decimal import Decimal
import re
KINDS=['Football trip','Holiday camp','Academy trial','Development session','Grassroots discount']
ACTIONS=set('opp-publish opp-request opp-decide opp-cancel opp-close site-save site-publish site-hide'.split())
def bind(ns): globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','owner','text','number','choice','e','sel','opts','label','inp','form','hidden','card','pill','page','valid_date','AGES'}})
def init(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS opp_listing(id INTEGER PRIMARY KEY,owner_id INTEGER NOT NULL REFERENCES account(id),kind TEXT NOT NULL,title TEXT NOT NULL,area TEXT NOT NULL,detail TEXT NOT NULL,age TEXT NOT NULL,day TEXT NOT NULL,end_day TEXT NOT NULL,capacity INTEGER NOT NULL CHECK(capacity>=1),pence INTEGER NOT NULL CHECK(pence>=0),state TEXT NOT NULL,created TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS opp_request(id INTEGER PRIMARY KEY,listing_id INTEGER NOT NULL REFERENCES opp_listing(id),requester INTEGER NOT NULL REFERENCES account(id),team_id INTEGER REFERENCES team(id),player_id INTEGER REFERENCES player(id),places INTEGER NOT NULL CHECK(places>=1),state TEXT NOT NULL DEFAULT 'pending');
 CREATE UNIQUE INDEX IF NOT EXISTS opp_active_request ON opp_request(listing_id,requester,coalesce(team_id,0),coalesce(player_id,0)) WHERE state IN ('pending','accepted');
 CREATE TABLE IF NOT EXISTS club_site(club_id INTEGER PRIMARY KEY REFERENCES club(id),slug TEXT NOT NULL UNIQUE,area TEXT NOT NULL,about TEXT NOT NULL,colour TEXT NOT NULL,published INTEGER NOT NULL DEFAULT 0);
 ''')
def money(n):return f'£{n/100:,.2f}'
def remaining(c,l):return l['capacity']-one(c,"SELECT coalesce(sum(places),0) n FROM opp_request WHERE listing_id=? AND state='accepted'",l['id'])['n']
def available(l):return l['state']=='open' and (l['end_day'] if l['kind']=='Grassroots discount' else l['day'])>=date.today().isoformat()
def approved(u,own):return u['role']=='manager' and own and own['approved']
def club_owned(c,u,f):
 cl=one(c,'SELECT * FROM club WHERE id=? AND owner_id=?',number(f,'club'),u['id']);check(cl and u['role']=='manager','Club owner required.');return cl

def action(c,u,csrf,a,f,own):
 aid=u['id']
 if a.startswith('site-'):
  cl=club_owned(c,u,f);s=one(c,'SELECT * FROM club_site WHERE club_id=?',cl['id'])
  if a=='site-save':
   slug=text(f,'slug',48).lower();check(bool(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',slug)),'Use letters, numbers and single hyphens.');check(not one(c,'SELECT club_id FROM club_site WHERE slug=? AND club_id!=?',slug,cl['id']),'Website address already in use.');colour=choice(f,'colour',['Green','Blue','Claret']);c.execute('INSERT INTO club_site(club_id,slug,area,about,colour) VALUES(?,?,?,?,?) ON CONFLICT(club_id) DO UPDATE SET slug=excluded.slug,area=excluded.area,about=excluded.about,colour=excluded.colour,published=0',(cl['id'],slug,text(f,'area',80),text(f,'about',600),colour))
  elif a=='site-publish':
   check(s and f.get('consent')=='1','Confirm fictional, public-safe content before publishing.');c.execute('UPDATE club_site SET published=1 WHERE club_id=?',(cl['id'],))
  else:check(s,'Save a website first.');c.execute('UPDATE club_site SET published=0 WHERE club_id=?',(cl['id'],))
  return ('redirect','/club-sites')
 if a=='opp-publish':
  check(u['role']=='manager','Adult test organiser account required.');kind=choice(f,'kind',KINDS);day=valid_date(f);end=valid_date(f,'end_day');check(end>=day,'End date must be on or after start date.');cap=number(f,'capacity');check(1<=cap<=1000,'Choose 1–1000 places.');v=f.get('amount','0');check(bool(re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,2})?',v)),'Enter valid GBP amount.');n=int(Decimal(v)*100);check(kind!='Grassroots discount' or n==0,'Discount listings must have zero request fee.');age=choice(f,'age',['All ages']+AGES);state='review' if kind in ('Academy trial','Development session') else 'open';c.execute('INSERT INTO opp_listing(owner_id,kind,title,area,detail,age,day,end_day,capacity,pence,state,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(aid,kind,text(f,'title',80),text(f,'area',80),text(f,'detail',500),age,day,end,cap,n,state,date.today().isoformat()))
 elif a in ('opp-request','opp-close'):
  l=one(c,'SELECT * FROM opp_listing WHERE id=?',number(f,'listing'));check(l,'Listing not accessible.')
  if a=='opp-close':
   check(l['owner_id']==aid and l['state'] in ('open','review'),'Listing owner required.');check(not one(c,"SELECT id FROM opp_request WHERE listing_id=? AND state='accepted'",l['id']),'Cancel accepted reservations before closing.');c.execute("UPDATE opp_listing SET state='closed' WHERE id=?",(l['id'],));c.execute("UPDATE opp_request SET state='withdrawn' WHERE listing_id=? AND state='pending'",(l['id'],))
  else:
   check(available(l) and l['owner_id']!=aid,'Listing not open for requests.');places=number(f,'places');check(1<=places<=remaining(c,l),'Insufficient places.');tid=None;pid=None
   if l['kind']=='Football trip':
    check(approved(u,own),'Approved team manager required for trips.');tid=own['id'];check(l['age'] in ('All ages',own['age']),'Age group mismatch.')
   elif l['kind']!='Grassroots discount':
    check(u['role']=='parent' and own and l['age'] in ('All ages',own['age']) and places==1,'Select an eligible parent player profile; one place per request.');pid=own['id']
   else:check(places==1,'One discount request per account.')
   check(not one(c,"SELECT id FROM opp_request WHERE listing_id=? AND requester=? AND coalesce(team_id,0)=? AND coalesce(player_id,0)=? AND state IN ('pending','accepted')",l['id'],aid,tid or 0,pid or 0),'Already requested.');c.execute('INSERT INTO opp_request(listing_id,requester,team_id,player_id,places) VALUES(?,?,?,?,?)',(l['id'],aid,tid,pid,places))
 else:
  r=one(c,'SELECT r.*,l.owner_id,l.state listing_state,l.day,l.end_day,l.kind FROM opp_request r JOIN opp_listing l ON l.id=r.listing_id WHERE r.id=?',number(f,'request'));check(r and aid in (r['owner_id'],r['requester']),'Request not accessible.')
  if a=='opp-cancel':check(r['state'] in ('pending','accepted') and (r['end_day'] if r['kind']=='Grassroots discount' else r['day'])>=date.today().isoformat(),'Request cannot be cancelled.');c.execute("UPDATE opp_request SET state='cancelled' WHERE id=?",(r['id'],))
  else:
   check(r['owner_id']==aid and r['state']=='pending','Owner and pending request required.');state=choice(f,'state',['accepted','declined']);l=one(c,'SELECT * FROM opp_listing WHERE id=?',r['listing_id']);check(state=='declined' or (available(l) and remaining(c,l)>=r['places']),'Insufficient places or expired listing.');c.execute('UPDATE opp_request SET state=? WHERE id=?',(state,r['id']))
 return ('redirect','/opportunities')

def operator(c,args):
 l=one(c,'SELECT * FROM opp_listing WHERE id=?',int(args[1]));check(l and l['state']=='review','Pending review listing required.');check(l['day']>=date.today().isoformat(),'Listing expired.');c.execute("UPDATE opp_listing SET state='open' WHERE id=?",(l['id'],));print('Fictional opportunity approved for test display:',l['id'])

def act(csrf,a,fields,caption):return form(csrf,a,''.join(hidden(k,v) for k,v in fields.items()),caption)
def opportunities_page(c,u,csrf,q):
 aid=u['id'];own=owner(c,u['role'],aid);b='<p class="note">Fictional adult-only test listings. Provider credentials are not verified. Requests are expressions of interest only; no money, travel arrangements, personal details or contact with children. Academy and development listings require operator test approval before display. <a href="/safety">Report a concern</a>.</p>'
 b+='<form method="get" action="/opportunities">'+label('Type',sel('kind',[('','All categories')]+opts(KINDS),q.get('kind')))+label('Area','<input name="area" value="'+e(q.get('area',''))+'">')+label('Age',sel('age',[('','All age groups')]+opts(AGES),q.get('age')))+'<button>Search</button></form>'
 if u['role']=='manager':b+=card('Publish opportunity',form(csrf,'opp-publish',label('Type',sel('kind',opts(KINDS)))+label('Title',inp('title'))+label('Area',inp('area'))+label('Age group',sel('age',opts(['All ages']+AGES)))+label('Start',inp('day',date.today().isoformat(),'date'))+label('End / expiry',inp('end_day',date.today().isoformat(),'date'))+label('Places / offer limit',inp('capacity','10','number','min="1" max="1000"'))+label('Proposed cost per place (£)',inp('amount','0','number','min="0" step="0.01"'))+label('Fictional description; no contacts or personal data','<textarea name="detail" maxlength="500" required></textarea>'),'Publish listing'))
 for l in allr(c,'SELECT * FROM opp_listing ORDER BY id DESC'):
  mine=l['owner_id']==aid;rs=allr(c,'SELECT * FROM opp_request WHERE listing_id=? ORDER BY id',l['id']);vis=[r for r in rs if mine or r['requester']==aid]
  if not mine and not vis and (not available(l) or (q.get('kind') and q['kind']!=l['kind']) or (q.get('age') and l['age'] not in ('All ages',q['age'])) or q.get('area','').lower() not in l['area'].lower()):continue
  left=remaining(c,l);s=f'<p>{e(l["kind"])} · {e(l["area"])} · {e(l["age"])} · {pill(l["state"])}</p><p>{e(l["day"])} to {e(l["end_day"])} · {left} places remaining · {money(l["pence"])} per place (proposed)</p><p>{e(l["detail"])}</p>'
  if mine and l['state'] in ('review','open') and not any(r['state']=='accepted' for r in rs):s+=act(csrf,'opp-close',{'listing':l['id']},'Close listing')
  istrip=l['kind']=='Football trip';can= (approved(u,own) and l['age'] in ('All ages',own['age'])) if istrip else (l['kind']=='Grassroots discount' or (u['role']=='parent' and own and l['age'] in ('All ages',own['age'])))
  tid=own['id'] if istrip and own else None;pid=own['id'] if not istrip and l['kind']!='Grassroots discount' and u['role']=='parent' and own else None
  if not mine and available(l) and left and can and not any(r['state'] in ('pending','accepted') and r['team_id']==tid and r['player_id']==pid for r in vis):s+=form(csrf,'opp-request',hidden('listing',l['id'])+(label('Places',inp('places','1','number',f'min="1" max="{left}"')) if istrip else hidden('places',1)),'Request places' if istrip else 'Express interest')
  for r in vis:
   s+=f'<p>Request #{r["id"]} · {r["places"]} place(s) · {pill(r["state"])}</p>';fields={'request':r['id']}
   if mine and r['state']=='pending':
    for st in ('accepted','declined'):s+=act(csrf,'opp-decide',{**fields,'state':st},st.title())
   if r['state'] in ('pending','accepted') and (l['end_day'] if l['kind']=='Grassroots discount' else l['day'])>=date.today().isoformat():s+=act(csrf,'opp-cancel',fields,'Cancel request')
  b+=card(l['title'],s)
 return page('Football opportunities',b,csrf,u)

def site_html(c,s):
 ages=allr(c,"SELECT DISTINCT t.age FROM club_team ct JOIN team t ON t.id=ct.team_id WHERE ct.club_id=? AND ct.status='approved' AND t.approved=1 ORDER BY CAST(substr(t.age,2) AS INTEGER)",s['club_id']);colour={'Green':'#174b36','Blue':'#153e75','Claret':'#782a49'}[s['colour']]
 # Whitelist only explicitly authored club fields and approved age groups. No squad data, fixtures or contacts.
 return f'''<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>{e(s['name'])} | PlayUp club site</title><style>body{{margin:0;font:17px system-ui;color:#182820;background:#eff4ef}}header{{padding:48px 24px;background:{colour};color:white}}main{{max-width:760px;margin:auto;padding:24px}}section{{background:white;border-radius:16px;padding:24px;margin:16px 0}}h1{{font-size:clamp(30px,7vw,54px);margin:12px 0}}p{{white-space:pre-wrap;overflow-wrap:anywhere}}footer{{padding:24px;text-align:center;color:#53655a}}</style></head><body><header><small>PLAYUP · FICTIONAL CLUB WEBSITE</small><h1>{e(s['name'])}</h1><p>{e(s['area'])}</p></header><main><section><h2>About the club</h2><p>{e(s['about'])}</p></section><section><h2>Age groups</h2><p>{e(' · '.join(r['age'] for r in ages) or 'Age groups to be announced')}</p></section></main><footer>Private test content · No real children’s information · Powered by PlayUp</footer></body></html>'''
def get_site(c,slug,u=None,preview=False):
 s=one(c,'SELECT s.*,cl.name,cl.owner_id FROM club_site s JOIN club cl ON cl.id=s.club_id WHERE s.slug=?',slug)
 if not s or (preview and (not u or u['id']!=s['owner_id'])) or (not preview and not s['published']):return None
 return site_html(c,s)
def sites_page(c,u,csrf):
 b='<p class="note">Club owners can generate a fictional public preview. Only club name, manually entered public-safe information and approved age groups are displayed. Do not enter children’s names, personal contacts or live fixtures. Publishing here makes the page accessible without login on the local test server; it does not publish to the internet. Editing unpublishes the page until approved again.</p>'
 for cl in allr(c,'SELECT * FROM club WHERE owner_id=?',u['id']):
  s=one(c,'SELECT * FROM club_site WHERE club_id=?',cl['id']);fields={'club':cl['id']};v=lambda k,default='':s[k] if s else default
  t=form(csrf,'site-save',hidden('club',cl['id'])+label('Website address',inp('slug',v('slug')))+label('Area',inp('area',v('area')))+label('About the club','<textarea name="about" maxlength="600" required>'+e(v('about'))+'</textarea>')+label('Theme',sel('colour',opts(['Green','Blue','Claret']),v('colour','Green'))),'Save private draft')
  if s:
   t+='<p>'+pill('Published' if s['published'] else 'Draft')+' · <a href="/club-preview?slug='+e(s['slug'])+'">Preview website</a></p>'
   if s['published']:t+='<p><a href="/club-site/'+e(s['slug'])+'">Open published test page</a></p>'+act(csrf,'site-hide',fields,'Unpublish')
   else:t+=form(csrf,'site-publish',hidden('club',cl['id'])+'<label><input type="checkbox" name="consent" value="1" required> I confirm all information is fictional and suitable for public display.</label>','Publish test website')
  b+=card(cl['name'],t)
 if not one(c,'SELECT id FROM club WHERE owner_id=?',u['id']):b+=card('No club websites','Create a club under <a href="/clubs">Clubs</a> first.')
 return page('Club website builder',b,csrf,u)


def calendar_entries(c, *, team=None, parent=None):
 """Accepted dated opportunities. No organiser contact details or child names exposed."""
 scope='r.team_id=?' if team is not None else 'r.requester=? AND r.player_id IS NOT NULL'
 rows=allr(c,"SELECT l.title,l.kind,l.day,l.end_day,l.area FROM opp_request r JOIN opp_listing l ON l.id=r.listing_id WHERE r.state='accepted' AND l.kind<>'Grassroots discount' AND "+scope,team if team is not None else parent)
 return [dict(day=r['day'],time='Date range to '+r['end_day'],title=r['title'],kind=r['kind'],venue=r['area'],status='accepted request',id=None) for r in rows]
