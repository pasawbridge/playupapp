"""Stage 6A.2: private media, recurring bookkeeping, adult request threads and tournament stats."""
import csv, io, re, warnings
from datetime import date, datetime, timedelta
from calendar import monthrange
from PIL import Image, ImageOps, UnidentifiedImageError, ImageDraw, ImageFont
from teamhub import scoped
import finance
ACTIONS=set('ref-badge ref-photo ref-media-remove ref-thread ref-subs ref-tstat'.split())
def bind(ns): globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','owner','text','number','choice','e','sel','opts','label','inp','form','hidden','card','pill','page'}})
def init(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS ref_media(kind TEXT NOT NULL, object_id INTEGER NOT NULL, data BLOB NOT NULL, PRIMARY KEY(kind,object_id));
 CREATE TABLE IF NOT EXISTS ref_thread(id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES community_request(id),sender INTEGER NOT NULL REFERENCES account(id),body TEXT NOT NULL,created TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS ref_subs(team_id INTEGER NOT NULL REFERENCES team(id),member_id INTEGER NOT NULL REFERENCES hub_member(id),month TEXT NOT NULL,charge_id INTEGER NOT NULL REFERENCES fin_charge(id),PRIMARY KEY(team_id,member_id,month));
 CREATE TABLE IF NOT EXISTS ref_tstat(game_id INTEGER NOT NULL REFERENCES eco_game(id),member_id INTEGER NOT NULL REFERENCES hub_member(id),player_id INTEGER REFERENCES player(id),goals INTEGER NOT NULL,assists INTEGER NOT NULL,minutes INTEGER NOT NULL,PRIMARY KEY(game_id,member_id));
 ''')
def approved(u,own):return u['role']=='manager' and own and own['approved']
def media_form(csrf,kind,oid):
 return f'<form method="post" action="/ref-{kind}" enctype="multipart/form-data">'+hidden('csrf',csrf)+hidden('id',oid)+label('PNG or JPEG (max 2 MB; no personal photos)', '<input type="file" name="image" accept="image/png,image/jpeg" required>')+'<button>Upload '+('club badge' if kind=='badge' else 'equipment photo')+'</button></form>'
def normalized(data):
 check(isinstance(data,bytes) and 0<len(data)<=2*1024*1024,'Choose an image under 2 MB.')
 try:
  with warnings.catch_warnings():
   warnings.simplefilter('error',Image.DecompressionBombWarning)
   im=Image.open(io.BytesIO(data));check(im.format in ('JPEG','PNG') and im.width*im.height<=12000000 and not getattr(im,'is_animated',False),'Only still PNG/JPEG images up to 12 megapixels.');im.load();im=ImageOps.exif_transpose(im).convert('RGBA');im.thumbnail((800,800));out=io.BytesIO();im.save(out,format='PNG');return out.getvalue()
 except (UnidentifiedImageError,OSError,Image.DecompressionBombError,Image.DecompressionBombWarning,ValueError):check(False,'Invalid image.')
def media_scope(c,u,kind,oid,write=False):
 if kind=='badge':return one(c,'SELECT id FROM team WHERE id=? AND manager_id=? AND approved=1',oid,u['id'])
 if kind=='photo':
  l=one(c,"SELECT * FROM community_listing WHERE id=? AND kind IN ('Equipment sale','Equipment donation')",oid)
  return l and (l['owner_id']==u['id'] or (not write and (l['state']=='open' or one(c,'SELECT id FROM community_request WHERE listing_id=? AND requester=?',oid,u['id']))))
 return False
def media(c,u,kind,oid):
 check(media_scope(c,u,kind,oid),'Image not accessible.');r=one(c,'SELECT data FROM ref_media WHERE kind=? AND object_id=?',kind,oid);check(r,'Image not found.');return r['data']
def media_panel(c,u,csrf,kind,oid):
 r=one(c,'SELECT 1 FROM ref_media WHERE kind=? AND object_id=?',kind,oid);b=''
 if r and media_scope(c,u,kind,oid):b+=f'<img alt="{kind}" src="/ref-media?kind={kind}&amp;id={oid}" style="max-width:180px;max-height:180px;object-fit:contain">'
 if media_scope(c,u,kind,oid,True):
  b+=media_form(csrf,kind,oid)
  if r:b+=form(csrf,'ref-media-remove',hidden('kind',kind)+hidden('id',oid),'Remove image')
 return b
def thread_scope(c,u,rid):
 r=one(c,'SELECT r.*,l.owner_id FROM community_request r JOIN community_listing l ON l.id=r.listing_id WHERE r.id=?',rid);check(r and u['id'] in (r['requester'],r['owner_id']),'Thread not accessible.');return r
def thread_panel(c,u,csrf,rid):
 r=thread_scope(c,u,rid);b='<details><summary>Private adult request conversation</summary>'
 for x in allr(c,'SELECT * FROM ref_thread WHERE request_id=? ORDER BY id DESC LIMIT 100',rid)[::-1]:b+=f'<p><b>{"You" if x["sender"]==u["id"] else "Other adult"}</b> · {e(x["body"])}</p>'
 if r['state'] in ('pending','accepted'):b+=form(csrf,'ref-thread',hidden('request',rid)+label('Message (no child details or contact information)','<textarea name="body" maxlength="500" required></textarea>'),'Send private message')
 return b+'</details>'
def action(c,u,csrf,a,f,own):
 if a in ('ref-badge','ref-photo','ref-media-remove'):
  kind=choice(f,'kind',['badge','photo']) if a=='ref-media-remove' else a[4:];oid=number(f,'id');check(media_scope(c,u,kind,oid,True),'Image owner only.')
  if a=='ref-media-remove':c.execute('DELETE FROM ref_media WHERE kind=? AND object_id=?',(kind,oid))
  else:c.execute('INSERT INTO ref_media VALUES(?,?,?) ON CONFLICT(kind,object_id) DO UPDATE SET data=excluded.data',(kind,oid,normalized(f.get('image'))))
  return ('redirect','/matchday' if kind=='badge' else '/community')
 if a=='ref-thread':
  r=thread_scope(c,u,number(f,'request'));from production import message_allowed;message_allowed(c,r['requester'],r['owner_id']);check(r['state'] in ('pending','accepted'),'Conversation closed.');body=text(f,'body',500);check(not re.search(r'\b(?:https?://|www\.|\S+@\S+)|(?:\d[\s().+-]*){7,}',body,re.I),'Do not share contact details or links.');c.execute('INSERT INTO ref_thread(request_id,sender,body,created) VALUES(?,?,?,?)',(r['id'],u['id'],body,datetime.utcnow().isoformat()));return ('redirect','/community')
 check(approved(u,own),'Approved manager required.');tid=own['id']
 if a=='ref-subs':
  month=f.get('month','');check(bool(re.fullmatch(r'\d{4}-\d{2}',month)),'Choose a valid month.');d=date.fromisoformat(month+'-01');day=number(f,'due_day');check(1<=day<=31,'Due day 1–31.');n=finance.amount(f);due=d.replace(day=min(day,monthrange(d.year,d.month)[1])).isoformat();title='Monthly subs '+month
  for m in allr(c,'SELECT id FROM hub_member WHERE team_id=? AND active=1',tid):
   mid=m['id']
   if one(c,'SELECT 1 FROM ref_subs WHERE team_id=? AND member_id=? AND month=?',tid,mid,month):continue
   existing=one(c,"SELECT id FROM fin_charge WHERE team_id=? AND member_id=? AND title=? AND due=? AND category='Team subs' AND void=0",tid,mid,title,due)
   if existing:cid=existing['id']
   else:
    link=one(c,'SELECT id FROM com_link WHERE team_id=? AND member_id=? AND active=1',tid,mid);cid=c.execute("INSERT INTO fin_charge(team_id,member_id,link_id,title,category,due,pence) VALUES(?,?,?,?,'Team subs',?,?)",(tid,mid,link['id'] if link else None,title,due,n)).lastrowid
   c.execute('INSERT INTO ref_subs VALUES(?,?,?,?)',(tid,mid,month,cid))
  return ('redirect','/finance')
 if a=='ref-tstat':
  g=one(c,'SELECT g.*,t.duration FROM eco_game g JOIN eco_tournament t ON t.id=g.tournament WHERE g.id=?',number(f,'game'));check(g and tid in (g['home'],g['away']) and g['home_score'] is not None,'Played game for your team required.');mid=number(f,'member');check(one(c,'SELECT id FROM hub_member WHERE id=? AND team_id=? AND active=1',mid,tid),'Squad member not accessible.');goals,assists,mins=[number(f,k) for k in ('goals','assists','minutes')];score=g['home_score'] if tid==g['home'] else g['away_score'];check(0<=goals<=score and 0<=assists<=score and 1<=mins<=g['duration'],'Invalid statistics.');others=one(c,'SELECT coalesce(sum(s.goals),0) g,coalesce(sum(s.assists),0) a FROM ref_tstat s JOIN hub_member m ON m.id=s.member_id WHERE s.game_id=? AND m.team_id=? AND s.member_id<>?',g['id'],tid,mid);check(others['g']+goals<=score and others['a']+assists<=score,'Statistics exceed team score.');link=one(c,'SELECT player_id FROM com_link WHERE member_id=? AND team_id=? AND active=1',mid,tid);prev=one(c,'SELECT player_id FROM ref_tstat WHERE game_id=? AND member_id=?',g['id'],mid);check(not one(c,'SELECT 1 FROM com_link WHERE member_id=? GROUP BY member_id HAVING count(DISTINCT player_id)>1',mid),'Reused squad slot; create a dedicated roster slot.');pid=prev['player_id'] if prev else link['player_id'] if link else None;c.execute('INSERT INTO ref_tstat VALUES(?,?,?,?,?,?) ON CONFLICT(game_id,member_id) DO UPDATE SET goals=excluded.goals,assists=excluded.assists,minutes=excluded.minutes',(g['id'],mid,pid,goals,assists,mins));return ('redirect','/ecosystem')
 check(False,'Unknown action.')
def subs_panel(csrf):return card('Monthly subs batch','<p>Creates one charge per active squad member for the selected month. Re-running does not charge anyone twice. No funds moved.</p>'+form(csrf,'ref-subs',label('Month',inp('month',date.today().strftime('%Y-%m'),'month'))+label('Due day (clamped to end of month)',inp('due_day',1,'number'))+finance.amt(),'Generate monthly subs')+'<p><a href="/ref-finance.csv">Download team ledger CSV</a></p>')
def finance_csv(c,u):
 own=owner(c,u['role'],u['id']);check(approved(u,own),'Approved manager required.');tid=own['id'];out=io.StringIO();w=csv.writer(out);w.writerow(['Type','ID','Date / due','Category','Description','Member','GBP','Voided'])
 def safe(v):
  s=str(v if v is not None else '');return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s
 def row(vals):w.writerow([safe(v) for v in vals])
 for r in allr(c,'SELECT q.*,m.name FROM fin_charge q JOIN hub_member m ON m.id=q.member_id WHERE q.team_id=? ORDER BY q.id',tid):row(['Charge',r['id'],r['due'],r['category'],r['title'],r['name'],f'{r["pence"]/100:.2f}',r['void']])
 for r in allr(c,'SELECT p.*,q.category,q.title,m.name FROM fin_payment p JOIN fin_charge q ON q.id=p.charge_id JOIN hub_member m ON m.id=q.member_id WHERE q.team_id=? ORDER BY p.id',tid):row(['Payment',r['id'],r['day'],r['category'],r['title'],r['name'],f'{r["pence"]/100:.2f}',r['void']])
 for r in allr(c,'SELECT * FROM fin_entry WHERE team_id=? ORDER BY id',tid):row([r['direction'],r['id'],r['day'],r['category'],r['title'],'',f'{r["pence"]/100:.2f}',r['void']])
 return out.getvalue().encode('utf-8-sig')
def tournament_panel(c,u,csrf,g,own):
 if not approved(u,own) or own['id'] not in (g['home'],g['away']) or g['home_score'] is None:return ''
 ms=allr(c,'SELECT id,name FROM hub_member WHERE team_id=? AND active=1 ORDER BY name',own['id']);b='<details><summary>Record your tournament player statistics</summary>'
 for m in ms:
  st=one(c,'SELECT * FROM ref_tstat WHERE game_id=? AND member_id=?',g['id'],m['id']);b+=form(csrf,'ref-tstat',hidden('game',g['id'])+hidden('member',m['id'])+'<p>'+e(m['name'])+'</p>'+''.join(label(k.title(),inp(k,st[k] if st else (1 if k=='minutes' else 0),'number')) for k in ('goals','assists','minutes')),'Save player statistics')
 return b+'</details>'
def tournament_passport(c,pid):
 rows=allr(c,'SELECT s.*,t.name,t.day FROM ref_tstat s JOIN eco_game g ON g.id=s.game_id JOIN eco_tournament t ON t.id=g.tournament WHERE s.player_id=? ORDER BY t.day DESC',pid)
 return card('Tournament career records',f'<p>{len(rows)} appearances · {sum(r["goals"] for r in rows)} goals · {sum(r["assists"] for r in rows)} assists · {sum(r["minutes"] for r in rows)} minutes</p><p>Separate from squad and guest totals to prevent double counting.</p>'+''.join(f'<p>{e(r["name"])} · {e(r["day"])} · {r["goals"]} goals · {r["assists"]} assists · {r["minutes"]} min</p>' for r in rows))
def extra_graphic(c,u,q):
 own=owner(c,u['role'],u['id']);check(approved(u,own),'Approved manager required.');fid=number(q,'fixture');f=scoped(c,'hub_fixture',fid,own['id']);check(f,'Fixture not accessible.');kind=choice(q,'kind',['squad','coach','parent']);check(q.get('confirm')=='1','Confirm permission to include player names.');brand=one(c,'SELECT * FROM md_brand WHERE team_id=?',own['id']);accent=brand['accent_colour'] if brand else '#b6f56a';primary=brand['primary_colour'] if brand else '#102e24';im=Image.new('RGB',(1080,1080),primary);d=ImageDraw.Draw(im);d.polygon([(0,0),(1080,0),(1080,250),(0,620)],fill='#102e24');d.rounded_rectangle((55,55,1025,1025),radius=28,fill='#102e24');d.rectangle((55,990,1025,1025),fill=accent)
 def line(y,val,size,col='white'):
  font=ImageFont.load_default(size=size)
  while d.textlength(val,font=font)>900 and size>12:size-=2;font=ImageFont.load_default(size=size)
  d.text((540,y),val,font=font,fill=col,anchor='mm')
 badge=one(c,"SELECT data FROM ref_media WHERE kind='badge' AND object_id=?",own['id'])
 if badge:
  pic=Image.open(io.BytesIO(badge['data']));pic.thumbnail((135,135));im.paste(pic,((1080-pic.width)//2,75),pic)
 else:line(135,brand['initials'] if brand else 'FC',58,accent)
 line(245,own['name'],42);line(315,'MATCHDAY SQUAD' if kind=='squad' else ('COACHES’ PLAYER OF THE MATCH' if kind=='coach' else 'PARENTS’ PLAYER OF THE MATCH'),45,accent);line(375,'vs '+f['opponent']+'  /  '+f['day'],32)
 if kind=='squad':
  import matchday
  ids=matchday.lineup(c,fid);bs=matchday.bench(c,fid);check(ids,'Set a starting formation first.');names={r['id']:r['name'] for r in allr(c,'SELECT id,name FROM hub_member WHERE team_id=?',own['id'])};items=[('STARTING',i) for i in ids]+[('SUB',i) for i in bs];check(len(items)<=36,'Squad graphic supports up to 36 players.');cols=2 if len(items)>9 else 1;rows=(len(items)+cols-1)//cols;step=min(55,480//max(1,rows))
  for i,(typ,mid) in enumerate(items):
   x=540 if cols==1 else 315+(i//rows)*450;y=440+(i%rows)*step;val=typ+' · '+names[mid];size=min(32,step-2);font=ImageFont.load_default(size=size)
   while d.textlength(val,font=font)>(410 if cols==2 else 880) and size>10:size-=1;font=ImageFont.load_default(size=size)
   d.text((x,y),val,font=font,fill='white',anchor='mm')
 else:
  check(f['status']=='played','Played match required.');award=allr(c,f'SELECT m.name FROM hub_stat s JOIN hub_member m ON m.id=s.member_id WHERE s.fixture_id=? AND s.{kind}=1',fid);check(len(award)==1,'Record a single award winner first.');line(620,award[0]['name'],96);line(750,f'{f["gf"]} – {f["ga"]}',60,accent)
 line(945,'PLAYUP  /  GRASSROOTS FOOTBALL',25);out=io.BytesIO();im.save(out,format='PNG');return out.getvalue()
def overlay_badge(c,u,png):
 own=owner(c,u['role'],u['id']);r=one(c,"SELECT data FROM ref_media WHERE kind='badge' AND object_id=?",own['id']) if own else None
 if not r:return png
 im=Image.open(io.BytesIO(png)).convert('RGB');pic=Image.open(io.BytesIO(r['data']));pic.thumbnail((150,150));d=ImageDraw.Draw(im);d.rectangle((460,95,620,265),fill='#102e24');im.paste(pic,((1080-pic.width)//2,180-pic.height//2),pic);out=io.BytesIO();im.save(out,format='PNG');return out.getvalue()
