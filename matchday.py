"""Stage 3: matchday planning, live events and private voting."""
from datetime import date
import re
from urllib.parse import parse_qs
from teamhub import scoped
from comms import parent_links
ACTIONS={'md-setup','md-plan','md-rotation','md-start','md-event','md-undo','md-finish','md-poll','md-vote','md-close','md-brand','md-abandon','md-bench'}
FORMATS={'5v5':'2-1-1','7v7':'2-3-1','9v9':'3-3-2','11v11':'4-4-2'}
def bind(ns): globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','owner','text','number','choice','e','sel','opts','label','inp','form','hidden','card','pill','page'}})
def init_matchday(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS md_match(fixture_id INTEGER PRIMARY KEY REFERENCES hub_fixture(id),format TEXT NOT NULL,shape TEXT NOT NULL,duration INTEGER NOT NULL,state TEXT NOT NULL DEFAULT 'planned',finished_minute INTEGER);
 CREATE TABLE IF NOT EXISTS md_slot(fixture_id INTEGER NOT NULL REFERENCES md_match(fixture_id),slot INTEGER NOT NULL,member_id INTEGER NOT NULL REFERENCES hub_member(id),PRIMARY KEY(fixture_id,slot),UNIQUE(fixture_id,member_id));
 CREATE TABLE IF NOT EXISTS md_bench(fixture_id INTEGER NOT NULL REFERENCES md_match(fixture_id),member_id INTEGER NOT NULL REFERENCES hub_member(id),PRIMARY KEY(fixture_id,member_id));
 CREATE TABLE IF NOT EXISTS md_plan(id INTEGER PRIMARY KEY,fixture_id INTEGER NOT NULL REFERENCES md_match(fixture_id),minute INTEGER NOT NULL,out_id INTEGER NOT NULL,in_id INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS md_event(id INTEGER PRIMARY KEY,fixture_id INTEGER NOT NULL REFERENCES md_match(fixture_id),minute INTEGER NOT NULL,kind TEXT NOT NULL,member_id INTEGER,other_id INTEGER);
 CREATE TABLE IF NOT EXISTS md_poll(fixture_id INTEGER PRIMARY KEY REFERENCES hub_fixture(id),closed INTEGER NOT NULL DEFAULT 0,winner INTEGER);
 CREATE TABLE IF NOT EXISTS md_vote(fixture_id INTEGER NOT NULL REFERENCES md_poll(fixture_id),account_id INTEGER NOT NULL REFERENCES account(id),member_id INTEGER NOT NULL REFERENCES hub_member(id),PRIMARY KEY(fixture_id,account_id));
 CREATE TABLE IF NOT EXISTS md_brand(team_id INTEGER PRIMARY KEY REFERENCES team(id),primary_colour TEXT NOT NULL,accent_colour TEXT NOT NULL,initials TEXT NOT NULL);
 ''')
 if 'finished_minute' not in {r[1] for r in c.execute('PRAGMA table_info(md_match)')}:c.execute('ALTER TABLE md_match ADD COLUMN finished_minute INTEGER')
def num(f,k,lo,hi):
 v=number(f,k);check(lo<=v<=hi,'Invalid '+k);return v
def members(c,tid):return allr(c,'SELECT * FROM hub_member WHERE team_id=? AND active=1 ORDER BY id',tid)
def member(c,tid,mid):return one(c,'SELECT * FROM hub_member WHERE team_id=? AND id=? AND active=1',tid,mid)
def lineup(c,fid):return [r['member_id'] for r in allr(c,'SELECT * FROM md_slot WHERE fixture_id=? ORDER BY slot',fid)]
def bench(c,fid):return [r['member_id'] for r in allr(c,'SELECT member_id FROM md_bench WHERE fixture_id=? ORDER BY member_id',fid)]
def events(c,fid):return allr(c,'SELECT * FROM md_event WHERE fixture_id=? ORDER BY id',fid)
def replay(starters,evs,end=None):
 field=set(starters);played={m:0 for m in starters};entered={m:0 for m in starters};goals={};assists={};gf=ga=last=0
 for r in evs:
  minute=r['minute'];k=r['kind'];m=r['member_id'];a=r['other_id'];last=minute
  if k=='sub':
   played[m]=played.get(m,0)+minute-entered.pop(m);field.remove(m);field.add(a);entered[a]=minute;played.setdefault(a,0)
  elif k=='goal':
   gf+=1;goals[m]=goals.get(m,0)+1
   if a:assists[a]=assists.get(a,0)+1
  elif k=='against':ga+=1
 if end is not None:
  for m in field:played[m]+=end-entered[m]
 return field,played,goals,assists,gf,ga,last

def full_match_keeper(c,fid,end):
 """Keeper role follows starting slot and rolling swaps, not profile position.
 Credit a full-match clean sheet only if one player covered all positive minutes.
 """
 ids=lineup(c,fid)
 if not ids:return None
 keeper=ids[0];start=0;minutes={}
 for r in events(c,fid):
  if r['kind']=='sub' and r['member_id']==keeper:
   minutes[keeper]=minutes.get(keeper,0)+r['minute']-start
   keeper=r['other_id'];start=r['minute']
 minutes[keeper]=minutes.get(keeper,0)+end-start
 return next((m for m,n in minutes.items() if n==end),None)

def vote_totals(c,fid,tid):
 return allr(c,'''SELECT v.member_id,m.name,count(*) n FROM md_vote v JOIN hub_member m ON m.id=v.member_id JOIN hub_stat st ON st.fixture_id=v.fixture_id AND st.member_id=v.member_id WHERE v.fixture_id=? AND m.team_id=? AND EXISTS(SELECT 1 FROM com_link l JOIN player p ON p.id=l.player_id WHERE l.team_id=? AND l.active=1 AND p.parent_id=v.account_id) GROUP BY v.member_id ORDER BY n DESC,m.name''',fid,tid,tid)
def action_matchday(c,u,csrf,a,f,own):
 if a=='md-vote':
  check(u['role']=='parent','Parent account required.');fid=number(f,'fixture');mid=number(f,'member');match=one(c,'SELECT f.*,s.team_id FROM hub_fixture f JOIN hub_season s ON s.id=f.season_id WHERE f.id=?',fid);check(match and match['status']=='played' and any(l['team_id']==match['team_id'] for l in parent_links(c,u)),'Fixture not accessible.');check(one(c,'SELECT * FROM md_poll WHERE fixture_id=? AND closed=0',fid),'Voting not open.');check(one(c,'SELECT 1 FROM hub_stat h JOIN hub_member m ON m.id=h.member_id WHERE h.fixture_id=? AND h.member_id=? AND m.team_id=?',fid,mid,match['team_id']),'Vote for a recorded participant.');c.execute('INSERT INTO md_vote VALUES(?,?,?) ON CONFLICT(fixture_id,account_id) DO UPDATE SET member_id=excluded.member_id',(fid,u['id'],mid));return ('redirect','/matchday')
 check(u['role']=='manager' and own and own['approved'],'Approved manager required.');tid=own['id']
 if a=='md-brand':
  colours=[f.get(k,'') for k in ('primary','accent')];check(all(re.fullmatch(r'#[0-9a-fA-F]{6}',v) for v in colours),'Use valid colours.');initials=text(f,'initials',5);check(bool(re.fullmatch(r'[A-Za-z0-9]{1,5}',initials)),'Use up to five letters or numbers.');c.execute('INSERT INTO md_brand VALUES(?,?,?,?) ON CONFLICT(team_id) DO UPDATE SET primary_colour=excluded.primary_colour,accent_colour=excluded.accent_colour,initials=excluded.initials',(tid,*colours,initials.upper()));return ('redirect','/matchday')
 fid=number(f,'fixture');match=scoped(c,'hub_fixture',fid,tid);check(match,'Fixture not accessible.');md=one(c,'SELECT * FROM md_match WHERE fixture_id=?',fid)
 if a=='md-poll':
  check(match['status']=='played' and one(c,'SELECT 1 FROM hub_stat WHERE fixture_id=?',fid),'Recorded result and participants required.');check(not one(c,'SELECT 1 FROM md_poll WHERE fixture_id=?',fid),'Poll already exists.');c.execute('INSERT INTO md_poll(fixture_id) VALUES(?)',(fid,))
 elif a=='md-close':
  check(one(c,'SELECT * FROM md_poll WHERE fixture_id=? AND closed=0',fid) and match['status']=='played','Open poll required.');totals=vote_totals(c,fid,tid);check(totals,'No eligible votes.');winner=number(f,'member');check(any(r['member_id']==winner and r['n']==totals[0]['n'] for r in totals),'Choose a top-voted player (ties permitted).');c.execute('UPDATE hub_stat SET parent=CASE WHEN member_id=? THEN 1 ELSE 0 END WHERE fixture_id=?',(winner,fid));c.execute('UPDATE md_poll SET closed=1,winner=? WHERE fixture_id=?',(winner,fid))
 elif a=='md-setup':
  check(match['status']=='scheduled' and (not md or md['state']=='planned'),'Only scheduled, unstarted fixtures can be planned.');fmt=choice(f,'format',list(FORMATS));size=int(fmt.split('v')[0]);dur=num(f,'duration',1,180);shape=f.get('shape','').strip();check(bool(re.fullmatch(r'\d(?:-\d){1,4}',shape)) and sum(map(int,shape.split('-')))==size-1 and all(int(x)>0 for x in shape.split('-')),'Formation must total the outfield players.');ids=[number(f,'slot'+str(i)) for i in range(size)];check(len(set(ids))==size and all(member(c,tid,m) for m in ids),'Select distinct active squad members.');c.execute('INSERT INTO md_match(fixture_id,format,shape,duration) VALUES(?,?,?,?) ON CONFLICT(fixture_id) DO UPDATE SET format=excluded.format,shape=excluded.shape,duration=excluded.duration',(fid,fmt,shape,dur));c.execute('DELETE FROM md_slot WHERE fixture_id=?',(fid,));c.execute('DELETE FROM md_plan WHERE fixture_id=?',(fid,));c.executemany('INSERT INTO md_slot VALUES(?,?,?)',[(fid,i,m) for i,m in enumerate(ids)]);c.execute('DELETE FROM md_bench WHERE fixture_id=?',(fid,));c.executemany('INSERT INTO md_bench VALUES(?,?)',[(fid,m['id']) for m in members(c,tid) if m['id'] not in ids])
 else:
  check(md,'Save a formation first.');ids=lineup(c,fid);evs=events(c,fid);field,_,_,_,gf,ga,last=replay(ids,evs)
  if a=='md-bench':
   check(md['state']=='planned' and match['status']=='scheduled','Select bench before starting.');mid=number(f,'member');check(mid not in ids and member(c,tid,mid),'Invalid bench player.');enabled=choice(f,'enabled',['0','1']);c.execute('DELETE FROM md_plan WHERE fixture_id=?',(fid,))
   if enabled=='1':c.execute('INSERT OR IGNORE INTO md_bench VALUES(?,?)',(fid,mid))
   else:c.execute('DELETE FROM md_bench WHERE fixture_id=? AND member_id=?',(fid,mid))
  elif a in ('md-plan','md-rotation'):
   check(md['state']=='planned' and match['status']=='scheduled','Plan before starting.')
   if a=='md-rotation':
    interval=num(f,'interval',1,md['duration']);pool=ids[1:]+bench(c,fid);n=len(ids)-1;c.execute('DELETE FROM md_plan WHERE fixture_id=?',(fid,))
    if len(pool)>n:
     for minute in range(interval,md['duration'],interval):
      out=pool.pop(0);inc=pool[n-1];pool.append(out);c.execute('INSERT INTO md_plan(fixture_id,minute,out_id,in_id) VALUES(?,?,?,?)',(fid,minute,out,inc))
   else:
    plans=allr(c,'SELECT * FROM md_plan WHERE fixture_id=? ORDER BY id',fid);minute=num(f,'minute',1,md['duration']-1);check(not plans or minute>=plans[-1]['minute'],'Add substitutions in chronological order.');on=set(ids)
    for p in plans:on.remove(p['out_id']);on.add(p['in_id'])
    out=number(f,'out');inc=number(f,'in');check(out in on and inc not in on and inc in ids+bench(c,fid) and member(c,tid,inc),'Invalid planned substitution.');c.execute('INSERT INTO md_plan(fixture_id,minute,out_id,in_id) VALUES(?,?,?,?)',(fid,minute,out,inc))
  elif a=='md-start':
   check(md['state']=='planned' and match['status']=='scheduled' and match['day']<=date.today().isoformat() and all(member(c,tid,m) for m in ids),'Match not ready to start.');c.execute("UPDATE md_match SET state='live' WHERE fixture_id=?",(fid,))
  else:
   check(md['state']=='live' and match['status']=='scheduled','Match is not live.')
   if a=='md-abandon':
    c.execute("UPDATE md_match SET state='abandoned' WHERE fixture_id=?",(fid,));c.execute("UPDATE hub_fixture SET status='abandoned',gf=NULL,ga=NULL WHERE id=?",(fid,))
   elif a=='md-undo':check(evs,'No event to undo.');c.execute('DELETE FROM md_event WHERE id=?',(evs[-1]['id'],))
   elif a=='md-event':
    minute=num(f,'minute',last,md['duration']);kind=choice(f,'kind',['goal','against','sub']);m=number(f,'member') if kind!='against' else None;other=number(f,'other') if kind!='against' else None
    if kind=='goal':check(m in field and (other==0 or other in field and other!=m) and gf<99,'Scorer and optional assist must be distinct on-field players.');other=other or None
    if kind=='against':check(ga<99,'Score limit reached.')
    if kind=='sub':check(m in field and other not in field and other in ids+bench(c,fid) and member(c,tid,other),'Invalid live substitution.')
    c.execute('INSERT INTO md_event(fixture_id,minute,kind,member_id,other_id) VALUES(?,?,?,?,?)',(fid,minute,kind,m,other))
   elif a=='md-finish':
    end=num(f,'minute',max(last,1),md['duration']);check(not one(c,'SELECT 1 FROM hub_stat WHERE fixture_id=?',fid),'Existing stats must be resolved first.');_,played,goals,assists,gf,ga,_=replay(ids,evs,end);c.execute("UPDATE hub_fixture SET status='played',gf=?,ga=? WHERE id=?",(gf,ga,fid))
    keeper=full_match_keeper(c,fid,end)
    for mid,minutes in played.items():
     if minutes or goals.get(mid) or assists.get(mid):
      clean=int(ga==0 and minutes==end and mid==keeper);c.execute('INSERT INTO hub_stat VALUES(?,?,?,?,?,?,0,0)',(fid,mid,goals.get(mid,0),assists.get(mid,0),minutes,clean))
    c.execute("UPDATE md_match SET state='finished',finished_minute=? WHERE fixture_id=?",(end,fid))
 return ('redirect','/matchday')

def pitch(shape,ids,names):
 rows=[1]+list(map(int,shape.split('-')));out='<svg viewBox="0 0 340 440" role="img" aria-label="Football formation" style="width:100%;max-width:400px;display:block;margin:auto;border-radius:12px" xmlns="http://www.w3.org/2000/svg"><rect width="340" height="440" fill="#28704c"/><g fill="none" stroke="#d5e7d0" stroke-width="1.5"><rect x="15" y="15" width="310" height="410" rx="3"/><path d="M15 220H325 M85 15V75H255V15 M85 425V365H255V425"/><circle cx="170" cy="220" r="40"/></g>';idx=0
 for i,count in enumerate(rows):
  y=382-i*324/(len(rows)-1)
  for j in range(count):
   x=30+(j+.5)*280/count;name=names.get(ids[idx],'Player');out+=f'<circle cx="{x}" cy="{y}" r="15" fill="#b6f56a"/><text x="{x}" y="{y+5}" text-anchor="middle" font-size="12" font-weight="bold" fill="#102e24">{idx+1}</text><text x="{x}" y="{y+30}" text-anchor="middle" fill="white" font-size="10">{e(name[:14])}</text>';idx+=1
 return out+'</svg>'
def matchday_page(c,u,csrf):
 own=owner(c,u['role'],u['id']);body='<p class="note">Private matchday tools · planned rotations are suggestions, not a guarantee of equal playing time.</p>'
 if u['role']=='parent':
  for tid in set(l['team_id'] for l in parent_links(c,u)):
   for p in allr(c,"SELECT p.*,f.opponent,f.day FROM md_poll p JOIN hub_fixture f ON f.id=p.fixture_id JOIN hub_season s ON s.id=f.season_id WHERE s.team_id=? AND f.status='played'",tid):
    choices=allr(c,'SELECT m.id,m.name FROM hub_stat st JOIN hub_member m ON m.id=st.member_id WHERE st.fixture_id=? ORDER BY m.name',p['fixture_id']);v=one(c,'SELECT member_id FROM md_vote WHERE fixture_id=? AND account_id=?',p['fixture_id'],u['id']);b='<p>Voting closed.</p>' if p['closed'] else form(csrf,'md-vote',hidden('fixture',p['fixture_id'])+label('Player',sel('member',[(r['id'],r['name']) for r in choices],v['member_id'] if v else None)),'Save private vote');body+=card('Parents’ MOTM · '+p['opponent'],b)
  return page('Matchday',body,csrf,u)
 if not own or not own['approved']:return page('Matchday','<p>Approved team required.</p>',csrf,u)
 import refinements
 tid=own['id'];ms=members(c,tid);names={m['id']:m['name'] for m in ms};choices=list(names.items());brand=one(c,'SELECT * FROM md_brand WHERE team_id=?',tid)
 body+=card('Graphic branding',form(csrf,'md-brand',label('Primary colour',inp('primary',brand['primary_colour'] if brand else '#102e24','color'))+label('Accent colour',inp('accent',brand['accent_colour'] if brand else '#b6f56a','color'))+label('Team initials (not official crest)',inp('initials',brand['initials'] if brand else 'FC')),'Save colours'))
 body+=card('Official badge (manager uploaded; not independently verified)',refinements.media_panel(c,u,csrf,'badge',tid))
 for f in allr(c,'SELECT f.* FROM hub_fixture f JOIN hub_season s ON s.id=f.season_id WHERE s.team_id=? ORDER BY f.day DESC,f.id DESC',tid):
  fid=f['id'];hid=hidden('fixture',fid);md=one(c,'SELECT * FROM md_match WHERE fixture_id=?',fid);b=f'<p>{e(f["day"])} · {e(f["status"])}</p><p><a href="/matchgraphic?fixture={fid}&kind=fixture">Download fixture graphic (SVG)</a> · <a href="/matchgraphic?fixture={fid}&kind=fixture&file=png">PNG</a> · <a href="/matchgraphic?fixture={fid}&kind=fixture&file=png&template=bold">Bold PNG</a></p>'
  if f['status']=='scheduled' and (not md or md['state']=='planned'):
   b+='<details><summary>Set starting formation</summary>'
   for fmt,shape in FORMATS.items():
    size=int(fmt.split('v')[0]);
    if len(ms)<size:continue
    old=lineup(c,fid) if md and md['format']==fmt else []
    b+=f'<details><summary>{fmt}</summary>'+form(csrf,'md-setup',hid+hidden('format',fmt)+label('Outfield shape',inp('shape',md['shape'] if old else shape))+label('Match duration (minutes)',inp('duration',md['duration'] if old else 50,'number'))+''.join(label('Goalkeeper' if i==0 else f'Outfield slot {i}',sel('slot'+str(i),choices,old[i] if old else ms[i]['id'])) for i in range(size)),'Save '+fmt+' formation')+'</details>'
   b+='</details>'
  if md:
   ids=lineup(c,fid);evs=events(c,fid);field,_,_,_,gf,ga,last=replay(ids,evs);b+='<p class="muted">Starting formation</p>'+pitch(md['shape'],ids,names)+f'<p>{e(md["format"])} · {e(md["shape"])} · {md["duration"]} min · {e(md["state"])}</p>'
   if md['state']=='planned' and f['status']=='scheduled':
    plans=allr(c,'SELECT * FROM md_plan WHERE fixture_id=? ORDER BY id',fid);selected=bench(c,fid);b+='<h3>Matchday bench</h3><p class="muted">All non-starters initially included. Exclude absent players before generating a plan; changing the bench clears the plan.</p>'+''.join('<p>'+e(name)+' · '+('Selected' if mid in selected else 'Excluded')+'</p>'+form(csrf,'md-bench',hid+hidden('member',mid)+hidden('enabled',0 if mid in selected else 1),'Exclude' if mid in selected else 'Include') for mid,name in choices if mid not in ids);b+='<h3>Substitution plan</h3>'+''.join(f'<p>{p["minute"]}′ · {e(names.get(p["out_id"]))} off / {e(names.get(p["in_id"]))} on</p>' for p in plans)+form(csrf,'md-rotation',hid+label('Rotate every (minutes)',inp('interval',10,'number')),'Generate / replace rotation plan')+form(csrf,'md-plan',hid+label('Minute',inp('minute',10,'number'))+label('Player off',sel('out',choices))+label('Player on',sel('in',choices)),'Add planned substitution')+form(csrf,'md-start',hid,'Start live match')
   if md['state']=='live':
    on=[(m,names.get(m,'Player')) for m in sorted(field)];off=[x for x in choices if x[0] not in field and x[0] in ids+bench(c,fid)];b+=f'<h2>{gf} – {ga}</h2><p>Last event: {last}′</p>'
    for r in evs:b+=f'<p>{r["minute"]}′ · {e(r["kind"])} · {e(names.get(r["member_id"],""))} {e(names.get(r["other_id"],""))}</p>'
    b+=form(csrf,'md-event',hid+hidden('kind','goal')+label('Minute',inp('minute',last,'number'))+label('Scorer',sel('member',on))+label('Assist',sel('other',[(0,'None')]+on)),'Record goal')+form(csrf,'md-event',hid+hidden('kind','against')+label('Minute',inp('minute',last,'number')),'Record opponent goal')
    if off:b+=form(csrf,'md-event',hid+hidden('kind','sub')+label('Minute',inp('minute',last,'number'))+label('Player off',sel('member',on))+label('Player on',sel('other',off)),'Record substitution')
    if evs:b+=form(csrf,'md-undo',hid,'Undo last event')
    b+=form(csrf,'md-finish',hid+label('Final minute',inp('minute',md['duration'],'number')),'Finish and save result / statistics')+form(csrf,'md-abandon',hid,'Mark match abandoned (no season stats)')
  if f['status']=='played':
   b+=f'<p><b>Final score: {f["gf"]}–{f["ga"]}</b></p><p><a href="/matchgraphic?fixture={fid}&kind=result">Download results graphic (SVG)</a> · <a href="/matchgraphic?fixture={fid}&kind=result&file=png">PNG</a> · <a href="/matchgraphic?fixture={fid}&kind=result&file=png&template=bold">Bold PNG</a></p>';poll=one(c,'SELECT * FROM md_poll WHERE fixture_id=?',fid)
   if not poll:b+=form(csrf,'md-poll',hid,'Open parents’ MOTM vote')
   elif poll['closed']:b+='<p>Parents’ vote closed; award saved to season statistics.</p>'
   else:
    totals=vote_totals(c,fid,tid);b+='<h3>Private vote totals</h3>'+''.join(f'<p>{e(r["name"])} · {r["n"]}</p>' for r in totals)
    if totals:b+=form(csrf,'md-close',hid+label('Winner (top votes; resolve ties)',sel('member',[(r['member_id'],r['name']) for r in totals if r['n']==totals[0]['n']])),'Close vote and save award')
  if md and lineup(c,fid):b+=f'<p><a href="/ref-graphic?fixture={fid}&amp;kind=squad&amp;confirm=1">Download squad PNG (only if you have permission to share names)</a></p>'
  if f['status']=='played':
   for k in ('coach','parent'):
    if one(c,f'SELECT 1 FROM hub_stat WHERE fixture_id=? AND {k}=1',fid):b+=f'<p><a href="/ref-graphic?fixture={fid}&amp;kind={k}&amp;confirm=1">Download {k} MOTM PNG (only if you have permission to share names)</a></p>'
  body+=card('vs '+f['opponent'],b)
 return page('Matchday',body,csrf,u)

def graphic(c,u,query):
 own=owner(c,u['role'],u['id']);check(u['role']=='manager' and own and own['approved'],'Approved manager required.');q={k:v[0] for k,v in parse_qs(query).items()};fid=number(q,'fixture');f=scoped(c,'hub_fixture',fid,own['id']);check(f,'Fixture not accessible.');kind=choice(q,'kind',['fixture','result']);check(kind!='result' or f['status']=='played','Result not recorded.');brand=one(c,'SELECT * FROM md_brand WHERE team_id=?',own['id']);p=brand['primary_colour'] if brand else '#102e24';a=brand['accent_colour'] if brand else '#b6f56a';initials=brand['initials'] if brand else 'FC';score=f'{f["gf"]} – {f["ga"]}' if kind=='result' else 'VS';title='FULL TIME' if kind=='result' else 'MATCH DAY';template=q.get('template','classic');check(template in ('classic','bold'),'Unknown graphic template.');
 if template=='bold':p,a=a,p
 def line(y,val,size,fill='white',weight=700):
  if template=='bold' and fill==a:fill='#b6f56a'
  if template=='bold' and y==190:fill='white'
  return f'<text x="540" y="{y}" text-anchor="middle" font-family="Arial,sans-serif" font-weight="{weight}" font-size="{size}" fill="{fill}">{e(val)}</text>'
 def teamline(y,val):return line(y,val,min(62, max(22, int(880/max(1,len(val)))*2)))
 return f'<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1080" viewBox="0 0 1080 1080"><rect width="1080" height="1080" fill="{p}"/><path d="M0 0H1080L0 780Z" fill="white" opacity=".05"/><path d="M0 1010H1080V1080H0Z" fill="{a}"/><rect x="70" y="70" width="940" height="900" rx="36" fill="#102e24" opacity=".85"/><path d="M480 120H600V210L540 252L480 210Z" fill="{a}"/>'+line(190,initials,35,'#102e24')+line(340,title,48,a)+teamline(470,own['name'])+line(635,score,132)+teamline(755,f['opponent'])+line(855,f['day']+'  •  '+f['kind'],32)+line(930,'PLAYUP  /  GRASSROOTS FOOTBALL',24,a)+'</svg>'


def graphic_png(c,u,query):
 from PIL import Image,ImageDraw,ImageFont
 from io import BytesIO
 from xml.etree import ElementTree as ET
 svg=graphic(c,u,query);root=ET.fromstring(svg);ns='{http://www.w3.org/2000/svg}';children=list(root)
 img=Image.new('RGB',(1080,1080),children[0].attrib['fill']);d=ImageDraw.Draw(img);accent=children[2].attrib['fill'];d.rounded_rectangle((70,70,1010,970),radius=36,fill='#102e24');d.rectangle((0,1010,1080,1080),fill=accent);d.polygon([(480,120),(600,120),(600,210),(540,252),(480,210)],fill=accent)
 for node in root.findall(ns+'text'):
  a=node.attrib;size=int(a['font-size']);val=(node.text or '').replace('–','-').replace('•','/');font=ImageFont.load_default(size=size);
  while d.textlength(val,font=font)>880 and size>12:
   size-=2;font=ImageFont.load_default(size=size)
  d.text((540,int(a['y'])),val,font=font,fill=a['fill'],anchor='ms')
 out=BytesIO();img.save(out,format='PNG');return out.getvalue()
