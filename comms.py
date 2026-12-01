"""Stage 2B: private team calendars, roster links, polls and adult communications."""
import secrets, hashlib, hmac
from integration import marketplace_entries
from datetime import date, timedelta, datetime, timezone
ACTIONS={'com-link','com-join','com-revoke','com-event','com-event-status','com-weekly','com-poll','com-vote','com-close','com-message','com-announce'}
def bind(ns): globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','owner','text','number','choice','valid_time','valid_date','e','sel','opts','label','inp','form','hidden','card','pill','page'}})
def init_comms(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS com_code(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),member_id INTEGER NOT NULL REFERENCES hub_member(id),hash TEXT NOT NULL UNIQUE,expires TEXT NOT NULL,used INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS com_link(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),member_id INTEGER NOT NULL REFERENCES hub_member(id),player_id INTEGER NOT NULL REFERENCES player(id),active INTEGER NOT NULL DEFAULT 1,joined TEXT NOT NULL);
 CREATE UNIQUE INDEX IF NOT EXISTS com_active_member ON com_link(member_id) WHERE active=1;
 CREATE UNIQUE INDEX IF NOT EXISTS com_active_player ON com_link(team_id,player_id) WHERE active=1;
 CREATE TABLE IF NOT EXISTS com_event(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),title TEXT NOT NULL,kind TEXT NOT NULL,day TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,venue TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'scheduled');
 CREATE TABLE IF NOT EXISTS com_weekly(team_id INTEGER PRIMARY KEY REFERENCES team(id),enabled INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS com_poll(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),title TEXT NOT NULL,day TEXT NOT NULL,auto INTEGER NOT NULL DEFAULT 0,closed INTEGER NOT NULL DEFAULT 0);
 CREATE UNIQUE INDEX IF NOT EXISTS com_auto_poll ON com_poll(team_id,day) WHERE auto=1;
 CREATE TABLE IF NOT EXISTS com_vote(poll_id INTEGER NOT NULL REFERENCES com_poll(id),link_id INTEGER NOT NULL REFERENCES com_link(id),answer TEXT NOT NULL,PRIMARY KEY(poll_id,link_id));
 CREATE TABLE IF NOT EXISTS com_message(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),link_id INTEGER REFERENCES com_link(id),sender INTEGER NOT NULL REFERENCES account(id),body TEXT NOT NULL,created TEXT NOT NULL);
 ''')
def now():return datetime.now(timezone.utc).isoformat(timespec='microseconds')
def digest_code(v):return hashlib.sha256(v.encode()).hexdigest()
def manager(c,u,own):return u['role']=='manager' and own and own['approved']
def links(c,tid):return allr(c,'SELECT l.*,m.name,p.alias,p.parent_id FROM com_link l JOIN hub_member m ON m.id=l.member_id JOIN player p ON p.id=l.player_id WHERE l.team_id=? AND l.active=1 ORDER BY m.name',tid)
def parent_links(c,u):return allr(c,'SELECT l.*,t.name team_name,m.name member_name,p.alias FROM com_link l JOIN team t ON t.id=l.team_id JOIN player p ON p.id=l.player_id JOIN hub_member m ON m.id=l.member_id WHERE p.parent_id=? AND l.active=1 AND t.approved=1 ORDER BY t.name,p.alias',u['id'])
def allowed_link(c,u,own,lid):
 l=one(c,'SELECT l.*,p.parent_id,t.manager_id,t.approved FROM com_link l JOIN player p ON p.id=l.player_id JOIN team t ON t.id=l.team_id WHERE l.id=? AND l.active=1',lid)
 check(l and l['approved'] and ((u['role']=='parent' and l['parent_id']==u['id']) or (manager(c,u,own) and l['team_id']==own['id'] and l['manager_id']==u['id'])),'Team membership not accessible.');return l
def refresh_weekly(c,tid):
 setting=one(c,'SELECT enabled FROM com_weekly WHERE team_id=?',tid)
 if not setting or not setting['enabled']:return
 today=date.today(); monday=today-timedelta(days=today.weekday())
 for offset,title in [(5,'Saturday availability'),(6,'Sunday availability')]:
  day=monday+timedelta(days=offset)
  if day>=today:c.execute('INSERT OR IGNORE INTO com_poll(team_id,title,day,auto) VALUES(?,?,?,1)',(tid,title,day.isoformat()))
def action_comms(c,u,csrf,a,f,own):
 if a=='com-join':
  check(u['role']=='parent' and own,'Select your player first.'); code=text(f,'code',64); r=one(c,'SELECT co.*,t.age,t.approved,m.active FROM com_code co JOIN team t ON t.id=co.team_id JOIN hub_member m ON m.id=co.member_id WHERE co.hash=?',digest_code(code));check(r and not r['used'] and r['expires']>now() and r['approved'] and r['active'] and r['age']==own['age'],'Code invalid, expired, or wrong age group.');check(not one(c,'SELECT id FROM com_link WHERE active=1 AND (member_id=? OR (team_id=? AND player_id=?))',r['member_id'],r['team_id'],own['id']),'Player or squad slot already linked.');c.execute('INSERT INTO com_link(team_id,member_id,player_id,joined) VALUES(?,?,?,?)',(r['team_id'],r['member_id'],own['id'],now()));c.execute('UPDATE com_code SET used=1 WHERE member_id=?',(r['member_id'],))
 elif a=='com-revoke':
  l=allowed_link(c,u,own,number(f,'link'));from development import archive_link;archive_link(c,l);c.execute('UPDATE com_link SET active=0 WHERE id=?',(l['id'],));c.execute('UPDATE com_code SET used=1 WHERE member_id=?',(l['member_id'],))
 elif a=='com-vote':
  check(u['role']=='parent','Parent account required.');l=allowed_link(c,u,own,number(f,'link'));p=one(c,'SELECT * FROM com_poll WHERE id=? AND team_id=?',number(f,'poll'),l['team_id']);check(p and not p['closed'] and p['day']>=date.today().isoformat(),'Poll is closed or not accessible.');answer=choice(f,'answer',['Yes','No','Maybe']);c.execute('INSERT INTO com_vote VALUES(?,?,?) ON CONFLICT(poll_id,link_id) DO UPDATE SET answer=excluded.answer',(p['id'],l['id'],answer))
 elif a=='com-message':
  l=allowed_link(c,u,own,number(f,'link'));from production import message_allowed;message_allowed(c,l['parent_id'],l['manager_id']);c.execute('INSERT INTO com_message(team_id,link_id,sender,body,created) VALUES(?,?,?,?,?)',(l['team_id'],l['id'],u['id'],text(f,'body',1500),now()))
 else:
  check(manager(c,u,own),'Approved manager required.');tid=own['id']
  if a=='com-link':
   mid=number(f,'member');check(one(c,'SELECT id FROM hub_member WHERE id=? AND team_id=? AND active=1',mid,tid),'Squad slot not accessible.');check(not one(c,'SELECT id FROM com_link WHERE member_id=? AND active=1',mid),'Squad slot already linked.');c.execute('UPDATE com_code SET used=1 WHERE member_id=?',(mid,));code=secrets.token_urlsafe(18);exp=(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(timespec='microseconds');c.execute('INSERT INTO com_code(team_id,member_id,hash,expires) VALUES(?,?,?,?)',(tid,mid,digest_code(code),exp));return ('html',page('Private invitation code',card('Share privately with the parent',f'<p><b>{e(code)}</b></p><p>Expires in 24 hours; one use only. Parent must select their player and enter this code in Team calendar. Confirm the adult independently before sharing.</p><a href="/calendar">Back to calendar</a>'),csrf,u))
  if a=='com-event':
   start=valid_time(f,'start');end=valid_time(f,'end');check(start<end,'End must be after start.');c.execute('INSERT INTO com_event(team_id,title,kind,day,start,end,venue) VALUES(?,?,?,?,?,?,?)',(tid,text(f,'title',80),choice(f,'kind',['Training','Meeting','Social','Other']),valid_date(f),start,end,text(f,'venue',100)))
  elif a=='com-event-status':
   event=one(c,'SELECT * FROM com_event WHERE id=? AND team_id=?',number(f,'event'),tid);check(event,'Event not accessible.');c.execute('UPDATE com_event SET status=? WHERE id=?',(choice(f,'status',['scheduled','cancelled']),event['id']))
  elif a=='com-weekly':
   enabled=int(choice(f,'enabled',['0','1']));c.execute('INSERT INTO com_weekly VALUES(?,?) ON CONFLICT(team_id) DO UPDATE SET enabled=excluded.enabled',(tid,enabled));refresh_weekly(c,tid)
  elif a=='com-poll':c.execute('INSERT INTO com_poll(team_id,title,day) VALUES(?,?,?)',(tid,text(f,'title',80),valid_date(f)))
  elif a=='com-close':
   p=one(c,'SELECT * FROM com_poll WHERE id=? AND team_id=?',number(f,'poll'),tid);check(p,'Poll not accessible.');c.execute('UPDATE com_poll SET closed=1 WHERE id=?',(p['id'],))
  elif a=='com-announce':
   from production import message_allowed
   message_allowed(c,u['id']);c.execute('INSERT INTO com_message(team_id,sender,body,created) VALUES(?,?,?,?)',(tid,u['id'],text(f,'body',1500),now()))
 return ('redirect','/messages' if a in ('com-message','com-announce') else '/calendar')
def calendar_entries(c,tid,linked=False):
 rows=[dict(day=r['day'],time=r['start']+'–'+r['end'],title=r['title'],kind=r['kind'],venue=r['venue'],status=r['status'],id=r['id']) for r in allr(c,'SELECT * FROM com_event WHERE team_id=?',tid)]
 rows += [dict(day=r['day'],time=r['kickoff'],title='vs '+r['opponent'],kind=r['kind'],venue=r['venue'],status=r['status'],id=None) for r in allr(c,'SELECT f.* FROM hub_fixture f JOIN hub_season s ON s.id=f.season_id WHERE s.team_id=?',tid)]
 rows+=marketplace_entries(c,team=tid,linked=linked)
 from ecosystem import calendar_entries as eco_calendar
 rows+=eco_calendar(c,tid,linked=linked)
 from opportunities import calendar_entries as opp_calendar
 rows+=opp_calendar(c,team=tid)
 return sorted(rows,key=lambda r:(r['day'],r['time']))
def event_cards(c,tid,csrf,edit=False):
 result=''
 for r in calendar_entries(c,tid,linked=not edit):
  b=f'<p><b>{e(r["title"])}</b> · {e(r["kind"])} · {pill(r["status"])}</p><p>{e(r["day"])} · {e(r["time"])} · {e(r["venue"])}</p>'
  if edit and r['id'] is not None:b+=form(csrf,'com-event-status',hidden('event',r['id'])+hidden('status','cancelled' if r['status']=='scheduled' else 'scheduled'),'Cancel event' if r['status']=='scheduled' else 'Restore event')
  result+=b+'<hr>'
 return result or '<p class="muted">No calendar entries yet.</p>'
def calendar_page(c,u,csrf):
 own=owner(c,u['role'],u['id']);body=''
 if manager(c,u,own):
  tid=own['id'];refresh_weekly(c,tid);ls=links(c,tid);body=f'<p class="note">{e(own["name"])} · Private team calendar</p>'
  members=allr(c,'SELECT * FROM hub_member WHERE team_id=? AND active=1 ORDER BY name',tid);linked={l['member_id'] for l in ls};unlinked=[m for m in members if m['id'] not in linked]
  body+=card('Connect parents', ''.join(f'<p>{e(l["name"])} · Linked</p>'+form(csrf,'com-revoke',hidden('link',l['id']),'Remove access') for l in ls)+(form(csrf,'com-link',label('Squad slot',sel('member',[(m['id'],m['name']) for m in unlinked])),'Generate private join code') if unlinked else '<p>Add unlinked squad members in Team hub first.</p>'))
  body+=card('Team calendar',event_cards(c,tid,csrf,True));body+=card('Add training or event',form(csrf,'com-event',label('Title',inp('title','Training'))+label('Type',sel('kind',opts(['Training','Meeting','Social','Other'])))+label('Date',inp('day',date.today().isoformat(),'date'))+label('Starts',inp('start','17:00','time'))+label('Ends',inp('end','18:00','time'))+label('Venue',inp('venue')),'Add event'))
  setting=one(c,'SELECT enabled FROM com_weekly WHERE team_id=?',tid);enabled=bool(setting and setting['enabled']);body+=card('Weekly availability',f'<p>Automatic Saturday and Sunday polls: {"On" if enabled else "Off"}. Created on the first calendar visit each week; no push alerts yet.</p>'+form(csrf,'com-weekly',hidden('enabled',0 if enabled else 1),'Turn off' if enabled else 'Turn on')+form(csrf,'com-poll',label('Poll title',inp('title','Match availability'))+label('Date',inp('day',date.today().isoformat(),'date')),'Create poll'))
  for p in allr(c,'SELECT * FROM com_poll WHERE team_id=? ORDER BY day DESC,id DESC',tid):
   votes={v['link_id']:v['answer'] for v in allr(c,'SELECT * FROM com_vote WHERE poll_id=?',p['id'])};counts={a:sum(votes.get(l['id'])==a for l in ls) for a in ('Yes','No','Maybe')};nr=len(ls)-sum(counts.values());closed=p['closed'] or p['day']<date.today().isoformat();b=f'<p>{e(p["day"])} · {"Closed" if closed else "Open"}</p><p>Yes {counts["Yes"]} · No {counts["No"]} · Maybe {counts["Maybe"]} · Awaiting {nr}</p>'+''.join(f'<p>{e(l["name"])} · {e(votes.get(l["id"],"Awaiting"))}</p>' for l in ls)
   body+=card(p['title'],b+('' if closed else form(csrf,'com-close',hidden('poll',p['id']),'Close poll')))
 elif u['role']=='parent':
  from opportunities import calendar_entries as opp_calendar
  bookings=marketplace_entries(c,parent=u['id'])+opp_calendar(c,parent=u['id']);body+=card('Your marketplace bookings',''.join(f'<p>{e(r["title"])} · {e(r["day"])} {e(r["time"])} · {e(r["venue"])} · {e(r["status"])}</p>' for r in sorted(bookings,key=lambda r:(r['day'],r['time']))) or '<p>No accepted guest appearances, trials or football opportunities.</p>')
  body+=card('Join your team',f'<p>Selected player: {e(own["alias"]) if own else "None — add a profile first"}</p>'+ (form(csrf,'com-join',label('Private manager code',inp('code')),'Join team') if own else '<a href="/">Add player</a>'))
  for l in parent_links(c,u):
   tid=l['team_id'];refresh_weekly(c,tid);b=event_cards(c,tid,csrf)
   for p in allr(c,'SELECT * FROM com_poll WHERE team_id=? ORDER BY day DESC,id DESC',tid):
    v=one(c,'SELECT answer FROM com_vote WHERE poll_id=? AND link_id=?',p['id'],l['id']);closed=p['closed'] or p['day']<date.today().isoformat();b+=f'<p><b>{e(p["title"])}</b> · {e(p["day"])} · {e(v["answer"] if v else "Not answered")}</p>'+( '<p>Closed</p>' if closed else form(csrf,'com-vote',hidden('poll',p['id'])+hidden('link',l['id'])+sel('answer',opts(['Yes','No','Maybe']),v['answer'] if v else 'Maybe'),'Save availability'))
   body+=card(l['team_name']+' · '+l['alias'],b+form(csrf,'com-revoke',hidden('link',l['id']),'Leave team access'))
 else:body='<p>Approved manager team required.</p>'
 return page('Team calendar',body,csrf,u)
def message_page(c,u,csrf):
 own=owner(c,u['role'],u['id']);body='<p class="muted">Private adult-only messages. Messages refresh automatically while this page is open. No children’s accounts or public chat.</p>'
 def feed(rows):return ''.join(f'<p><b>{"You" if r["sender"]==u["id"] else "Manager" if r["role"]=="manager" else "Parent"}</b> · <span class="muted">{e(r["created"][:16].replace("T"," "))} UTC</span><br>{e(r["body"])}</p>' for r in rows) or '<p class="muted">No messages yet.</p>'
 def wrapped(key,rows):return f'<div data-feed="{e(key)}">'+feed(rows)+'</div>'
 def thread(l):return wrapped("thread-"+str(l['id']),allr(c,'SELECT m.*,a.role FROM com_message m JOIN account a ON a.id=m.sender WHERE m.link_id=? ORDER BY m.id',l['id']))+form(csrf,'com-message',hidden('link',l['id'])+label('Message','<textarea name="body" maxlength="1500" required style="width:100%;min-height:70px"></textarea>'),'Send message')
 if manager(c,u,own):
  tid=own['id'];body+=card('Team announcements',wrapped('announcement-'+str(tid),allr(c,'SELECT m.*,a.role FROM com_message m JOIN account a ON a.id=m.sender WHERE m.team_id=? AND m.link_id IS NULL ORDER BY m.id',tid))+form(csrf,'com-announce',label('Announcement','<textarea name="body" maxlength="1500" required style="width:100%;min-height:70px"></textarea>'),'Post to team'))
  for l in links(c,tid):body+=card('Parent of '+l['name'],thread(l))
 elif u['role']=='parent':
  for l in parent_links(c,u):
   body+=card(l['team_name']+' announcements',wrapped('announcement-'+str(l['id']),allr(c,'SELECT m.*,a.role FROM com_message m JOIN account a ON a.id=m.sender WHERE m.team_id=? AND m.link_id IS NULL AND m.created>=? ORDER BY m.id',l['team_id'],l['joined'])))+card('Manager · '+l['alias'],thread(l))
 else:body+='<p>Approved team required.</p>'
 return page('Team messages',body+'<script src="/messages.js" defer></script>',csrf,u)
