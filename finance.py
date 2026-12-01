"""Stage 2C: private GBP bookkeeping and opt-in club oversight. No money movement."""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
import secrets, hashlib, re
ACTIONS={'fin-charge','fin-payment','fin-entry','fin-void-charge','fin-void-payment','fin-void-entry','club-create','club-code','club-join','club-approve','club-remove'}
CATEGORIES=['Team subs','Tournament fees','Pitch hire','Referee fees','Kit and equipment','Sponsorship','Fundraising','Other']
def bind(ns):globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','owner','text','number','choice','e','sel','opts','label','inp','form','hidden','card','pill','page'}})
def init_finance(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS fin_charge(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),member_id INTEGER NOT NULL REFERENCES hub_member(id),link_id INTEGER REFERENCES com_link(id),title TEXT NOT NULL,category TEXT NOT NULL,due TEXT NOT NULL,pence INTEGER NOT NULL CHECK(pence>0),void INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS fin_payment(id INTEGER PRIMARY KEY,charge_id INTEGER NOT NULL REFERENCES fin_charge(id),day TEXT NOT NULL,pence INTEGER NOT NULL CHECK(pence>0),note TEXT NOT NULL,void INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS fin_entry(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),direction TEXT NOT NULL CHECK(direction IN ('Income','Expense')),category TEXT NOT NULL,title TEXT NOT NULL,day TEXT NOT NULL,pence INTEGER NOT NULL CHECK(pence>0),void INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS club(id INTEGER PRIMARY KEY,owner_id INTEGER NOT NULL REFERENCES account(id),name TEXT NOT NULL,UNIQUE(owner_id,name));
 CREATE TABLE IF NOT EXISTS club_code(id INTEGER PRIMARY KEY,club_id INTEGER NOT NULL REFERENCES club(id),hash TEXT NOT NULL UNIQUE,expires TEXT NOT NULL,used INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS club_team(id INTEGER PRIMARY KEY,club_id INTEGER NOT NULL REFERENCES club(id),team_id INTEGER NOT NULL REFERENCES team(id),status TEXT NOT NULL CHECK(status IN ('pending','approved','removed')));
 CREATE UNIQUE INDEX IF NOT EXISTS club_one_active ON club_team(team_id) WHERE status IN ('pending','approved');
 ''')
def now():return datetime.now(timezone.utc).isoformat()
def money(n):return f'£{n//100:,}.{n%100:02d}' if n>=0 else '−'+money(-n)
def amount(f):
 v=f.get('amount','').strip();check(bool(re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,2})?',v)),'Enter a positive GBP amount with up to two decimal places.');n=int(Decimal(v)*100);check(0<n<=10000000,'Amount must be between £0.01 and £100,000.');return n
def day(f,k='day',future=False):
 d=date.fromisoformat(f.get(k,''));check(future or d<=date.today(),'Actual transactions cannot be future dated.');return d.isoformat()
def manager(u,own):return u['role']=='manager' and own and own['approved']
def paid(c,cid):return one(c,'SELECT coalesce(sum(pence),0) n FROM fin_payment WHERE charge_id=? AND void=0',cid)['n']
def summary(c,tid):
 ch=one(c,'SELECT coalesce(sum(pence),0) n FROM fin_charge WHERE team_id=? AND void=0',tid)['n']; pay=one(c,'SELECT coalesce(sum(p.pence),0) n FROM fin_payment p JOIN fin_charge q ON q.id=p.charge_id WHERE q.team_id=? AND q.void=0 AND p.void=0',tid)['n']; ledger={r['direction']:r['n'] for r in allr(c,'SELECT direction,sum(pence) n FROM fin_entry WHERE team_id=? AND void=0 GROUP BY direction',tid)}; inc=pay+ledger.get('Income',0);exp=ledger.get('Expense',0);return dict(charged=ch,paid=pay,outstanding=ch-pay,income=inc,expense=exp,balance=inc-exp)
def totals(s):return '<p><b>Income '+money(s['income'])+' · Expenses '+money(s['expense'])+'</b></p><p>Net recorded cash '+money(s['balance'])+' · Outstanding charges '+money(s['outstanding'])+'</p><p>Charges '+money(s['charged'])+' · Payments received '+money(s['paid'])+'</p>'
def action_finance(c,u,csrf,a,f,own):
 check(u['role']=='manager','Manager account required.')
 if a=='club-create':
  name=text(f,'name',80);check(not one(c,'SELECT id FROM club WHERE owner_id=? AND name=?',u['id'],name),'Club already exists.');c.execute('INSERT INTO club(owner_id,name) VALUES(?,?)',(u['id'],name))
 elif a=='club-code':
  cid=number(f,'club');check(one(c,'SELECT id FROM club WHERE id=? AND owner_id=?',cid,u['id']),'Club not accessible.');code=secrets.token_urlsafe(18);c.execute('INSERT INTO club_code(club_id,hash,expires) VALUES(?,?,?)',(cid,hashlib.sha256(code.encode()).hexdigest(),(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat()));return ('html',page('Club invitation',card('Private one-use club code',f'<p><b>{e(code)}</b></p><p>Expires in 24 hours. Share only with intended test team manager. Club access includes aggregate team finances after approval.</p><a href="/clubs">Back to clubs</a>'),csrf,u))
 elif a=='club-join':
  check(manager(u,own),'Approved team required.');r=one(c,'SELECT * FROM club_code WHERE hash=?',hashlib.sha256(text(f,'code',64).encode()).hexdigest());check(r and not r['used'] and r['expires']>now(),'Invalid or expired club code.');check(not one(c,"SELECT id FROM club_team WHERE team_id=? AND status IN ('pending','approved')",own['id']),'Team already linked or pending.');c.execute("INSERT INTO club_team(club_id,team_id,status) VALUES(?,?,'pending')",(r['club_id'],own['id']));c.execute('UPDATE club_code SET used=1 WHERE id=?',(r['id'],))
 elif a in ('club-approve','club-remove'):
  r=one(c,'SELECT ct.*,cl.owner_id,t.manager_id,t.approved FROM club_team ct JOIN club cl ON cl.id=ct.club_id JOIN team t ON t.id=ct.team_id WHERE ct.id=?',number(f,'membership'));check(r and r['status']!='removed','Membership not accessible.');isowner=r['owner_id']==u['id'];isteam=manager(u,own) and r['manager_id']==u['id'] and r['team_id']==own['id'];check(isowner or (a=='club-remove' and isteam),'Membership not accessible.');check(a!='club-approve' or (r['status']=='pending' and r['approved']),'Pending approved team required.');c.execute('UPDATE club_team SET status=? WHERE id=?',('approved' if a=='club-approve' else 'removed',r['id']))
 else:
  check(manager(u,own),'Approved manager team required.');tid=own['id']
  if a=='fin-charge':
   mid=number(f,'member');check(one(c,'SELECT id FROM hub_member WHERE id=? AND team_id=? AND active=1',mid,tid),'Squad member not accessible.');l=one(c,'SELECT id FROM com_link WHERE member_id=? AND team_id=? AND active=1',mid,tid);title=text(f,'title',80);category=choice(f,'category',CATEGORIES);due=day(f,'due',True);n=amount(f);check(not one(c,'SELECT id FROM fin_charge WHERE member_id=? AND title=? AND due=? AND pence=? AND void=0',mid,title,due,n),'Identical active charge already recorded.');c.execute('INSERT INTO fin_charge(team_id,member_id,link_id,title,category,due,pence) VALUES(?,?,?,?,?,?,?)',(tid,mid,l['id'] if l else None,title,category,due,n))
  elif a=='fin-entry':
   c.execute('INSERT INTO fin_entry(team_id,direction,category,title,day,pence) VALUES(?,?,?,?,?,?)',(tid,choice(f,'direction',['Income','Expense']),choice(f,'category',CATEGORIES),text(f,'title',80),day(f),amount(f)))
  elif a=='fin-void-entry':
   r=one(c,'SELECT id FROM fin_entry WHERE id=? AND team_id=? AND void=0',number(f,'entry'),tid);check(r,'Entry not accessible.');c.execute('UPDATE fin_entry SET void=1 WHERE id=?',(r['id'],))
  elif a=='fin-void-payment':
   r=one(c,'SELECT p.id FROM fin_payment p JOIN fin_charge q ON q.id=p.charge_id WHERE p.id=? AND q.team_id=? AND p.void=0',number(f,'payment'),tid);check(r,'Payment not accessible.');c.execute('UPDATE fin_payment SET void=1 WHERE id=?',(r['id'],))
  else:
   r=one(c,'SELECT * FROM fin_charge WHERE id=? AND team_id=? AND void=0',number(f,'charge'),tid);check(r,'Charge not accessible.');p=paid(c,r['id'])
   if a=='fin-void-charge':check(p==0,'Reverse recorded payments before voiding charge.');c.execute('UPDATE fin_charge SET void=1 WHERE id=?',(r['id'],))
   elif a=='fin-payment':
    n=amount(f);check(n<=r['pence']-p,'Payment exceeds outstanding balance.');note=f.get('note','').strip();check(len(note)<=100,'Note too long.');c.execute('INSERT INTO fin_payment(charge_id,day,pence,note) VALUES(?,?,?,?)',(r['id'],day(f),n,note))
 return ('redirect','/clubs' if a.startswith('club-') else '/finance')
def amt():return label('Amount (£)',inp('amount','10.00','number','min="0.01" max="100000" step="0.01"'))
def datefield(k,title):return label(title,inp(k,date.today().isoformat(),'date'))
def cat():return label('Category',sel('category',opts(CATEGORIES)))
def finance_page(c,u,csrf):
 own=owner(c,u['role'],u['id']);body='<p class="note">Private GBP record keeping only. No money is collected or moved by PlayUp. Do not enter banking or card details. Use fictional data.</p>'
 if manager(u,own):
  import refinements
  tid=own['id'];body+=card(own['name']+' · finances',totals(summary(c,tid)))+refinements.subs_panel(csrf);members=allr(c,'SELECT * FROM hub_member WHERE team_id=? AND active=1 ORDER BY name',tid)
  if members:body+=card('New player charge',form(csrf,'fin-charge',label('Squad member',sel('member',[(m['id'],m['name']) for m in members]))+label('Description',inp('title',''))+cat()+datefield('due','Due date')+amt(),'Create charge'))
  for q in allr(c,'SELECT q.*,m.name FROM fin_charge q JOIN hub_member m ON m.id=q.member_id WHERE q.team_id=? ORDER BY q.id DESC',tid):
   p=paid(c,q['id']);remaining=q['pence']-p;status='Voided' if q['void'] else 'Paid' if not remaining else 'Overdue' if q['due']<date.today().isoformat() else 'Part paid' if p else 'Outstanding';b=f'<p>{e(q["title"])} · {e(q["category"])} · Due {e(q["due"])}</p><p>{money(q["pence"])} charged · {money(p)} paid · {money(remaining)} remaining · {pill(status)}</p>'
   for r in allr(c,'SELECT * FROM fin_payment WHERE charge_id=? ORDER BY id DESC',q['id']):b+=f'<p>{money(r["pence"])} · {e(r["day"])} · {e(r["note"])}'+(' · Voided</p>' if r['void'] else '</p>'+form(csrf,'fin-void-payment',hidden('payment',r['id']),'Void payment record'))
   if not q['void']:
    if remaining:b+=form(csrf,'fin-payment',hidden('charge',q['id'])+amt()+datefield('day','Received date')+label('Optional reference (no bank details)','<input name="note" maxlength="100">'),'Record payment')
    if not p:b+=form(csrf,'fin-void-charge',hidden('charge',q['id']),'Void charge')
   body+=card(q['name'],b)
  commitments=allr(c,"SELECT s.name,s.kind,s.day,s.fee FROM eco_booking b JOIN eco_service s ON s.id=b.service WHERE b.team_id=? AND b.state='accepted' AND b.expense_id IS NULL",tid)
  body+=card('Agreed booking fees (not yet recorded as paid)', ''.join(f'<p>{e(r["name"])} · {e(r["kind"])} · {e(r["day"])} · {money(r["fee"])}</p>' for r in commitments) or '<p>No outstanding booking fees.</p>')
  body+=card('Other income or expense',form(csrf,'fin-entry',label('Direction',sel('direction',opts(['Income','Expense'])))+cat()+label('Description',inp('title'))+datefield('day','Transaction date')+amt(),'Record transaction')+'<p class="muted">Do not enter player payments again here; they already count as income.</p>')
  for r in allr(c,'SELECT * FROM fin_entry WHERE team_id=? ORDER BY id DESC',tid):body+=card(r['direction']+' · '+r['title'],f'<p>{money(r["pence"])} · {e(r["category"])} · {e(r["day"])}</p>'+('<p>Voided</p>' if r['void'] else form(csrf,'fin-void-entry',hidden('entry',r['id']),'Void transaction')))
 elif u['role']=='parent':
  rows=allr(c,'SELECT q.*,t.name team_name,p.alias FROM fin_charge q JOIN com_link l ON l.id=q.link_id AND l.team_id=q.team_id AND l.member_id=q.member_id JOIN player p ON p.id=l.player_id JOIN team t ON t.id=l.team_id WHERE l.active=1 AND t.approved=1 AND p.parent_id=? AND q.void=0 ORDER BY q.due',u['id']);body+=card('Your player balances', ''.join(f'<p><b>{e(r["alias"])} · {e(r["team_name"])}</b><br>{e(r["title"])} · Due {e(r["due"])}<br>{money(r["pence"])} charged · {money(paid(c,r["id"]))} paid · {money(r["pence"]-paid(c,r["id"]))} outstanding</p><hr>' for r in rows) or '<p>No charges linked to your active team memberships.</p>')
 else:body+='<p>Approved team required.</p>'
 return page('Team finances',body,csrf,u)
def clubs_page(c,u,csrf):
 own=owner(c,u['role'],u['id']);body='<p class="note">Private club oversight. A team manager must opt in and the club owner must approve. Club owners see team-level totals, not individual charges or messages.</p>'
 if u['role']=='manager':
  body+=card('Create a club',form(csrf,'club-create',label('Fictional club name',inp('name')),'Create club'))
  for cl in allr(c,'SELECT * FROM club WHERE owner_id=? ORDER BY name',u['id']):
   b=form(csrf,'club-code',hidden('club',cl['id']),'Generate one-use team invitation');total={k:0 for k in ('charged','paid','outstanding','income','expense','balance')}
   for r in allr(c,"SELECT ct.*,t.name,t.age,t.approved FROM club_team ct JOIN team t ON t.id=ct.team_id WHERE ct.club_id=? AND ct.status!='removed' ORDER BY t.name",cl['id']):
    b+=f'<h3>{e(r["name"])} · {e(r["age"])} · {e(r["status"])}</h3>'
    if r['status']=='approved' and r['approved']:
     s=summary(c,r['team_id']);total={k:total[k]+s[k] for k in total};n=one(c,'SELECT count(*) n FROM hub_member WHERE team_id=? AND active=1',r['team_id'])['n'];b+=f'<p>{n} active squad slots</p>'+totals(s)
    elif r['status']=='pending':b+=form(csrf,'club-approve',hidden('membership',r['id']),'Approve team access')
    b+=form(csrf,'club-remove',hidden('membership',r['id']),'Remove team')
   body+=card(cl['name'],totals(total)+b)
  if manager(u,own):
   r=one(c,"SELECT ct.*,cl.name FROM club_team ct JOIN club cl ON cl.id=ct.club_id WHERE ct.team_id=? AND ct.status!='removed'",own['id']);body+=card(own['name']+' · Club membership',f'<p>{e(r["name"])} · {e(r["status"])}</p>'+form(csrf,'club-remove',hidden('membership',r['id']),'Leave club') if r else form(csrf,'club-join',label('Private club code',inp('code')),'Request to join club'))
 else:body+='<p>Club administration is for adult manager accounts only.</p>'
 return page('Club administration',body,csrf,u)
