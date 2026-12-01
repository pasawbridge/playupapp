"""Stage 5A: adult-only tournament and service booking workflows, fictional data."""
from datetime import date, datetime, timedelta
from itertools import combinations
from decimal import Decimal
import re
ACTIONS=set('eco-create eco-enter eco-entry eco-draw eco-score eco-knockout eco-award eco-service eco-request eco-decision eco-cancel eco-expense eco-withdraw'.split())
def bind(ns): globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','owner','text','number','choice','valid_time','valid_date','e','sel','opts','label','inp','form','hidden','card','pill','page','AGES','LEVELS'}})
def init(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS eco_tournament(id INTEGER PRIMARY KEY,organiser INTEGER NOT NULL REFERENCES account(id),name TEXT NOT NULL,age TEXT NOT NULL,level INTEGER NOT NULL,area TEXT NOT NULL,day TEXT NOT NULL,start TEXT NOT NULL,duration INTEGER NOT NULL,capacity INTEGER NOT NULL,groups_count INTEGER NOT NULL,fee INTEGER NOT NULL,state TEXT NOT NULL DEFAULT 'open',winner INTEGER REFERENCES team(id));
 CREATE TABLE IF NOT EXISTS eco_entry(id INTEGER PRIMARY KEY,tournament INTEGER NOT NULL REFERENCES eco_tournament(id),team_id INTEGER NOT NULL REFERENCES team(id),state TEXT NOT NULL DEFAULT 'pending',pool INTEGER,UNIQUE(tournament,team_id));
 CREATE TABLE IF NOT EXISTS eco_game(id INTEGER PRIMARY KEY,tournament INTEGER NOT NULL REFERENCES eco_tournament(id),stage TEXT NOT NULL,pool INTEGER,home INTEGER NOT NULL REFERENCES team(id),away INTEGER NOT NULL REFERENCES team(id),kickoff TEXT NOT NULL,home_score INTEGER,away_score INTEGER,winner INTEGER REFERENCES team(id));
 CREATE TABLE IF NOT EXISTS eco_service(id INTEGER PRIMARY KEY,provider INTEGER NOT NULL REFERENCES account(id),kind TEXT NOT NULL,name TEXT NOT NULL,detail TEXT NOT NULL,area TEXT NOT NULL,day TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,fee INTEGER NOT NULL,active INTEGER NOT NULL DEFAULT 1);
 CREATE TABLE IF NOT EXISTS eco_booking(id INTEGER PRIMARY KEY,service INTEGER NOT NULL REFERENCES eco_service(id),team_id INTEGER NOT NULL REFERENCES team(id),state TEXT NOT NULL DEFAULT 'pending',expense_id INTEGER REFERENCES fin_entry(id));
 CREATE UNIQUE INDEX IF NOT EXISTS eco_one_booking ON eco_booking(service) WHERE state='accepted';
 CREATE TABLE IF NOT EXISTS eco_award(tournament INTEGER PRIMARY KEY REFERENCES eco_tournament(id),team_id INTEGER NOT NULL REFERENCES team(id),title TEXT NOT NULL);
 ''')
 for table,col,ddl in [('eco_tournament','pitches','INTEGER NOT NULL DEFAULT 1'),('eco_game','pitch','INTEGER NOT NULL DEFAULT 1')]:
  if col not in [r[1] for r in c.execute('PRAGMA table_info('+table+')')]:c.execute(f'ALTER TABLE {table} ADD COLUMN {col} {ddl}')
def money(n): return f'£{n/100:,.2f}'
def fee(f):
 s=f.get('fee','');check(bool(re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,2})?',s)),'Enter a valid GBP fee.');return int(Decimal(s)*100)
def bound(f,k,lo,hi):
 n=number(f,k);check(lo<=n<=hi,'Invalid '+k);return n
def approved(u,own):return u['role']=='manager' and own and own['approved']
def tournament(c,tid):
 t=one(c,'SELECT * FROM eco_tournament WHERE id=?',tid);check(t,'Tournament not found.');return t
def standings(c,t,pool):
 rows={r['team_id']:dict(id=r['team_id'],name=r['name'],p=0,w=0,d=0,l=0,gf=0,ga=0,pts=0) for r in allr(c,"SELECT x.team_id,y.name FROM eco_entry x JOIN team y ON y.id=x.team_id WHERE x.tournament=? AND x.pool=? AND x.state='accepted'",t,pool)}
 for g in allr(c,"SELECT * FROM eco_game WHERE tournament=? AND pool=? AND stage='Group' AND home_score IS NOT NULL",t,pool):
  for i,j,a,b in [(g['home'],g['away'],g['home_score'],g['away_score']),(g['away'],g['home'],g['away_score'],g['home_score'])]:
   r=rows[i];r['p']+=1;r['gf']+=a;r['ga']+=b;r['w']+=a>b;r['d']+=a==b;r['l']+=a<b;r['pts']+=3 if a>b else 1 if a==b else 0
 return sorted(rows.values(),key=lambda x:(-x['pts'],-(x['gf']-x['ga']),-x['gf'],x['id']))
def game(c,t,stage,pool,h,a):
 rows=allr(c,'SELECT * FROM eco_game WHERE tournament=? ORDER BY kickoff,id',t['id']);base=datetime.fromisoformat(t['day']+'T'+t['start']);duration=timedelta(minutes=t['duration']);start=base
 if rows and t['pitches']==1:start=datetime.fromisoformat(t['day']+'T'+rows[-1]['kickoff'])+duration
 elif rows:
  earlier=[r for r in rows if r['stage']!=stage];related=[r for r in rows if r['home'] in (h,a) or r['away'] in (h,a)];prior=earlier+related
  if prior:start=max(datetime.fromisoformat(t['day']+'T'+r['kickoff'])+duration for r in prior)
 while True:
  check((start+duration).date().isoformat()==t['day'],'Schedule exceeds one day.');kick=start.strftime('%H:%M');busy={r['pitch'] for r in rows if r['kickoff']==kick};free=next((i for i in range(1,t['pitches']+1) if i not in busy),None)
  if free:break
  start+=duration
 c.execute('INSERT INTO eco_game(tournament,stage,pool,home,away,kickoff,pitch) VALUES(?,?,?,?,?,?,?)',(t['id'],stage,pool,h,a,kick,free))
def overlap(c,s,exclude=0):
 return one(c,"SELECT b.id FROM eco_booking b JOIN eco_service x ON x.id=b.service WHERE b.state='accepted' AND b.id<>? AND x.provider=? AND x.day=? AND x.start<? AND x.end>?",exclude,s['provider'],s['day'],s['end'],s['start'])
def action(c,u,csrf,a,f,own):
 check(u['role']=='manager','Adult manager/test provider account required.');aid=u['id']
 if a=='eco-create':
  check(approved(u,own),'Approved team required.');cap=bound(f,'capacity',4,12);groups=bound(f,'groups',1,2);check(cap in (4,6,8,10,12) and (groups==1 or cap>=6),'Choose 4, 6, 8, 10 or 12 teams; two groups require at least six.');duration=bound(f,'duration',5,90);pitches=bound({'pitches':f.get('pitches','1')},'pitches',1,4);day=valid_date(f);start=valid_time(f,'start');per=cap//groups;matches=groups*per*(per-1)//2+(1 if groups==1 else 3);check(datetime.fromisoformat(day+'T'+start)+timedelta(minutes=((matches+pitches-1)//pitches)*duration)<datetime.fromisoformat(day+'T23:59'),'Tournament schedule must fit in one day.');c.execute('INSERT INTO eco_tournament(organiser,name,age,level,area,day,start,duration,capacity,groups_count,fee,pitches) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(aid,text(f,'name',80),choice(f,'age',AGES),bound(f,'level',0,4),text(f,'area',100),day,start,duration,cap,groups,fee(f),pitches))
 elif a=='eco-enter':
  t=tournament(c,number(f,'tournament'));check(approved(u,own) and t['state']=='open' and t['day']>=date.today().isoformat() and own['age']==t['age'] and own['level']==t['level'],'Team must match the tournament age and level.');check(not one(c,'SELECT id FROM eco_entry WHERE tournament=? AND team_id=?',t['id'],own['id']),'Already entered.');c.execute('INSERT INTO eco_entry(tournament,team_id) VALUES(?,?)',(t['id'],own['id']))
 elif a in ('eco-entry','eco-draw','eco-score','eco-knockout','eco-award'):
  t=tournament(c,number(f,'tournament'));check(t['organiser']==aid,'Organiser only.');tid=t['id']
  if a=='eco-entry':
   r=one(c,'SELECT * FROM eco_entry WHERE id=? AND tournament=?',number(f,'entry'),tid);check(r and r['state']=='pending' and t['state']=='open','Entry not pending.');state=choice(f,'state',['accepted','declined']);check(state!='accepted' or one(c,"SELECT count(*) n FROM eco_entry WHERE tournament=? AND state='accepted'",tid)['n']<t['capacity'],'Tournament full.');c.execute('UPDATE eco_entry SET state=? WHERE id=?',(state,r['id']))
  elif a=='eco-draw':
   teams=allr(c,"SELECT team_id FROM eco_entry WHERE tournament=? AND state='accepted' ORDER BY id",tid);check(t['state']=='open' and len(teams)==t['capacity'],'Fill all team places before generating groups.');check(all(one(c,'SELECT id FROM team WHERE id=? AND approved=1 AND age=? AND level=?',r['team_id'],t['age'],t['level']) for r in teams),'An entered team is no longer eligible.');
   for p in range(t['groups_count']):
    ids=[r['team_id'] for r in teams[p::t['groups_count']]]
    for x in ids:c.execute('UPDATE eco_entry SET pool=? WHERE tournament=? AND team_id=?',(p,tid,x))
    for h,aw in combinations(ids,2):game(c,t,'Group',p,h,aw)
   c.execute("UPDATE eco_tournament SET state='groups' WHERE id=?",(tid,))
  elif a=='eco-score':
   g=one(c,'SELECT * FROM eco_game WHERE id=? AND tournament=?',number(f,'game'),tid);check(g and t['day']<=date.today().isoformat() and ((t['state']=='groups' and g['stage']=='Group') or (t['state']=='semis' and g['stage']=='Semi-final') or (t['state']=='final' and g['stage']=='Final')),'Result not editable at this stage.');h=bound(f,'home',0,99);aw=bound(f,'away',0,99);w=g['home'] if h>aw else g['away'] if aw>h else None
   if w is None and g['stage']!='Group':w=bound(f,'winner',1,2147483647);check(w in (g['home'],g['away']),'Choose the shootout winner for a drawn knockout game.')
   for teamid,score in [(g['home'],h),(g['away'],aw)]:
    stats=one(c,'SELECT coalesce(sum(s.goals),0) g,coalesce(sum(s.assists),0) a FROM ref_tstat s JOIN hub_member m ON m.id=s.member_id WHERE s.game_id=? AND m.team_id=?',g['id'],teamid);check(stats['g']<=score and stats['a']<=score,'Correct player statistics before lowering team score.')
   c.execute('UPDATE eco_game SET home_score=?,away_score=?,winner=? WHERE id=?',(h,aw,w,g['id']))
  elif a=='eco-knockout':
   check(t['state'] in ('groups','semis','final'),'Stage cannot advance.');check(not one(c,'SELECT id FROM eco_game WHERE tournament=? AND home_score IS NULL',tid),'Record every current result first.')
   if t['state']=='groups':
    aa=standings(c,tid,0);bb=standings(c,tid,1) if t['groups_count']==2 else []
    def key(r):return (r['pts'],r['gf']-r['ga'],r['gf'])
    for group in [aa]+([bb] if bb else []):
     check(key(group[1])!=key(group[2]) and (not bb or key(group[0])!=key(group[1])),'Qualification or seeding tied on points, goal difference and goals scored. Formal tie-break resolution not implemented.')
    if bb:game(c,t,'Semi-final',None,aa[0]['id'],bb[1]['id']);game(c,t,'Semi-final',None,bb[0]['id'],aa[1]['id']);state='semis'
    else:game(c,t,'Final',None,aa[0]['id'],aa[1]['id']);state='final'
    c.execute('UPDATE eco_tournament SET state=? WHERE id=?',(state,tid))
   elif t['state']=='semis':
    w=allr(c,"SELECT winner FROM eco_game WHERE tournament=? AND stage='Semi-final' ORDER BY id",tid);game(c,t,'Final',None,w[0]['winner'],w[1]['winner']);c.execute("UPDATE eco_tournament SET state='final' WHERE id=?",(tid,))
   else:
    w=one(c,"SELECT winner FROM eco_game WHERE tournament=? AND stage='Final'",tid)['winner'];c.execute("UPDATE eco_tournament SET state='finished',winner=? WHERE id=?",(w,tid));c.execute('INSERT INTO eco_award VALUES(?,?,?)',(tid,w,t['name']+' – champions'))
  else:check(False,'Team trophy is generated automatically.')
 elif a=='eco-service':
  kind=choice(f,'kind',['Referee','Pitch']);start=valid_time(f,'start');end=valid_time(f,'end');check(start<end,'End must be after start.');c.execute('INSERT INTO eco_service(provider,kind,name,detail,area,day,start,end,fee) VALUES(?,?,?,?,?,?,?,?,?)',(aid,kind,text(f,'name',80),text(f,'detail',120),text(f,'area',100),valid_date(f),start,end,fee(f)))
 elif a=='eco-request':
  s=one(c,'SELECT * FROM eco_service WHERE id=?',number(f,'service'));check(approved(u,own) and s and s['active'] and s['provider']!=aid and s['day']>=date.today().isoformat(),'Service not bookable.');check(not one(c,"SELECT id FROM eco_booking WHERE service=? AND (state='accepted' OR (state='pending' AND team_id=?))",s['id'],own['id']),'Already booked or requested.');c.execute('INSERT INTO eco_booking(service,team_id) VALUES(?,?)',(s['id'],own['id']))
 elif a=='eco-withdraw':
  s=one(c,'SELECT * FROM eco_service WHERE id=? AND provider=?',number(f,'service'),aid);check(s and s['active'] and not one(c,"SELECT id FROM eco_booking WHERE service=? AND state='accepted'",s['id']),'Cancel accepted bookings first.');c.execute('UPDATE eco_service SET active=0 WHERE id=?',(s['id'],));c.execute("UPDATE eco_booking SET state='withdrawn' WHERE service=? AND state='pending'",(s['id'],))
 else:
  r=one(c,'SELECT b.*,s.provider,s.kind,s.name,s.day,s.start,s.end,s.fee,s.active,t.manager_id FROM eco_booking b JOIN eco_service s ON s.id=b.service JOIN team t ON t.id=b.team_id WHERE b.id=?',number(f,'booking'));check(r and aid in (r['provider'],r['manager_id']),'Booking not accessible.');bid=r['id']
  if a=='eco-decision':
   check(aid==r['provider'] and r['state']=='pending' and r['active'] and r['day']>=date.today().isoformat(),'Provider decision only.');state=choice(f,'state',['accepted','declined']);
   if state=='accepted':
    check(not one(c,"SELECT id FROM eco_booking WHERE service=? AND state='accepted'",r['service']) and not overlap(c,r),'Service already booked or provider time overlaps.');c.execute("UPDATE eco_booking SET state='withdrawn' WHERE service=? AND id<>? AND state='pending'",(r['service'],bid))
   c.execute('UPDATE eco_booking SET state=? WHERE id=?',(state,bid))
  elif a=='eco-cancel':
   check(r['state'] in ('pending','accepted') and not r['expense_id'] and r['day']>=date.today().isoformat(),'Booking cannot be cancelled.');c.execute("UPDATE eco_booking SET state='cancelled' WHERE id=?",(bid,))
  elif a=='eco-expense':
   check(aid==r['manager_id'] and r['state']=='accepted' and not r['expense_id'] and r['day']<=date.today().isoformat() and r['fee']>0,'Record actual payment once, on or after booking date.');eid=c.execute("INSERT INTO fin_entry(team_id,direction,category,title,day,pence) VALUES(?,'Expense',?,?,?,?)",(r['team_id'],'Pitch hire' if r['kind']=='Pitch' else 'Referee fees',r['kind']+' booking: '+r['name'],date.today().isoformat(),r['fee'])).lastrowid;c.execute('UPDATE eco_booking SET expense_id=? WHERE id=?',(eid,bid))
 return ('redirect','/ecosystem')
def calendar_entries(c,tid,linked=False):
 rows=[]
 for r in allr(c,"SELECT g.*,t.day,t.area,t.name,h.name home_name,a.name away_name FROM eco_game g JOIN eco_tournament t ON t.id=g.tournament JOIN team h ON h.id=g.home JOIN team a ON a.id=g.away WHERE g.home=? OR g.away=?",tid,tid):rows.append(dict(day=r['day'],time=r['kickoff'],title=r['name']+': '+r['home_name']+' v '+r['away_name'],kind='Tournament '+r['stage'],venue=r['area']+' · Pitch '+str(r['pitch']),status='played' if r['home_score'] is not None else 'scheduled',id=None))
 for r in allr(c,"SELECT s.* FROM eco_booking b JOIN eco_service s ON s.id=b.service WHERE b.team_id=? AND b.state='accepted'",tid):
  if linked and r['kind']=='Referee':continue
  rows.append(dict(day=r['day'],time=r['start']+'–'+r['end'],title=r['kind']+' booking'+('' if linked else ': '+r['name']),kind=r['kind'],venue=r['area'],status='confirmed',id=None))
 return rows
def ecosystem_page(c,u,csrf,query):
 own=owner(c,u['role'],u['id']);aid=u['id'];b='<p class="note">Private fictional-data testing only. Provider details and tournament eligibility are not independently verified. Follow age-group competition rules. No funds collected.</p>'
 if u['role']!='manager':return page('Grassroots hub',b+'<p>Team bookings appear in your linked calendar.</p>',csrf,u)
 def field(k,title,typ='text',v=''):return label(title,inp(k,v,typ,'min="0" step="0.01"' if k=='fee' else ''))
 def act(a,fields,caption):return form(csrf,a,''.join(hidden(k,v) for k,v in fields.items()),caption)
 if approved(u,own):
  b+=card('Organise a tournament',form(csrf,'eco-create',field('name','Tournament name')+label('Age',sel('age',opts(AGES),'U10'))+label('Level',sel('level',list(enumerate(LEVELS)),2))+field('area','Location')+field('day','Date','date',date.today().isoformat())+field('start','First kick-off','time','09:00')+field('duration','Minutes per slot','number',20)+label('Teams',sel('capacity',[(4,4),(6,6),(8,8),(10,10),(12,12)]))+label('Groups',sel('groups',[(1,1),(2,2)]))+label('Pitches',sel('pitches',[(i,i) for i in range(1,5)]))+field('fee','Entry fee GBP','number','0'),'Create tournament'))
 age=query.get('age','');area=query.get('area','').strip().lower();kind=query.get('kind','');day=query.get('day',''); detail=query.get('detail','').strip().lower(); max_fee=query.get('max_fee',''); fee_limit=int(Decimal(max_fee)*100) if re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,2})?',max_fee) else None
 b+='<section><h2>Find tournaments and services</h2><form method="get" action="/ecosystem">'+label('Age (tournaments)',sel('age',[('','All')]+opts(AGES),age))+label('Area contains',f'<input name="area" value="{e(area)}">')+label('Service type',sel('kind',[('','All'),('Pitch','Pitch'),('Referee','Referee')],kind))+label('Date',f'<input type="date" name="day" value="{e(day)}">')+label('Service details (e.g. 7v7, grass)',f'<input name="detail" value="{e(detail)}">')+label('Maximum fee (£)',f'<input type="number" min="0" step="0.01" name="max_fee" value="{e(max_fee)}">')+'<button>Filter</button></form></section>'
 for t in allr(c,'SELECT * FROM eco_tournament ORDER BY day,id'):
  mine=t['organiser']==aid;entry=one(c,'SELECT * FROM eco_entry WHERE tournament=? AND team_id=?',t['id'],own['id']) if own else None
  if not mine and not entry and (t['state']!='open' or (age and age!=t['age']) or (area and area not in t['area'].lower()) or (day and day!=t['day']) or (fee_limit is not None and t['fee']>fee_limit)):continue
  tid=t['id'];base={'tournament':tid};s=f'<p>{e(t["age"])} · {e(LEVELS[t["level"]])} · {e(t["day"])} · {e(t["area"])} · {money(t["fee"])} · {pill(t["state"])}</p>'
  if entry:s+=f'<p>Your entry: {pill(entry["state"])}</p>'
  elif approved(u,own) and t['state']=='open' and own['age']==t['age'] and own['level']==t['level']:s+=act('eco-enter',base,'Request team entry')
  if mine:
   for r in allr(c,'SELECT x.*,y.name FROM eco_entry x JOIN team y ON y.id=x.team_id WHERE tournament=? ORDER BY x.id',tid):
    s+=f'<p>{e(r["name"])} · {pill(r["state"])}</p>'
    if r['state']=='pending' and t['state']=='open':
     for st in ['accepted','declined']:s+=act('eco-entry',{**base,'entry':r['id'],'state':st},st.title())
   if t['state']=='open':s+=act('eco-draw',base,'Generate group fixtures')
   if t['state'] in ('groups','semis','final'):s+=act('eco-knockout',base,'Advance to next stage / finish')
  if t['state']!='open' and (mine or (entry and entry['state']=='accepted')):
   for p in range(t['groups_count']):
    s+=f'<h3>Group {chr(65+p)}</h3><p>Team · P · W · D · L · GD · Pts</p>'
    for r in standings(c,tid,p):s+=f'<p>{e(r["name"])} · {r["p"]} · {r["w"]} · {r["d"]} · {r["l"]} · {r["gf"]-r["ga"]} · {r["pts"]}</p>'
   for g in allr(c,'SELECT g.*,h.name hn,a.name an FROM eco_game g JOIN team h ON h.id=g.home JOIN team a ON a.id=g.away WHERE tournament=? ORDER BY g.id',tid):
    s+=f'<p>{e(g["stage"])} · {e(g["kickoff"])} · Pitch {g["pitch"]} · {e(g["hn"])} v {e(g["an"])} · '+('Awaiting result' if g['home_score'] is None else f'{g["home_score"]}–{g["away_score"]}')+'</p>'
    import refinements
    s+=refinements.tournament_panel(c,u,csrf,g,own)
    if mine and {'groups':'Group','semis':'Semi-final','final':'Final'}.get(t['state'])==g['stage']:
     s+=form(csrf,'eco-score',hidden('tournament',tid)+hidden('game',g['id'])+field('home','Home goals','number',g['home_score'] or 0)+field('away','Away goals','number',g['away_score'] or 0)+(label('Shootout winner if drawn',sel('winner',[(g['home'],g['hn']),(g['away'],g['an'])])) if g['stage']!='Group' else ''),'Save score')
   if t['winner']:s+='<p><b>Champions: '+e(one(c,'SELECT name FROM team WHERE id=?',t['winner'])['name'])+'</b></p>'
  b+=card(t['name'],s)
 b+=card('Advertise referee or pitch availability',form(csrf,'eco-service',label('Type',sel('kind',opts(['Referee','Pitch'])))+field('name','Provider or pitch name')+field('detail','Qualifications / pitch size and surface (self-declared)')+field('area','Area')+field('day','Date','date',date.today().isoformat())+field('start','Start','time','09:00')+field('end','End','time','10:00')+field('fee','Agreed fee in GBP','number','0'),'Publish slot'))
 for s in allr(c,'SELECT * FROM eco_service ORDER BY day,start,id'):
  mine=s['provider']==aid;bookings=allr(c,'SELECT b.*,t.name team,t.manager_id FROM eco_booking b JOIN team t ON t.id=b.team_id WHERE b.service=? ORDER BY b.id',s['id']);related=[r for r in bookings if mine or r['manager_id']==aid];busy=any(r['state']=='accepted' for r in bookings)
  if not mine and not related and (not s['active'] or busy or (area and area not in s['area'].lower()) or (kind and kind!=s['kind']) or (day and day!=s['day']) or (detail and detail not in s['detail'].lower()) or (fee_limit is not None and s['fee']>fee_limit)):continue
  x=f'<p>{e(s["kind"])} · {e(s["detail"])} · {e(s["area"])} · {e(s["day"])} · {e(s["start"])}–{e(s["end"])} · {money(s["fee"])}</p>'
  if approved(u,own) and not mine and s['active'] and not busy and not any(r['state']=='pending' and r['team_id']==own['id'] for r in related):x+=act('eco-request',{'service':s['id']},'Request booking')
  if mine and s['active'] and not busy:x+=act('eco-withdraw',{'service':s['id']},'Withdraw slot')
  for r in related:
   x+=f'<p>{e(r["team"])} · {pill(r["state"])}</p>';bf={'booking':r['id']}
   if mine and r['state']=='pending':
    for st in ['accepted','declined']:x+=act('eco-decision',{**bf,'state':st},st.title())
   if r['state'] in ('pending','accepted') and not r['expense_id']:x+=act('eco-cancel',bf,'Cancel booking')
   if r['manager_id']==aid and r['state']=='accepted' and not r['expense_id'] and s['fee']>0:x+=act('eco-expense',bf,'Record actual fee paid (on/after booking date)')
   if r['expense_id']:x+='<p>Expense recorded</p>'
  b+=card(s['name'],x)
 if approved(u,own):
  b+=card('Team tournament trophies',''.join('<p>'+e(r['title'])+'</p>' for r in allr(c,'SELECT title FROM eco_award WHERE team_id=?',own['id'])) or '<p>No tournament trophies yet.</p>')
  b+='<p>Group order: points, goal difference, goals scored. Exact ties affecting qualification or seeding block progression. For guest players use the existing permission-checked guest marketplace.</p>'
 return page('Grassroots hub',b,csrf,u)
