"""Stage 4: private player development, career records and reusable training plans."""
from datetime import date
from urllib.parse import parse_qs
from comms import parent_links
from teamhub import scoped
ACTIONS={'dev-report','dev-release','dev-award','dev-archive','dev-forget','dev-plan','dev-drill','dev-remove-drill','dev-delete-plan'}
DRILLS={
 'Passing gates':(10,'Pairs pass through cone gates with both feet; move to a new gate after five passes.'),
 'First touch':(10,'Receive across the body, take the first touch into space, then pass. Alternate feet.'),
 '1v1 dribbling':(12,'In a small channel, attacker tries to dribble over the end line. Rotate roles and rest regularly.'),
 'Finishing':(12,'Receive a short pass, look up and place a shot at a target. Rotate and retrieve safely.'),
 'Small-sided game':(15,'Play 3v3 or 4v4 with frequent rotations; encourage passing and movement.'),
 'Ball mastery':(8,'Practise controlled touches, turns and changes of direction at a comfortable pace.')}
METRICS=('apps','goals','assists','minutes','clean','coach','parent')
def bind(ns):globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','owner','text','number','choice','e','sel','opts','label','inp','form','hidden','card','pill','page'}})
def init_development(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS dev_report(id INTEGER PRIMARY KEY,member_id INTEGER NOT NULL REFERENCES hub_member(id),season_id INTEGER NOT NULL REFERENCES hub_season(id),title TEXT NOT NULL,strengths TEXT NOT NULL,focus TEXT NOT NULL,goals TEXT NOT NULL,created TEXT NOT NULL,published INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS dev_award(id INTEGER PRIMARY KEY,member_id INTEGER NOT NULL REFERENCES hub_member(id),season_id INTEGER NOT NULL REFERENCES hub_season(id),title TEXT NOT NULL,kind TEXT NOT NULL,day TEXT NOT NULL,note TEXT NOT NULL,UNIQUE(member_id,season_id,title,day));
 CREATE TABLE IF NOT EXISTS dev_archive(player_id INTEGER NOT NULL REFERENCES player(id),member_id INTEGER NOT NULL REFERENCES hub_member(id),season_id INTEGER NOT NULL REFERENCES hub_season(id),team_name TEXT NOT NULL,season_name TEXT NOT NULL,saved TEXT NOT NULL,apps INTEGER NOT NULL,goals INTEGER NOT NULL,assists INTEGER NOT NULL,minutes INTEGER NOT NULL,clean INTEGER NOT NULL,coach INTEGER NOT NULL,parent INTEGER NOT NULL,PRIMARY KEY(player_id,member_id,season_id));
 CREATE TABLE IF NOT EXISTS dev_plan(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),title TEXT NOT NULL,objective TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS dev_drill(id INTEGER PRIMARY KEY,plan_id INTEGER NOT NULL REFERENCES dev_plan(id),title TEXT NOT NULL,minutes INTEGER NOT NULL,steps TEXT NOT NULL);
 ''')
def stat(c,mid,sid):
 return dict(one(c,"SELECT count(*) apps,coalesce(sum(st.goals),0) goals,coalesce(sum(st.assists),0) assists,coalesce(sum(st.minutes),0) minutes,coalesce(sum(st.clean),0) clean,coalesce(sum(st.coach),0) coach,coalesce(sum(st.parent),0) parent FROM hub_stat st JOIN hub_fixture f ON f.id=st.fixture_id WHERE st.member_id=? AND f.season_id=? AND f.status='played'",mid,sid))
def safe_links(c,u,pid):
 # A previously reused roster slot may contain another child's records. Fail closed.
 return [l for l in parent_links(c,u) if l['player_id']==pid and not one(c,'SELECT 1 FROM com_link WHERE member_id=? AND player_id<>?',l['member_id'],pid)]
def live_rows(c,u,pid):
 rows=[]
 for l in safe_links(c,u,pid):
  for s in allr(c,'SELECT * FROM hub_season WHERE team_id=? ORDER BY id DESC',l['team_id']):
   rows.append(dict(member_id=l['member_id'],season_id=s['id'],team_name=l['team_name'],season_name=s['name'],**stat(c,l['member_id'],s['id'])))
 return rows
def archive_link(c,l):
 # Preserve the final authorised snapshot, but never expose a roster slot reused for another child.
 if one(c,'SELECT 1 FROM com_link WHERE member_id=? AND player_id<>?',l['member_id'],l['player_id']):return
 team=one(c,'SELECT name FROM team WHERE id=?',l['team_id'])
 for season in allr(c,'SELECT * FROM hub_season WHERE team_id=?',l['team_id']):
  r=stat(c,l['member_id'],season['id'])
  c.execute('INSERT INTO dev_archive VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(player_id,member_id,season_id) DO UPDATE SET team_name=excluded.team_name,season_name=excluded.season_name,saved=excluded.saved,apps=excluded.apps,goals=excluded.goals,assists=excluded.assists,minutes=excluded.minutes,clean=excluded.clean,coach=excluded.coach,parent=excluded.parent',(l['player_id'],l['member_id'],season['id'],team['name'],season['name'],date.today().isoformat(),*(r[k] for k in METRICS)))
def stats_line(r):return f'{r["apps"]} apps · {r["goals"]} goals · {r["assists"]} assists · {r["minutes"]} min · {r["clean"]} clean sheets · {r["coach"]} coaches’ MOTM · {r["parent"]} parents’ MOTM'
def owned_manager(c,u,own):return u['role']=='manager' and own and own['approved']
def get_member_season(c,tid,f):
 m=scoped(c,'hub_member',number(f,'member'),tid);s=scoped(c,'hub_season',number(f,'season'),tid);check(m and s,'Player or season not accessible.');return m,s
def award_day(f):
 d=date.fromisoformat(f.get('day',''));check(d<=date.today(),'Award cannot be in the future.');return d.isoformat()
def action_development(c,u,csrf,a,f,own):
 if a in ('dev-archive','dev-forget'):
  check(u['role']=='parent' and own,'Parent player required.')
  if a=='dev-archive':
   for r in live_rows(c,u,own['id']):
    c.execute('INSERT INTO dev_archive VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(player_id,member_id,season_id) DO UPDATE SET team_name=excluded.team_name,season_name=excluded.season_name,saved=excluded.saved,apps=excluded.apps,goals=excluded.goals,assists=excluded.assists,minutes=excluded.minutes,clean=excluded.clean,coach=excluded.coach,parent=excluded.parent',(own['id'],r['member_id'],r['season_id'],r['team_name'],r['season_name'],date.today().isoformat(),*(r[k] for k in METRICS)))
  else:c.execute('DELETE FROM dev_archive WHERE player_id=? AND member_id=? AND season_id=?',(own['id'],number(f,'member'),number(f,'season')))
  return ('redirect','/development')
 check(owned_manager(c,u,own),'Approved manager required.');tid=own['id']
 if a=='dev-report':
  m,s=get_member_season(c,tid,f);c.execute('INSERT INTO dev_report(member_id,season_id,title,strengths,focus,goals,created) VALUES(?,?,?,?,?,?,?)',(m['id'],s['id'],text(f,'title',100),text(f,'strengths',1500),text(f,'focus',1500),text(f,'goals',1500),date.today().isoformat()))
 elif a=='dev-release':
  r=one(c,'SELECT r.* FROM dev_report r JOIN hub_member m ON m.id=r.member_id WHERE r.id=? AND m.team_id=?',number(f,'report'),tid);check(r,'Report not accessible.');c.execute('UPDATE dev_report SET published=? WHERE id=?',(int(choice(f,'published',['0','1'])),r['id']))
 elif a=='dev-award':
  m,s=get_member_season(c,tid,f);title=text(f,'title',100);d=award_day(f);check(not one(c,'SELECT 1 FROM dev_award WHERE member_id=? AND season_id=? AND title=? AND day=?',m['id'],s['id'],title,d),'Award already recorded.');c.execute('INSERT INTO dev_award(member_id,season_id,title,kind,day,note) VALUES(?,?,?,?,?,?)',(m['id'],s['id'],title,choice(f,'kind',['Trophy','Medal','Certificate','Milestone']),d,text(f,'note',500)))
 elif a=='dev-plan':c.execute('INSERT INTO dev_plan(team_id,title,objective) VALUES(?,?,?)',(tid,text(f,'title',100),text(f,'objective',500)))
 else:
  p=one(c,'SELECT * FROM dev_plan WHERE id=? AND team_id=?',number(f,'plan'),tid);check(p,'Plan not accessible.')
  if a=='dev-drill':
   preset=f.get('preset','Custom');check(preset=='Custom' or preset in DRILLS,'Unknown drill.')
   if preset=='Custom':title=text(f,'title',100);mins=number(f,'minutes');steps=text(f,'steps',1500)
   else:title=preset;mins,steps=DRILLS[preset]
   check(1<=mins<=120,'Drill length must be 1–120 minutes.');c.execute('INSERT INTO dev_drill(plan_id,title,minutes,steps) VALUES(?,?,?,?)',(p['id'],title,mins,steps))
  elif a=='dev-remove-drill':c.execute('DELETE FROM dev_drill WHERE id=? AND plan_id=?',(number(f,'drill'),p['id']))
  elif a=='dev-delete-plan':c.execute('DELETE FROM dev_drill WHERE plan_id=?',(p['id'],));c.execute('DELETE FROM dev_plan WHERE id=?',(p['id'],))
 return ('redirect','/training' if a.startswith('dev-plan') or a in ('dev-drill','dev-remove-drill','dev-delete-plan') else '/development')
def report_html(r):return f'<p><b>{e(r["title"])}</b> · {e(r["created"])}</p><p><b>Strengths</b><br>{e(r["strengths"])}</p><p><b>Areas to develop</b><br>{e(r["focus"])}</p><p><b>Next objectives</b><br>{e(r["goals"])}</p>'
def award_html(r):return f'<p><b>{e(r["title"])}</b> · {e(r["kind"])} · {e(r["day"])}<br>{e(r["note"])}<br><a href="/development-print?kind=award&amp;id={r["id"]}">Printable certificate</a></p>'
def development_page(c,u,csrf):
 own=owner(c,u['role'],u['id']);body=''
 if u['role']=='parent' and own:
  pid=own['id'];body=f'<p class="note">{e(own["alias"])} · Private player passport. Switch player on Home.</p>'
  live=live_rows(c,u,pid);archive=[dict(r) for r in allr(c,'SELECT * FROM dev_archive WHERE player_id=?',pid)];rows={(r['member_id'],r['season_id']):(r,True) for r in archive};rows.update({(r['member_id'],r['season_id']):(r,False) for r in live});totals={k:sum(r[k] for r,_ in rows.values()) for k in METRICS}
  body+=card('Career totals',f'<p><b>{stats_line(totals)}</b></p><p class="muted">Recorded squad statistics. Guest records are shown separately to avoid counting the same match twice. Live records override saved copies.</p>')
  guests=allr(c,"SELECT i.id,v.day,t.name,g.goals,g.assists,g.minutes FROM invitation i JOIN vacancy v ON v.id=i.vacancy_id JOIN team t ON t.id=v.team_id LEFT JOIN guest_stat g ON g.invitation_id=i.id WHERE i.player_id=? AND i.status='completed' ORDER BY v.day DESC",pid)
  body+=card('Guest career records',f'<p>{len(guests)} completed guest appearances · {sum(r["goals"] or 0 for r in guests)} goals · {sum(r["assists"] or 0 for r in guests)} assists · {sum(r["minutes"] or 0 for r in guests)} minutes recorded</p>'+''.join(f'<p>{e(r["name"])} · {e(r["day"])} · '+(f'{r["goals"]} goals · {r["assists"]} assists · {r["minutes"]} min' if r['minutes'] is not None else 'Statistics not yet recorded')+'</p>' for r in guests))
  import refinements
  body+=refinements.tournament_passport(c,pid)
  for r,saved in rows.values():
   b=f'<p>{stats_line(r)}</p><p class="muted">'+(f'Saved on {e(r["saved"])} · not live' if saved else 'Live linked squad records')+'</p>'
   if saved:b+=form(csrf,'dev-forget',hidden('member',r['member_id'])+hidden('season',r['season_id']),'Remove saved copy')
   else:b+=f'<a href="/development-print?kind=season&amp;member={r["member_id"]}&amp;season={r["season_id"]}">Printable season summary</a>'
   body+=card(r['team_name']+' · '+r['season_name'],b)
  if live:body+=card('Keep your career history','<p>Career statistics are saved automatically when team access is removed. You can also save a private copy now.</p>'+form(csrf,'dev-archive','','Save current career records'))
  for l in safe_links(c,u,pid):
   mid=l['member_id'];body+=card(l['team_name']+' · Development reports',''.join(report_html(r) for r in allr(c,'SELECT * FROM dev_report WHERE member_id=? AND published=1 ORDER BY id DESC',mid)) or '<p>No shared reports yet.</p>');body+=card(l['team_name']+' · Trophies & awards',''.join(award_html(r) for r in allr(c,'SELECT * FROM dev_award WHERE member_id=? ORDER BY day DESC',mid)) or '<p>No awards yet.</p>')
  if not live:body+='<p class="muted">Link a squad through Team calendar to see live statistics. Reused squad slots require a new dedicated slot.</p>'
 elif owned_manager(c,u,own):
  for r in allr(c,"SELECT i.id,v.day,p.alias,g.goals,g.assists,g.minutes FROM invitation i JOIN vacancy v ON v.id=i.vacancy_id JOIN player p ON p.id=i.player_id LEFT JOIN guest_stat g ON g.invitation_id=i.id WHERE v.team_id=? AND i.status='completed'",own['id']):
   body+=card('Guest statistics · '+r['alias'],form(csrf,'guest-stat',hidden('id',r['id'])+label('Goals',inp('goals',r['goals'] or 0,'number'))+label('Assists',inp('assists',r['assists'] or 0,'number'))+label('Minutes',inp('minutes',r['minutes'] or 0,'number')),'Save guest statistics'))
  tid=own['id'];ms=allr(c,'SELECT * FROM hub_member WHERE team_id=? ORDER BY name',tid);ss=allr(c,'SELECT * FROM hub_season WHERE team_id=? ORDER BY id DESC',tid);body=f'<p class="note">{e(own["name"])} · Private development hub</p><p><a href="/training">Training session builder</a></p>'
  if ms and ss:
   fields=label('Player',sel('member',[(m['id'],m['name']) for m in ms]))+label('Season',sel('season',[(s['id'],s['name']) for s in ss]))
   body+=card('Create a private development report',form(csrf,'dev-report',fields+label('Title',inp('title','Season development report'))+''.join(label(t,f'<textarea name="{k}" maxlength="1500" required style="width:100%;min-height:70px"></textarea>') for k,t in [('strengths','Strengths'),('focus','Areas to develop'),('goals','Next objectives')]),'Save private draft'))
   body+=card('Record a trophy or award',form(csrf,'dev-award',fields+label('Award',inp('title'))+label('Type',sel('kind',opts(['Trophy','Medal','Certificate','Milestone'])))+label('Date',inp('day',date.today().isoformat(),'date'))+label('Award note',inp('note')),'Record award'))
   for m in ms:
    b=''
    for s in ss:b+=f'<p><b>{e(s["name"])}</b> · {stats_line(stat(c,m["id"],s["id"]))}<br><a href="/development-print?kind=season&amp;member={m["id"]}&amp;season={s["id"]}">Printable season summary</a></p>'
    for r in allr(c,'SELECT * FROM dev_report WHERE member_id=? ORDER BY id DESC',m['id']):b+=report_html(r)+form(csrf,'dev-release',hidden('report',r['id'])+hidden('published',0 if r['published'] else 1),'Withdraw report' if r['published'] else 'Share with linked parent')
    b+=''.join(award_html(r) for r in allr(c,'SELECT * FROM dev_award WHERE member_id=? ORDER BY day DESC',m['id']));body+=card(m['name'],b)
  else:body+='<p>Add a squad and season in Team hub first.</p>'
 else:body='<p>Select a player or approved team on Home.</p>'
 return page('Player development',body,csrf,u)
def training_page(c,u,csrf):
 own=owner(c,u['role'],u['id']);check(owned_manager(c,u,own),'Approved manager required.');tid=own['id'];body=card('Create training session',form(csrf,'dev-plan',label('Session title',inp('title'))+label('Session objective',inp('objective')),'Save session'))
 for p in allr(c,'SELECT * FROM dev_plan WHERE team_id=? ORDER BY id DESC',tid):
  ds=allr(c,'SELECT * FROM dev_drill WHERE plan_id=? ORDER BY id',p['id']);b=f'<p>{e(p["objective"])} · Total {sum(r["minutes"] for r in ds)} min</p>'
  for r in ds:b+=f'<p><b>{e(r["title"])}</b> · {r["minutes"]} min<br>{e(r["steps"])}</p>'+form(csrf,'dev-remove-drill',hidden('plan',p['id'])+hidden('drill',r['id']),'Remove drill')
  b+=form(csrf,'dev-drill',hidden('plan',p['id'])+label('Drill library',sel('preset',opts(DRILLS))),'Add library drill')+form(csrf,'dev-drill',hidden('plan',p['id'])+hidden('preset','Custom')+label('Custom drill name',inp('title'))+label('Minutes',inp('minutes',10,'number','min="1" max="120"'))+label('Instructions',inp('steps')),'Add custom drill')+form(csrf,'dev-delete-plan',hidden('plan',p['id']),'Delete session');body+=card(p['title'],b)
 body+=card('Drill library',''.join(f'<p><b>{e(k)}</b> · {v[0]} min<br>{e(v[1])}</p>' for k,v in DRILLS.items())+'<p class="muted">Adapt to age, ability and conditions. Include breaks and suitable warm-up.</p>');return page('Training session builder',body,csrf,u)
def print_page(c,u,query):
 f={k:v[0] for k,v in parse_qs(query).items()};kind=choice(f,'kind',['season','award']);own=owner(c,u['role'],u['id']);check(own,'Profile required.')
 if kind=='award':
  a=one(c,'SELECT * FROM dev_award WHERE id=?',number(f,'id'));check(a,'Award not accessible.');mid=a['member_id'];sid=a['season_id']
 else:mid=number(f,'member');sid=number(f,'season')
 m=one(c,'SELECT * FROM hub_member WHERE id=?',mid);s=one(c,'SELECT s.*,t.name team_name FROM hub_season s JOIN team t ON t.id=s.team_id WHERE s.id=?',sid);check(m and s and m['team_id']==s['team_id'],'Record not accessible.')
 check((owned_manager(c,u,own) and own['id']==m['team_id']) or (u['role']=='parent' and any(l['member_id']==mid for l in safe_links(c,u,own['id']))),'Record not accessible.')
 name=own['alias'] if u['role']=='parent' else m['name'];body=(f'<h1>{e(a["title"])}</h1><p>{e(a["kind"])} · {e(a["day"])}</p><p>{e(a["note"])}</p>' if kind=='award' else f'<h1>Season summary</h1><p>{stats_line(stat(c,mid,sid))}</p>')
 return f'<!doctype html><html lang="en-GB"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Private PlayUp record</title><style>body{{font:18px system-ui;color:#102e24;max-width:720px;margin:30px auto;padding:24px}}article{{border:5px solid #216548;padding:40px;text-align:center}}h1{{font-size:34px}}h2{{font-size:28px}}@media print{{body{{margin:0}}aside{{display:none}}}}</style><aside>Use your browser’s Print or Save as PDF option. Private record; do not publish without consent.</aside><article><p>PLAYUP · {e(s["team_name"])} · {e(s["name"])}</p><h2>{e(name)}</h2>{body}<p>Club-recorded · Private test</p></article></html>'
