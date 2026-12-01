"""Stage 2A private team record keeping. Independent of marketplace profiles."""
from datetime import date
ACTIONS={'hub-member','hub-season','hub-fixture','hub-result','hub-stat','hub-status'}
def bind(namespace): globals().update({k:v for k,v in namespace.items() if k in {'check','one','allr','owner','text','number','choice','valid_time','e','sel','opts','label','inp','form','hidden','card','pill','page','POSITIONS'}})
def init_hub(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS hub_member(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),name TEXT NOT NULL,pos TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
 CREATE TABLE IF NOT EXISTS hub_season(id INTEGER PRIMARY KEY,team_id INTEGER NOT NULL REFERENCES team(id),name TEXT NOT NULL,UNIQUE(team_id,name));
 CREATE TABLE IF NOT EXISTS hub_fixture(id INTEGER PRIMARY KEY,season_id INTEGER NOT NULL REFERENCES hub_season(id),opponent TEXT NOT NULL,day TEXT NOT NULL,kickoff TEXT NOT NULL,venue TEXT NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'scheduled',gf INTEGER,ga INTEGER,report TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS hub_stat(fixture_id INTEGER NOT NULL REFERENCES hub_fixture(id),member_id INTEGER NOT NULL REFERENCES hub_member(id),goals INTEGER NOT NULL,assists INTEGER NOT NULL,minutes INTEGER NOT NULL,clean INTEGER NOT NULL,coach INTEGER NOT NULL,parent INTEGER NOT NULL,PRIMARY KEY(fixture_id,member_id));
 ''')
def scoped(c,table,id,tid):
 if table=='hub_fixture': return one(c,'SELECT f.* FROM hub_fixture f JOIN hub_season s ON s.id=f.season_id WHERE f.id=? AND s.team_id=?',id,tid)
 return one(c,f'SELECT * FROM {table} WHERE id=? AND team_id=?',id,tid)
def clean_sheet_eligible(c,fid,mid,member):
 md=one(c,"SELECT * FROM md_match WHERE fixture_id=? AND state='finished'",fid)
 if not md:return member['pos']=='Goalkeeper'
 from matchday import full_match_keeper, lineup, events
 end=md['finished_minute']
 if end is not None:return full_match_keeper(c,fid,end)==mid
 # Legacy finished matches lack the actual end minute. Use a conservative
 # role check; do not credit a player who was not the sole recorded keeper.
 ids=lineup(c,fid)
 if not ids:return False
 keeper=ids[0]
 for r in events(c,fid):
  if r['kind']=='sub' and r['member_id']==keeper:return False
 return keeper==mid

def bounded(f,k,hi):
 n=number(f,k); check(0<=n<=hi,'Invalid '+k); return n
def action_hub(c,u,csrf,a,f,own):
 check(u['role']=='manager' and own and own['approved'],'Approved manager team required.'); tid=own['id']
 if a=='hub-member':
  c.execute('INSERT INTO hub_member(team_id,name,pos) VALUES(?,?,?)',(tid,text(f,'name'),choice(f,'pos',POSITIONS[:-1])))
 elif a=='hub-season':
  name=text(f,'name',30); check(not one(c,'SELECT id FROM hub_season WHERE team_id=? AND name=?',tid,name),'Season already exists.'); c.execute('INSERT INTO hub_season(team_id,name) VALUES(?,?)',(tid,name))
 elif a=='hub-fixture':
  season=scoped(c,'hub_season',number(f,'season'),tid); check(season,'Season not accessible.'); day=date.fromisoformat(f.get('day','')).isoformat(); c.execute('INSERT INTO hub_fixture(season_id,opponent,day,kickoff,venue,kind) VALUES(?,?,?,?,?,?)',(season['id'],text(f,'opponent'),day,valid_time(f,'kickoff'),text(f,'venue',100),choice(f,'kind',['League','Friendly','Cup','Tournament'])))
 else:
  match=scoped(c,'hub_fixture',number(f,'fixture'),tid); check(match,'Fixture not accessible.'); fid=match['id']
  live=one(c,"SELECT 1 FROM md_match WHERE fixture_id=? AND state='live'",fid);check(not live,'Finish the live match before editing team records.');
  if a=='hub-result':
   check(match['day']<=date.today().isoformat(),'Cannot record a future result.'); gf=bounded(f,'gf',99); ga=bounded(f,'ga',99); totals=one(c,'SELECT coalesce(sum(goals),0) g,coalesce(sum(assists),0) a,coalesce(sum(clean),0) cl FROM hub_stat WHERE fixture_id=?',fid); check(totals['g']<=gf and totals['a']<=gf and (ga==0 or not totals['cl']),'Correct individual stats before changing this score.'); report=f.get('report','').strip(); check(len(report)<=2000,'Report too long.'); c.execute("UPDATE hub_fixture SET status='played',gf=?,ga=?,report=? WHERE id=?",(gf,ga,report,fid))
  elif a=='hub-status':
   status=choice(f,'status',['scheduled','cancelled','postponed','abandoned']); check(not one(c,'SELECT 1 FROM hub_stat WHERE fixture_id=?',fid),'Remove recorded statistics before changing match status.'); c.execute('UPDATE hub_fixture SET status=?,gf=NULL,ga=NULL,report=\'\' WHERE id=?',(status,fid))
  elif a=='hub-stat':
   check(match['status']=='played','Record the result first.'); member=scoped(c,'hub_member',number(f,'member'),tid); check(member,'Squad member not accessible.'); mid=member['id']
   poll=one(c,'SELECT winner FROM md_poll WHERE fixture_id=? AND closed=1',fid)
   if f.get('remove')=='1':
    check(not poll or poll['winner']!=mid,'Cannot remove a confirmed Parents’ MOTM winner.');c.execute('DELETE FROM hub_stat WHERE fixture_id=? AND member_id=?',(fid,mid))
   else:
    g=bounded(f,'goals',99); ass=bounded(f,'assists',99); minutes=bounded(f,'minutes',180); cl=bounded(f,'clean',1); co=bounded(f,'coach',1); pa=bounded(f,'parent',1); pa=int(poll['winner']==mid) if poll else pa; check(not cl or (match['ga']==0 and clean_sheet_eligible(c,fid,mid,member)),'Clean sheet requires the eligible goalkeeper and no goals conceded.'); totals=one(c,'SELECT coalesce(sum(goals),0) g,coalesce(sum(assists),0) a,coalesce(sum(coach),0) co,coalesce(sum(parent),0) pa FROM hub_stat WHERE fixture_id=? AND member_id<>?',fid,mid); check(totals['g']+g<=match['gf'] and totals['a']+ass<=match['gf'],'Individual goals or assists exceed team score.'); check(totals['co']+co<=1 and totals['pa']+pa<=1,'Only one winner of each award per match.'); c.execute('INSERT INTO hub_stat VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(fixture_id,member_id) DO UPDATE SET goals=excluded.goals,assists=excluded.assists,minutes=excluded.minutes,clean=excluded.clean,coach=excluded.coach,parent=excluded.parent',(fid,mid,g,ass,minutes,cl,co,pa))
 return ('redirect','/teamhub')
def num(k,v=0):return inp(k,v,'number','min="0" max="180"')
def hub_page(c,u,csrf):
 own=owner(c,u['role'],u['id']);
 if u['role']!='manager' or not own or not own['approved']: return page('Team hub','<p>Private team records are available to approved managers. Parent-linked views are planned.</p>',csrf,u)
 tid=own['id']; members=allr(c,'SELECT * FROM hub_member WHERE team_id=? ORDER BY name',tid); seasons=allr(c,'SELECT * FROM hub_season WHERE team_id=? ORDER BY id DESC',tid)
 body=f'<p class="note">{e(own["name"])} · {e(own["age"])} · Private team records</p>'
 body+=card('Squad', ''.join(f'<p>{e(m["name"])} · {e(m["pos"])}</p>' for m in members)+form(csrf,'hub-member',label('Fictional player alias',inp('name'))+label('Position',sel('pos',opts(POSITIONS[:-1]))),'Add squad player'))
 body+=card('Seasons',form(csrf,'hub-season',label('Season name',inp('name','2026/27')),'Create season'))
 for s in seasons:
  fixtures=allr(c,'SELECT * FROM hub_fixture WHERE season_id=? ORDER BY day DESC,kickoff DESC',s['id']); played=[f for f in fixtures if f['status']=='played']; wins=sum(f['gf']>f['ga'] for f in played); draws=sum(f['gf']==f['ga'] for f in played); loss=len(played)-wins-draws
  stats=allr(c,"SELECT m.name,count(st.fixture_id) apps,coalesce(sum(st.goals),0) goals,coalesce(sum(st.assists),0) assists,coalesce(sum(st.minutes),0) minutes,coalesce(sum(st.clean),0) clean,coalesce(sum(st.coach),0) coach,coalesce(sum(st.parent),0) parent FROM hub_member m LEFT JOIN (SELECT h.* FROM hub_stat h JOIN hub_fixture f ON f.id=h.fixture_id WHERE f.season_id=? AND f.status='played') st ON st.member_id=m.id WHERE m.team_id=? GROUP BY m.id ORDER BY m.name",s['id'],tid)
  b=f'<p><b>Played {len(played)} · Won {wins} · Drawn {draws} · Lost {loss}</b></p><p>Goals for {sum(f["gf"] for f in played)} · Against {sum(f["ga"] for f in played)} · Clean sheets {sum(f["ga"]==0 for f in played)}</p>'
  b+='<h3>Player statistics</h3>'+''.join(f'<p><b>{e(r["name"])}</b><br><span class="muted">{r["apps"]} apps · {r["goals"]} goals · {r["assists"]} assists · {r["minutes"]} min · {r["clean"]} clean sheets · {r["coach"]} coaches’ MOTM · {r["parent"]} parents’ MOTM</span></p>' for r in stats)
  b+=form(csrf,'hub-fixture',hidden('season',s['id'])+label('Opponent',inp('opponent'))+label('Date',inp('day',date.today().isoformat(),'date'))+label('Kick-off',inp('kickoff','10:00','time'))+label('Venue',inp('venue'))+label('Type',sel('kind',opts(['League','Friendly','Cup','Tournament']))),'Add fixture')
  body+=card(s['name'],b)
  for f in fixtures:
   b=f'<p>{e(f["day"])} · {e(f["kickoff"])} · {e(f["venue"])} · {e(f["kind"])}</p><p>{pill(f["status"])} '+(f'<b>{f["gf"]}–{f["ga"]}</b>' if f['status']=='played' else '')+'</p>'
   b+=form(csrf,'hub-result',hidden('fixture',f['id'])+label('Goals for',num('gf',f['gf'] or 0))+label('Goals against',num('ga',f['ga'] or 0))+label('Match report',f'<textarea name="report" maxlength="2000" style="width:100%;min-height:70px">{e(f["report"])}</textarea>'),'Save result')
   b+=form(csrf,'hub-status',hidden('fixture',f['id'])+sel('status',opts(['scheduled','cancelled','postponed','abandoned'])),'Change fixture status')
   if f['status']=='played' and members:
    existing=allr(c,'SELECT h.*,m.name FROM hub_stat h JOIN hub_member m ON m.id=h.member_id WHERE h.fixture_id=? ORDER BY m.name',f['id']); b+='<h3>Match player records</h3>'
    for r in existing:b+=f'<p>{e(r["name"])} · {r["goals"]}G · {r["assists"]}A · {r["minutes"]} min</p>'+form(csrf,'hub-stat',hidden('fixture',f['id'])+hidden('member',r['member_id'])+hidden('remove',1),'Remove record')
    b+=form(csrf,'hub-stat',hidden('fixture',f['id'])+label('Player',sel('member',[(m['id'],m['name']) for m in members]))+label('Goals',num('goals'))+label('Assists',num('assists'))+label('Minutes played',num('minutes'))+''.join(label(title,sel(k,[('0','No'),('1','Yes')])) for k,title in [('clean','Goalkeeper clean sheet'),('coach','Coaches’ player of the match'),('parent','Parents’ player of the match')]),'Save / replace player match record')
   body+=card('vs '+f['opponent'],b)
 return page('Team hub',body,csrf,u)
