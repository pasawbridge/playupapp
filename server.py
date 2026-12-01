"""PlayUp Stage 1B. Private test server. No real child data. Python 3.11+, stdlib."""
import os, sys, sqlite3, secrets, hashlib, hmac, time, re
from datetime import date, datetime
from contextlib import contextmanager
from html import escape
from http.cookies import SimpleCookie
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server
from pathlib import Path
import interface

BASE=Path(__file__).resolve().parent
DB=os.environ.get('PLAYUP_DB',str(BASE/'playup-v2.sqlite3'))
CODE=os.environ.get('PLAYUP_TEST_CODE','')
SECURE=os.environ.get('PLAYUP_HTTPS')=='1'
LEVELS=['Low','Mid','Mid+','High','High+']
AGES=[f'U{i}' for i in range(7,19)]
POSITIONS=['Goalkeeper','Defender','Midfielder','Left winger','Right winger','Striker','Any']
AREAS=['Liverpool','Mossley Hill','Kirkby','Halewood','Formby','Other']
class Invalid(Exception): pass

def init():
    with sqlite3.connect(DB) as c:
        if c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='account'").fetchone() and 'selected' not in {r[1] for r in c.execute('PRAGMA table_info(account)')}:
            raise SystemExit('Old Stage 1B database detected. Use a new PLAYUP_DB path; automatic migration is not provided.')
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS account(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('parent','manager')), selected INTEGER);
        CREATE TABLE IF NOT EXISTS session(token TEXT PRIMARY KEY, account_id INTEGER REFERENCES account(id), csrf TEXT NOT NULL, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS player(id INTEGER PRIMARY KEY, parent_id INTEGER NOT NULL REFERENCES account(id), alias TEXT NOT NULL, age TEXT NOT NULL, pos TEXT NOT NULL, level INTEGER NOT NULL DEFAULT 2 CHECK(level BETWEEN 0 AND 4), rated INTEGER NOT NULL DEFAULT 0, cycle INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 0, day TEXT, area TEXT, start TEXT, end TEXT);
        CREATE TABLE IF NOT EXISTS team(id INTEGER PRIMARY KEY, manager_id INTEGER NOT NULL REFERENCES account(id), name TEXT NOT NULL, age TEXT NOT NULL, level INTEGER NOT NULL CHECK(level BETWEEN 0 AND 4), approved INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS vacancy(id INTEGER PRIMARY KEY, team_id INTEGER NOT NULL REFERENCES team(id), day TEXT NOT NULL, kickoff TEXT NOT NULL, area TEXT NOT NULL, pos TEXT NOT NULL, sos INTEGER NOT NULL DEFAULT 0, open INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS invitation(id INTEGER PRIMARY KEY, player_id INTEGER NOT NULL REFERENCES player(id), vacancy_id INTEGER NOT NULL REFERENCES vacancy(id), sender TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', UNIQUE(player_id,vacancy_id));
        CREATE TABLE IF NOT EXISTS assessment(id INTEGER PRIMARY KEY, player_id INTEGER NOT NULL REFERENCES player(id), manager_id INTEGER NOT NULL REFERENCES account(id), invitation_id INTEGER UNIQUE NOT NULL REFERENCES invitation(id), level INTEGER NOT NULL CHECK(level BETWEEN 0 AND 4), cycle INTEGER NOT NULL DEFAULT 0, UNIQUE(player_id,manager_id,cycle));
        CREATE TABLE IF NOT EXISTS rating_history(id INTEGER PRIMARY KEY, player_id INTEGER NOT NULL, old_level INTEGER NOT NULL, new_level INTEGER NOT NULL, cycle INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS recruitment(player_id INTEGER PRIMARY KEY REFERENCES player(id), area TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS recruitment_team(team_id INTEGER PRIMARY KEY REFERENCES team(id), area TEXT NOT NULL, pos TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS trial(id INTEGER PRIMARY KEY, player_id INTEGER NOT NULL REFERENCES player(id), team_id INTEGER NOT NULL REFERENCES team(id), sender TEXT NOT NULL, day TEXT NOT NULL, kickoff TEXT NOT NULL, area TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending');
        CREATE TABLE IF NOT EXISTS friendly(id INTEGER PRIMARY KEY, team_id INTEGER NOT NULL REFERENCES team(id), day TEXT NOT NULL, kickoff TEXT NOT NULL, area TEXT NOT NULL, format TEXT NOT NULL, open INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS friendly_request(id INTEGER PRIMARY KEY, friendly_id INTEGER NOT NULL REFERENCES friendly(id), team_id INTEGER NOT NULL REFERENCES team(id), status TEXT NOT NULL DEFAULT 'pending', UNIQUE(friendly_id,team_id));
        ''')
        init_hub(c)
        init_comms(c)
        init_finance(c)
        init_matchday(c)
        init_development(c)
        integration.init(c)
        ecosystem.init(c)
        community.init(c)
        opportunities.init(c)
        refinements.init(c)
        security.init(c)
        production.init(c)
@contextmanager
def db():
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); c.execute('BEGIN IMMEDIATE')
    try: yield c; c.commit()
    except: c.rollback(); raise
    finally: c.close()
def one(c,q,*a): return c.execute(q,a).fetchone()
def allr(c,q,*a): return c.execute(q,a).fetchall()
def check(cond,msg):
    if not cond: raise Invalid(msg)
def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def pw_hash(p,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+'$'+hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600000).hex()
def verify(p,h): return hmac.compare_digest(pw_hash(p,h.split('$')[0]),h)
def e(x): return escape(str(x if x is not None else ''),quote=True)
def sel(name,values,current=None):
    return '<select name="'+name+'">'+''.join(f'<option value="{e(v)}"'+(' selected' if str(v)==str(current) else '')+f'>{e(l)}</option>' for v,l in values)+'</select>'
def opts(vals): return [(v,v) for v in vals]
def label(title,body): return f'<label>{e(title)}{body}</label>'
def inp(name,value='',typ='text',extra=''): return f'<input name="{name}" type="{typ}" value="{e(value)}" {extra} required>'
def form(csrf,action,body,button): return f'<form method="post" action="/{action}"><input type="hidden" name="csrf" value="{e(csrf)}">{body}<button>{e(button)}</button></form>'
def hidden(k,v): return f'<input type="hidden" name="{k}" value="{e(v)}">'
def card(title,body): return f'<section><h2>{e(title)}</h2>{body}</section>'
def pill(x): return f'<span class="pill">{e(x)}</span>'
def number(f,k):
    try: return int(f.get(k,''))
    except ValueError: raise Invalid('Invalid selection.')
def choice(f,k,vals):
    v=f.get(k,''); check(v in vals,'Invalid '+k+'.'); return v
def text(f,k,n=50):
    v=f.get(k,'').strip(); check(1<=len(v)<=n,'Enter a valid '+k+'.'); return v
def valid_date(f,k='day'):
    v=f.get(k,'')
    try: d=date.fromisoformat(v)
    except ValueError: raise Invalid('Invalid date.')
    check(d>=date.today(),'Choose today or a future date.'); return v
def valid_time(f,k):
    v=f.get(k,''); check(bool(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',v)),'Invalid time.'); return v

def votes_for(c,p): return allr(c,'SELECT level,count(*) n FROM assessment WHERE player_id=? AND cycle=? GROUP BY level',p['id'],p['cycle'])
def effective(c,p):
    return max([p['level']]+[r['level'] for r in votes_for(c,p) if r['n']>=3])
def classification(c,p):
    candidates=[r for r in votes_for(c,p) if r['n']>=3 and r['level']!=p['level']]
    if len(candidates)==1: return 'Provisional '+LEVELS[candidates[0]['level']]+' · '+str(candidates[0]['n'])+'/6'
    return 'Mixed evidence — review needed' if candidates else 'Confirmed '+LEVELS[p['level']]
def reclassify(c,pid):
    p=one(c,'SELECT * FROM player WHERE id=?',pid); votes=votes_for(c,p)
    candidates=[r for r in votes if r['n']>=3 and r['level']!=p['level']]
    if len(candidates)==1 and candidates[0]['n']>=6 and not any(r['level']==p['level'] and r['n']>=3 for r in votes):
        tier=candidates[0]['level']; c.execute('INSERT INTO rating_history(player_id,old_level,new_level,cycle) VALUES(?,?,?,?)',(pid,p['level'],tier,p['cycle'])); c.execute('UPDATE player SET level=?,cycle=cycle+1 WHERE id=?',(tier,pid))

def booking(c,pid,day): return one(c,"SELECT i.id FROM invitation i JOIN vacancy v ON v.id=i.vacancy_id WHERE i.player_id=? AND v.day=? AND i.status IN ('confirmed','completed')",pid,day)
def eligible(c,p,v):
    if not p or not v or not v['approved'] or not v['open']: return False
    return bool(p['rated'] and p['active'] and p['age']==v['age'] and effective(c,p)<=v['level'] and p['day']==v['day'] and p['day']>=date.today().isoformat() and p['area']==v['area'] and p['start']<=v['kickoff']<p['end'] and (v['pos']=='Any' or p['pos']==v['pos']) and not booking(c,p['id'],v['day']) and not integration.player_conflict(c,p['id'],v['day'],v['kickoff']))
def vacancy(c,vid): return one(c,'SELECT v.*,t.manager_id,t.name,t.age,t.level,t.approved FROM vacancy v JOIN team t ON t.id=v.team_id WHERE v.id=?',vid)
def invite_data(c,iid): return one(c,'SELECT i.*,p.parent_id,v.team_id,t.manager_id,v.day FROM invitation i JOIN player p ON p.id=i.player_id JOIN vacancy v ON v.id=i.vacancy_id JOIN team t ON t.id=v.team_id WHERE i.id=?',iid)
def profiles(c,role,aid): return allr(c,'SELECT * FROM '+('player WHERE parent_id=?' if role=='parent' else 'team WHERE manager_id=?')+' ORDER BY id',aid)
def owner(c,role,aid):
    rows=profiles(c,role,aid); selected=one(c,'SELECT selected FROM account WHERE id=?',aid)['selected']; return next((r for r in rows if r['id']==selected),rows[0] if rows else None)
def profile_switch(c,u,csrf):
    rows=profiles(c,u['role'],u['id']); own=owner(c,u['role'],u['id']); parent=u['role']=='parent'
    return card('Switch '+('player' if parent else 'team'), (form(csrf,'select-profile',sel('id',[(r['id'],r['alias'] if parent else r['name']) for r in rows],own['id']),'Switch profile') if rows else '')+form(csrf,'add-profile',label('Fictional name',inp('name'))+label('Age group',sel('age',opts(AGES),'U10'))+(label('Position',sel('pos',opts(POSITIONS[:-1]))) if parent else label('Proposed level',sel('level',list(enumerate(LEVELS)),2))),'Add another '+('player' if parent else 'team')))

STYLE=interface.STYLE
def page(title,body,csrf='',user=None):
    side,bottom=interface.navigation(title,user['role'],form(csrf,'logout','','Sign out')) if user else ('','')
    mode='Parent workspace' if user and user['role']=='parent' else 'Manager workspace' if user else 'Private preview'
    if user and interface.TITLE_PATH.get(title)=='/': body=interface.quick(user['role'])+body
    return f'<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#102e24"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="PlayUp"><link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/app-icon-192.png"><title>{e(title)} | PlayUp</title><style>{STYLE}</style></head><body><a class="skip" href="#main">Skip to content</a><div class="shell"><header class="masthead"><div><a class="brand" href="/" aria-label="PlayUp home">play<i>up.</i></a><small>The home of grassroots football.</small></div><div class="status">FREE · PRIVATE TEST<span>{mode}</span></div></header><div class="layout{"" if user else " guest"}">{side}<div class="content"><main id="main"><p class="eyebrow">{mode}</p><h1 class="page-title">{e(title)}</h1>{body}</main><footer>Stage 7A · Private test only. Use fictional player and team details. No real children’s information. All features planned free for the first two years.</footer></div>{bottom}</div></div></body></html>'
def auth(csrf,msg=''):
    common=label('Test email',inp('email',typ='email',extra='maxlength="120"'))+label('Password (12+ characters)',inp('password',typ='password',extra='minlength="12" maxlength="128"'))
    return page('Welcome to PlayUp',f'<p class="note warn">Private testing only. Use fictional profiles and the test access code supplied by the operator.</p>{msg}'+card('Sign in',form(csrf,'login',common+label('Authenticator / recovery code (if enabled)','<input name="factor" autocomplete="one-time-code">'),'Sign in'))+card('Create test account',form(csrf,'register',common+label('Account type',sel('role',opts(['parent','manager'])))+label('Private test access code',inp('code',typ='password')),'Create account'))+production.recovery_form(csrf))
def dashboard(c,u,csrf):
    role=u['role']; aid=u['id']; own=owner(c,role,aid)
    col='p.parent_id' if role=='parent' else 't.manager_id'
    guest=one(c,"SELECT count(*) n FROM invitation i JOIN player p ON p.id=i.player_id JOIN vacancy v ON v.id=i.vacancy_id JOIN team t ON t.id=v.team_id WHERE i.status='pending' AND i.sender<>? AND "+col+'=?',role,aid)['n']
    trials=one(c,"SELECT count(*) n FROM trial i JOIN player p ON p.id=i.player_id JOIN team t ON t.id=i.team_id WHERE i.status='pending' AND i.sender<>? AND "+col+'=?',role,aid)['n']
    friendly=one(c,"SELECT count(*) n FROM friendly_request q JOIN friendly f ON f.id=q.friendly_id JOIN team t ON t.id=f.team_id WHERE q.status='pending' AND t.manager_id=?",aid)['n'] if role=='manager' else 0
    alerts=card('New activity',f'<p><a href="/inbox">Guest invitations: {guest}</a> · <a href="/transfer">Training trials: {trials}</a> · <a href="/friendlies">Friendly requests: {friendly}</a></p><p class="muted">Refresh for updates. No phone push notifications yet.</p>')
    if role=='parent':
        body='<p class="muted">Parent dashboard · Your player, availability and eligible games.</p>'+alerts+profile_switch(c,u,csrf)
        body+=card('Player profile',form(csrf,'player',label('Fictional player alias',inp('alias',own['alias'] if own else '',extra='maxlength="50"'))+label('Age group',sel('age',opts(AGES),own['age'] if own else 'U10'))+label('Position',sel('pos',opts(POSITIONS[:-1]),own['pos'] if own else 'Left winger')),'Save profile'))
        if own:
            body+=card('Private playing classification',pill(classification(c,own)+' · Eligible at '+LEVELS[effective(c,own)]+' or above' if own['rated'] else 'Awaiting operator classification')+'<p class="muted">The test operator sets the initial team-based level; parents cannot edit it.</p>')
            if own['rated']:
                av=label('Date',inp('day',own['day'] or date.today().isoformat(),'date'))+label('Area',sel('area',opts(AREAS),own['area']))+label('From',inp('start',own['start'] or '09:00','time'))+label('Until',inp('end',own['end'] or '15:00','time'))
                body+=card('Match availability',pill('Available' if own['active'] else 'Unavailable')+form(csrf,'availability',av,'Make available')+(form(csrf,'pause','','Pause availability') if own['active'] else ''))
            body+='<h2>Find a game</h2>'
            count=0
            for v in allr(c,'SELECT v.*,t.name,t.age,t.level,t.approved,t.manager_id FROM vacancy v JOIN team t ON t.id=v.team_id WHERE v.open=1 AND t.approved=1 ORDER BY v.day,v.kickoff'):
                if not eligible(c,own,v): continue
                count+=1
                existing=one(c,'SELECT status FROM invitation WHERE player_id=? AND vacancy_id=?',own['id'],v['id'])
                body+=card(v['name'],pill(LEVELS[v['level']])+f'<p>{e(v["day"])} · {e(v["kickoff"])} · {e(v["area"])} · {e(v["pos"])}</p>'+(pill(existing['status']) if existing and existing['status'] not in ('withdrawn','cancelled','declined') else form(csrf,'request',hidden('vacancy',v['id']),'Request to play')))
            if not count: body+=card('No eligible games yet','<p class="muted">Set availability and wait for approved teams to publish matching vacancies.</p>')
        return page('Find your next game',body,csrf,u)
    body='<p class="muted">Manager dashboard · Your team, vacancies and eligible guest players.</p>'+alerts+profile_switch(c,u,csrf)
    if not own or not own['approved']:
        fields=label('Fictional team name',inp('name',own['name'] if own else ''))+label('Age group',sel('age',opts(AGES),own['age'] if own else 'U10'))+label('Proposed level',sel('level',list(enumerate(LEVELS)),own['level'] if own else 2))
        body+=card('Register your test team',form(csrf,'team',fields,'Save team')+'<p class="muted">'+('Awaiting test operator approval.' if own else 'Test operator approval is required before publishing.')+'</p>')
    else:
        body+=card(own['name'],pill('Operator approved')+' '+pill(own['age'])+' '+pill(LEVELS[own['level']]))
        fields=label('Date',inp('day',date.today().isoformat(),'date'))+label('Kick-off',inp('kickoff','10:00','time'))+label('Area',sel('area',opts(AREAS)))+label('Position needed',sel('pos',opts(POSITIONS),'Any'))+label('Vacancy type',sel('sos',[('0','Standard'),('1','Emergency SOS')]))+label('Host has checked match permission (test)',sel('permission',[('0','Not confirmed'),('1','Confirmed')]))
        body+=card('Post a guest-player vacancy',form(csrf,'vacancy',fields,'Publish test vacancy'))
        for v in allr(c,'SELECT v.*,t.name,t.age,t.level,t.approved,t.manager_id FROM vacancy v JOIN team t ON t.id=v.team_id WHERE t.id=? AND v.open=1 ORDER BY v.day,v.kickoff',own['id']):
            inner=f'<p>{e(v["day"])} · {e(v["kickoff"])} · {e(v["area"])} · {e(v["pos"])}</p>'+ (pill('SOS') if v['sos'] else '')
            n=0
            for p in allr(c,'SELECT * FROM player WHERE active=1 AND rated=1 AND age=? AND day=? AND area=?',v['age'],v['day'],v['area']):
                if not eligible(c,p,v): continue
                n+=1; existing=one(c,'SELECT status FROM invitation WHERE player_id=? AND vacancy_id=?',p['id'],v['id'])
                inner+=f'<hr><b>{e(p["alias"])}</b> · {e(p["pos"])} · {e(LEVELS[effective(c,p)])}'+(pill(existing['status']) if existing and existing['status'] not in ('withdrawn','cancelled','declined') else form(csrf,'invite',hidden('vacancy',v['id'])+hidden('player',p['id']),'Invite to play'))
            if not n: inner+='<p class="muted">No eligible players currently available.</p>'
            body+=card('Open vacancy',inner)
    return page('Manage your team',body,csrf,u)
def inbox(c,u,csrf):
    role=u['role']; aid=u['id']; body='<p class="muted">Shared database · Refresh to see changes made by the other account.</p>'
    records=allr(c,'SELECT i.*,p.alias,p.parent_id,t.name,t.manager_id,v.day,v.kickoff FROM invitation i JOIN player p ON p.id=i.player_id JOIN vacancy v ON v.id=i.vacancy_id JOIN team t ON t.id=v.team_id WHERE '+('p.parent_id=?' if role=='parent' else 't.manager_id=?')+' ORDER BY i.id DESC',aid)
    for i in records:
        inner=f'<p>{e(i["alias"])} · {e(i["name"])} · {e(i["day"])} · {e(i["kickoff"])}</p>'+pill(i['status'])
        if i['status']=='pending' and i['sender']!=role:
            inner+=form(csrf,'accept',hidden('id',i['id']),'Accept')+form(csrf,'decline',hidden('id',i['id']),'Decline')
        elif i['status'] in ('pending','confirmed'): inner+=form(csrf,'cancel',hidden('id',i['id']),'Cancel')
        if role=='manager' and i['status']=='confirmed' and i['day']<=date.today().isoformat(): inner+=form(csrf,'complete',hidden('id',i['id']),'Mark completed (test appearance)')
        if role=='manager' and i['status']=='completed' and not one(c,'SELECT id FROM assessment WHERE invitation_id=?',i['id']) and not one(c,'SELECT id FROM assessment WHERE player_id=? AND manager_id=? AND cycle=(SELECT cycle FROM player WHERE id=?)',i['player_id'],aid,i['player_id']): inner+=form(csrf,'assess',hidden('id',i['id'])+label('Observed competition level',sel('level',list(enumerate(LEVELS)))),'Submit assessment')
        body+=card('Match invitation' if i['sender']=='manager' else 'Match request',inner)
    if not records: body+=card('Nothing yet','Your invitations and match requests will appear here.')
    return page('Invitations',body,csrf,u)
def action(c,u,csrf,a,f):
    check(hmac.compare_digest(f.get('csrf',''),csrf),'Session expired; refresh and retry.')
    if a in production.PUBLIC: return production.reset(c,u,f)
    if a in ('login','register'):
        check(not u,'Sign out first.')
        email=text(f,'email',120).lower(); pw=f.get('password',''); check(re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email) and 12<=len(pw)<=128,'Use a valid test email and a password of 12–128 characters.')
        if a=='register':
            check(bool(CODE) and hmac.compare_digest(f.get('code','').encode(),CODE.encode()),'Incorrect test access code.')
            role=choice(f,'role',['parent','manager']); check(not one(c,'SELECT id FROM account WHERE email=?',email),'Account already exists.')
            aid=c.execute('INSERT INTO account(email,password,role) VALUES(?,?,?)',(email,pw_hash(pw),role)).lastrowid
        else:
            user=one(c,'SELECT * FROM account WHERE email=?',email); valid=verify(pw,user['password'] if user else '00000000000000000000000000000000$'+'0'*64); check(user is not None and valid and not security.suspended(c,user['id']),'Incorrect email or password, or account unavailable.'); aid=user['id']; check(production.consume_factor(c,aid,f.get('factor','')),'Incorrect email, password or second factor.')
        security.audit(c,aid,'registered' if a=='register' else 'signed_in')
        return ('session',aid)
    check(u is not None,'Sign in first.')
    if a=='logout': return ('session',None)
    if a in production.ACTIONS: return production.action(c,u,csrf,a,f)
    if a in security.ACTIONS: return security.action(c,u,csrf,a,f)
    role=u['role']; aid=u['id']; own=owner(c,role,aid)
    if a=='select-profile':
        pid=number(f,'id'); check(any(r['id']==pid for r in profiles(c,role,aid)),'Profile not accessible.'); c.execute('UPDATE account SET selected=? WHERE id=?',(pid,aid))
    elif a=='add-profile':
        name=text(f,'name'); age=choice(f,'age',AGES)
        if role=='parent': pid=c.execute('INSERT INTO player(parent_id,alias,age,pos) VALUES(?,?,?,?)',(aid,name,age,choice(f,'pos',POSITIONS[:-1]))).lastrowid
        else:
            tier=number(f,'level'); check(0<=tier<=4,'Invalid level.'); pid=c.execute('INSERT INTO team(manager_id,name,age,level) VALUES(?,?,?,?)',(aid,name,age,tier)).lastrowid
        c.execute('UPDATE account SET selected=? WHERE id=?',(pid,aid))
    elif a=='player':
        check(role=='parent','Parent account required.'); alias=text(f,'alias'); age=choice(f,'age',AGES); pos=choice(f,'pos',POSITIONS[:-1]);
        if own:
            check(not own['rated'] or age==own['age'],'Ask the operator to change the verified age group.')
            c.execute('UPDATE player SET alias=?,age=?,pos=? WHERE id=?',(alias,age,pos,own['id']))
        else: c.execute('INSERT INTO player(parent_id,alias,age,pos) VALUES(?,?,?,?)',(aid,alias,age,pos))
    elif a in ('availability','pause'):
        check(role=='parent' and own and own['rated'],'Classified parent profile required.')
        if a=='pause': c.execute('UPDATE player SET active=0 WHERE id=?',(own['id'],))
        else:
            day=valid_date(f); area=choice(f,'area',AREAS); start=valid_time(f,'start'); end=valid_time(f,'end'); check(start<end and not booking(c,own['id'],day),'Invalid time window or already booked.')
            c.execute('UPDATE player SET active=1,day=?,area=?,start=?,end=? WHERE id=?',(day,area,start,end,own['id']))
    elif a=='team':
        check(role=='manager' and (not own or not own['approved']),'Approved teams require operator changes.'); name=text(f,'name'); age=choice(f,'age',AGES); level=number(f,'level'); check(0<=level<=4,'Invalid level.')
        if own: c.execute('UPDATE team SET name=?,age=?,level=? WHERE id=?',(name,age,level,own['id']))
        else: c.execute('INSERT INTO team(manager_id,name,age,level) VALUES(?,?,?,?)',(aid,name,age,level))
    elif a=='vacancy':
        check(role=='manager' and own and own['approved'],'Approved team required.'); day=valid_date(f); kickoff=valid_time(f,'kickoff'); area=choice(f,'area',AREAS); pos=choice(f,'pos',POSITIONS); sos=choice(f,'sos',['0','1']); check(f.get('permission')=='1','Host permission must be confirmed.');
        c.execute('INSERT INTO vacancy(team_id,day,kickoff,area,pos,sos) VALUES(?,?,?,?,?,?)',(own['id'],day,kickoff,area,pos,int(sos)))
    elif a in ('invite','request'):
        v=vacancy(c,number(f,'vacancy'))
        if a=='invite':
            check(role=='manager' and v and v['manager_id']==aid,'You do not own this vacancy.'); p=one(c,'SELECT * FROM player WHERE id=?',number(f,'player'))
        else: check(role=='parent','Parent account required.'); p=own
        check(eligible(c,p,v),'Player is not currently eligible for this vacancy.')
        prior=one(c,'SELECT * FROM invitation WHERE player_id=? AND vacancy_id=?',p['id'],v['id']); check(not prior or prior['status'] in ('withdrawn','cancelled','declined'),'An invitation already exists.');
        if prior: c.execute("UPDATE invitation SET sender=?,status='pending' WHERE id=?",(role,prior['id']))
        else: c.execute('INSERT INTO invitation(player_id,vacancy_id,sender) VALUES(?,?,?)',(p['id'],v['id'],role))
        return ('redirect','/inbox')
    elif a in ('accept','decline','cancel','complete','assess'):
        i=invite_data(c,number(f,'id')); check(i and (role=='parent' and i['parent_id']==aid or role=='manager' and i['manager_id']==aid),'Invitation not accessible.')
        if a in ('accept','decline'):
            check(i['status']=='pending' and i['sender']!=role,'Only the recipient can respond to a pending invitation.')
            if a=='accept':
                p=one(c,'SELECT * FROM player WHERE id=?',i['player_id']); v=vacancy(c,i['vacancy_id']); check(eligible(c,p,v),'Eligibility or availability has changed.')
                c.execute("UPDATE invitation SET status='confirmed' WHERE id=?",(i['id'],)); c.execute('UPDATE vacancy SET open=0 WHERE id=?',(i['vacancy_id'],)); c.execute("UPDATE invitation SET status='withdrawn' WHERE vacancy_id=? AND id<>? AND status='pending'",(i['vacancy_id'],i['id'])); c.execute("UPDATE invitation SET status='withdrawn' WHERE player_id=? AND id<>? AND status='pending' AND vacancy_id IN (SELECT id FROM vacancy WHERE day=?)",(i['player_id'],i['id'],i['day']))
            else: c.execute("UPDATE invitation SET status='declined' WHERE id=?",(i['id'],))
        elif a=='cancel':
            check(i['status'] in ('pending','confirmed'),'Cannot cancel this invitation.'); c.execute("UPDATE invitation SET status='cancelled' WHERE id=?",(i['id'],));
            if i['status']=='confirmed' and i['day']>=date.today().isoformat() and not security.suspended(c,i['manager_id']): c.execute('UPDATE vacancy SET open=1 WHERE id=?',(i['vacancy_id'],))
        elif a=='complete':
            check(role=='manager' and i['status']=='confirmed' and i['day']<=date.today().isoformat(),'Cannot complete this appearance yet.'); c.execute("UPDATE invitation SET status='completed' WHERE id=?",(i['id'],))
        else:
            check(role=='manager' and i['status']=='completed','Completed appearance required.'); level=number(f,'level'); check(0<=level<=4,'Invalid level.'); check(not one(c,'SELECT id FROM assessment WHERE player_id=? AND manager_id=? AND cycle=(SELECT cycle FROM player WHERE id=?)',i['player_id'],aid,i['player_id']),'Manager already assessed this player.'); p=one(c,'SELECT * FROM player WHERE id=?',i['player_id']); check(not one(c,'SELECT id FROM assessment WHERE invitation_id=?',i['id']),'Appearance already assessed.'); c.execute('INSERT INTO assessment(player_id,manager_id,invitation_id,level,cycle) VALUES(?,?,?,?,?)',(i['player_id'],aid,i['id'],level,p['cycle'])); reclassify(c,p['id'])
        return ('redirect','/inbox')
    elif a=='guest-stat':
        i=invite_data(c,number(f,'id')); check(role=='manager' and i and i['manager_id']==aid and i['status']=='completed','Completed guest appearance required.')
        g,ass,m=[number(f,k) for k in ('goals','assists','minutes')];check(0<=g<=99 and 0<=ass<=99 and 0<=m<=120,'Invalid statistics.')
        c.execute('INSERT INTO guest_stat VALUES(?,?,?,?) ON CONFLICT(invitation_id) DO UPDATE SET goals=excluded.goals,assists=excluded.assists,minutes=excluded.minutes',(i['id'],g,ass,m));return ('redirect','/development')
    elif a=='safety-report':
        c.execute('INSERT INTO safety_report(account_id,category,detail,created) VALUES(?,?,?,?)',(aid,choice(f,'category',['Safeguarding','Account concern','Harassment','Other']),text(f,'detail',1500),datetime.utcnow().isoformat()));return ('redirect','/safety')
    elif a in refinements.ACTIONS: return refinements.action(c,u,csrf,a,f,own)
    elif a in opportunities.ACTIONS: return opportunities.action(c,u,csrf,a,f,own)
    elif a in community.ACTIONS: return community.action(c,u,csrf,a,f,own)
    elif a in ecosystem.ACTIONS: return ecosystem.action(c,u,csrf,a,f,own)
    elif a in DEV_ACTIONS: return action_development(c,u,csrf,a,f,own)
    elif a in MD_ACTIONS: return action_matchday(c,u,csrf,a,f,own)
    elif a in FIN_ACTIONS: return action_finance(c,u,csrf,a,f,own)
    elif a in COM_ACTIONS: return action_comms(c,u,csrf,a,f,own)
    elif a in HUB_ACTIONS: return action_hub(c,u,csrf,a,f,own)
    elif a in MARKET_ACTIONS: return market_action(c,u,csrf,a,f,own)
    else: raise Invalid('Unknown action.')
    return ('redirect','/')

def new_session(c,aid):
    token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(24); c.execute('INSERT INTO session VALUES(?,?,?,?)',(digest(token),aid,csrf,int(time.time())+86400)); return token,csrf

def app(env,start):
    path=env.get('PATH_INFO','/'); method=env.get('REQUEST_METHOD','GET'); cookie=SimpleCookie(); token=''; headers=[('Content-Type','text/html; charset=utf-8'),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('Referrer-Policy','no-referrer'),('X-Frame-Options','DENY'),('Content-Security-Policy',"default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; script-src 'self'; connect-src 'self'; manifest-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")]
    if SECURE: headers.append(('Strict-Transport-Security','max-age=31536000'))
    headers.append(('Permissions-Policy','camera=(), microphone=(), geolocation=()'))
    def respond(status,body,extra=[]):
        data=body if isinstance(body,bytes) else body.encode(); start(status,headers+extra+[('Content-Length',str(len(data)))]); return [data]
    if method=='GET' and path in ('/manifest.webmanifest','/app-icon-192.png','/app-icon-512.png'):
        headers=[h for h in headers if h[0]!='Content-Type']+[('Content-Type','application/manifest+json' if path.endswith('webmanifest') else 'image/png')]
        return respond('200 OK',interface.manifest() if path.endswith('webmanifest') else (BASE/path[1:]).read_bytes())
    if path=='/healthz' and method=='GET':
        try:
            with sqlite3.connect(DB,timeout=2) as c: c.execute('SELECT id FROM account LIMIT 1').fetchall()
            return respond('200 OK','ok')
        except sqlite3.Error: return respond('503 Service Unavailable','unavailable')
    if path=='/messages.js' and method=='GET':
        headers=[h for h in headers if h[0]!='Content-Type']+[('Content-Type','application/javascript; charset=utf-8')]
        return respond('200 OK',integration.MESSAGE_JS)
    if path=='/stage1-demo.html' and method=='GET':
        # Local-only original prototype, isolated from the authenticated application by a sandbox CSP.
        headers=[x for x in headers if x[0]!='Content-Security-Policy']+[('Content-Security-Policy',"sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'")]
        return respond('200 OK',(BASE/'stage1-demo.html').read_text())
    if method not in ('GET','POST'): return respond('405 Method Not Allowed','Method not allowed')
    try:
        cookie.load(env.get('HTTP_COOKIE','')); token=cookie['playup'].value if 'playup' in cookie else ''
    except Exception: pass
    try:
        with db() as c:
            c.execute('DELETE FROM session WHERE expires<?',(int(time.time()),))
            sess=one(c,'SELECT * FROM session WHERE token=?',digest(token)) if token else None
            if not sess:
                token,csrf=new_session(c,None); u=None
                headers.append(('Set-Cookie',f'playup={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=86400'+('; Secure' if SECURE else '')))
            else:
                csrf=sess['csrf']; u=one(c,'SELECT * FROM account WHERE id=?',sess['account_id']) if sess['account_id'] else None
            if u and security.suspended(c,u['id']):
                c.execute('DELETE FROM session WHERE account_id=?',(u['id'],)); return respond('403 Forbidden','Account unavailable.')
            if method=='POST':
                try: size=int(env.get('CONTENT_LENGTH') or 0)
                except ValueError: size=-1
                ct=env.get('CONTENT_TYPE','')
                if path in ('/ref-badge','/ref-photo') and ct.startswith('multipart/form-data'):
                    from email.parser import BytesParser
                    from email.policy import default
                    check(0<size<=2*1024*1024+8192 and '\r' not in ct and '\n' not in ct,'Invalid upload size.')
                    msg=BytesParser(policy=default).parsebytes(b'Content-Type: '+ct.encode()+b'\r\n\r\n'+env['wsgi.input'].read(size));check(msg.is_multipart(),'Invalid upload.');f={}
                    for part in msg.iter_parts():
                        k=part.get_param('name',header='content-disposition');check(k in ('csrf','id','image') and k not in f and not part.is_multipart(),'Invalid upload field.');raw=part.get_payload(decode=True);f[k]=raw if k=='image' else raw.decode('utf-8')
                else:
                    check(0<=size<=16384,'Invalid request size.');check(ct.startswith('application/x-www-form-urlencoded'),'Invalid form.')
                    f={k:v[0] for k,v in parse_qs(env['wsgi.input'].read(size).decode(),keep_blank_values=True,max_num_fields=30).items()}
                check(isinstance(f.get('csrf'),str) and f['csrf'].isascii() and hmac.compare_digest(f['csrf'],csrf),'Session expired; refresh and retry.')
                allowed=True
                if path.strip('/') in security.THROTTLED:
                    allowed=security.throttle(c,path.strip('/'),env.get('REMOTE_ADDR','unknown'),f,u['id'] if u else None)
                    c.commit(); c.execute('BEGIN IMMEDIATE')
                if not allowed: return respond('429 Too Many Requests','Too many attempts. Try again later.', [('Retry-After','900')])
                kind,target=action(c,u,csrf,path.strip('/'),f)
                if kind=='html': return respond('200 OK',target)
                if kind=='session':
                    c.execute('DELETE FROM session WHERE token=?',(digest(token),)); token,_=new_session(c,target); headers=[x for x in headers if x[0]!='Set-Cookie']; headers.append(('Set-Cookie',f'playup={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=86400'+('; Secure' if SECURE else ''))); target='/'
                return respond('303 See Other','Redirecting',[('Location',target)])
            if path.startswith('/club-site/'):
                body=opportunities.get_site(c,path[len('/club-site/'):]);return respond('200 OK' if body else '404 Not Found',body or 'Website not published.', [('X-Robots-Tag','noindex, nofollow')])
            if not u: return respond('200 OK',auth(csrf))
            if path=='/club-preview':
                body=opportunities.get_site(c,parse_qs(env.get('QUERY_STRING','')).get('slug',[''])[0],u,True);return respond('200 OK' if body else '404 Not Found',body or 'Website not accessible.')
            if path=='/club-sites': return respond('200 OK',opportunities.sites_page(c,u,csrf))
            if path=='/opportunities': return respond('200 OK',opportunities.opportunities_page(c,u,csrf,{k:v[0] for k,v in parse_qs(env.get('QUERY_STRING','')).items()}))
            if path=='/menu': return respond('200 OK',page('Explore PlayUp','<p>Choose a tool from the navigation menu.</p>',csrf,u))
            if path=='/': return respond('200 OK',dashboard(c,u,csrf))
            if path=='/account-security': return respond('200 OK',security.panel(c,u,csrf))
            if path=='/account-export.json':
                headers=[h for h in headers if h[0]!='Content-Type']+[('Content-Type','application/json; charset=utf-8'),('Content-Disposition','attachment; filename=playup-account.json')]
                return respond('200 OK',security.export(c,u))
            if path=='/safety':
                b=card('Report a concern','<p>Private local test report to the operator. Not monitored in this prototype. For immediate danger contact emergency services; for safeguarding contact your club welfare officer. Do not enter real child information here.</p>'+form(csrf,'safety-report',label('Category',sel('category',opts(['Safeguarding','Account concern','Harassment','Other'])))+label('Details','<textarea name="detail" maxlength="1500" required></textarea>'),'Submit private report'))
                b+=card('Your reports',''.join('<p>Report '+str(r['id'])+' · '+e(r['category'])+' · '+e(r['status'])+'</p>' for r in allr(c,'SELECT * FROM safety_report WHERE account_id=? ORDER BY id DESC',u['id'])))
                return respond('200 OK',page('Safety centre',b+security.reporting_panel(c,u,csrf),csrf,u))
            if path=='/calendar': return respond('200 OK',calendar_page(c,u,csrf))
            if path=='/development': return respond('200 OK',development_page(c,u,csrf))
            if path=='/training': return respond('200 OK',training_page(c,u,csrf))
            if path=='/development-print': return respond('200 OK',print_page(c,u,env.get('QUERY_STRING','')))
            if path=='/matchday': return respond('200 OK',matchday_page(c,u,csrf))
            if path in ('/ref-media','/ref-finance.csv','/ref-graphic'):
                q={k:v[0] for k,v in parse_qs(env.get('QUERY_STRING','')).items()}
                if path=='/ref-finance.csv': data=refinements.finance_csv(c,u);typ='text/csv; charset=utf-8';extra=[('Content-Disposition','attachment; filename=playup-ledger.csv')]
                elif path=='/ref-media': data=refinements.media(c,u,choice(q,'kind',['badge','photo']),number(q,'id'));typ='image/png';extra=[]
                else: data=refinements.extra_graphic(c,u,q);typ='image/png';extra=[('Content-Disposition','attachment; filename=playup-graphic.png')]
                headers=[h for h in headers if h[0]!='Content-Type']+[('Content-Type',typ)];return respond('200 OK',data,extra)
            if path=='/matchgraphic':
                query=env.get('QUERY_STRING','');
                if parse_qs(query).get('file')==['png']:
                    png=refinements.overlay_badge(c,u,graphic_png(c,u,query));headers=[h for h in headers if h[0]!='Content-Type']+[('Content-Type','image/png'),('Content-Disposition','attachment; filename=playup-graphic.png')]
                    return respond('200 OK',png)
                svg=graphic(c,u,query); headers=[h for h in headers if h[0]!='Content-Type']+[('Content-Type','image/svg+xml'),('Content-Disposition','attachment; filename=playup-graphic.svg')]
                return respond('200 OK',svg)
            if path=='/community': return respond('200 OK',community.community_page(c,u,csrf,{k:v[0] for k,v in parse_qs(env.get('QUERY_STRING','')).items()}))
            if path=='/ecosystem': return respond('200 OK',ecosystem.ecosystem_page(c,u,csrf,{k:v[0] for k,v in parse_qs(env.get('QUERY_STRING','')).items()}))
            if path=='/finance': return respond('200 OK',finance_page(c,u,csrf))
            if path=='/clubs': return respond('200 OK',clubs_page(c,u,csrf))
            if path=='/messages': return respond('200 OK',message_page(c,u,csrf))
            if path=='/teamhub': return respond('200 OK',hub_page(c,u,csrf))
            if path=='/inbox': return respond('200 OK',inbox(c,u,csrf))
            if path in ('/transfer','/friendlies'): return respond('200 OK',market_page(c,u,csrf,path))
            return respond('404 Not Found',page('Page not found','<a href="/">Return home</a>',csrf,u))
    except (Invalid,ValueError) as ex:
        # A rejected action rolls back its transaction. No sensitive exception internals are exposed.
        return respond('400 Bad Request',page('Action not completed',f'<p class="note warn">{e(str(ex) if isinstance(ex,Invalid) else "Invalid form.")}</p><a href="/">Return home</a>'))
    except sqlite3.Error:
        return respond('503 Service Unavailable',page('Please retry','<p>The test database could not complete this request.</p><a href="/">Return home</a>'))

def operator(args):
    with db() as c:
        cmd=args[0]
        if cmd in production.COMMANDS: production.operator(c,args);return
        if cmd in security.COMMANDS: security.operator(c,args);return
        if cmd=='approve-opportunity':
            opportunities.operator(c,args);return
        if cmd=='safety-list':
            for r in allr(c,'SELECT id,category,detail,created,status FROM safety_report ORDER BY id DESC'): print(dict(r))
            return
        if cmd=='safety-close':
            rid=int(args[1]);check(one(c,'SELECT id FROM safety_report WHERE id=?',rid),'Report not found.');c.execute("UPDATE safety_report SET status='closed' WHERE id=?",(rid,));print('Report closed:',rid);return
        email=args[1].lower(); u=one(c,'SELECT * FROM account WHERE email=?',email); check(u,'Account not found.'); obj=owner(c,u['role'],u['id']);
        if len(args)>3: obj=next((r for r in profiles(c,u['role'],u['id']) if r['id']==int(args[3])),None)
        check(obj,'Profile not created.')
        if cmd=='approve-team':
            check(u['role']=='manager','Manager required.'); tier=int(args[2]); check(0<=tier<=4,'Tier must be 0–4.'); c.execute('UPDATE team SET approved=1,level=? WHERE id=?',(tier,obj['id']))
        elif cmd=='classify-player':
            check(u['role']=='parent','Parent required.'); tier=int(args[2]); check(0<=tier<=4,'Tier must be 0–4.'); check(not obj['rated'],'Already classified; use review-player after evidence.'); c.execute('UPDATE player SET rated=1,level=? WHERE id=?',(tier,obj['id']))
        elif cmd=='review-player':
            check(u['role']=='parent' and obj['rated'],'Classified parent required.'); tier=int(args[2]); check(0<=tier<=4,'Tier must be 0–4.'); n=one(c,'SELECT count(*) n FROM assessment WHERE player_id=? AND level=? AND cycle=?',obj['id'],tier,obj['cycle'])['n']; check(n>=6,'Six distinct manager assessments required.'); c.execute('INSERT INTO rating_history(player_id,old_level,new_level,cycle) VALUES(?,?,?,?)',(obj['id'],obj['level'],tier,obj['cycle'])); c.execute('UPDATE player SET level=?,cycle=cycle+1 WHERE id=?',(tier,obj['id']))
        else: raise Invalid('Unknown operator command.')
    print('Operator change recorded:',cmd,email)
import teamhub
teamhub.bind(globals())
from teamhub import init_hub, action_hub, hub_page, ACTIONS as HUB_ACTIONS
import integration
import comms
comms.bind(globals())
from comms import init_comms, action_comms, calendar_page, message_page, ACTIONS as COM_ACTIONS
import finance
finance.bind(globals())
from finance import init_finance, action_finance, finance_page, clubs_page, ACTIONS as FIN_ACTIONS
import matchday
matchday.bind(globals())
from matchday import init_matchday, action_matchday, matchday_page, graphic, graphic_png, ACTIONS as MD_ACTIONS
import development
development.bind(globals())
from development import init_development, action_development, development_page, training_page, print_page, ACTIONS as DEV_ACTIONS
import market
market.bind(globals())
from market import market_action, market_page, MARKET_ACTIONS
import ecosystem
ecosystem.bind(globals())
import community
community.bind(globals())
import opportunities
opportunities.bind(globals())
import refinements
refinements.bind(globals())
import security
security.bind(globals())
import production
production.bind(globals())
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='backup':
        try: security.backup(DB,sys.argv[2])
        except (Invalid,ValueError,IndexError,OSError,sqlite3.Error) as ex: sys.exit(str(ex))
        sys.exit(0)
    init()
    if len(sys.argv)>1:
        try: operator(sys.argv[1:])
        except (Invalid,ValueError,IndexError) as ex: sys.exit(str(ex))
    else:
        if not CODE: sys.exit('Set PLAYUP_TEST_CODE before starting. Private fictional-data tests only.')
        host=os.environ.get('PLAYUP_HOST','127.0.0.1'); port=int(os.environ.get('PORT','8000'))
        print(f'PlayUp private test: http://{host}:{port}',flush=True)
        with make_server(host,port,app) as httpd: httpd.serve_forever()
