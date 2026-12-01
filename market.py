"""Private test recruitment and friendly workflows; no direct child communications."""
from datetime import date
from integration import player_conflict, team_conflict
MARKET_ACTIONS={'recruit-player','recruit-team','trial-send','trial-answer','friendly-post','friendly-send','friendly-answer'}
def bind(ns):
    for k in ('one','allr','check','text','choice','number','valid_date','valid_time','owner','effective','card','form','label','sel','opts','inp','hidden','pill','page','e','AREAS','POSITIONS','LEVELS'): globals()[k]=ns[k]
FORMATS=['5v5','7v7','9v9','11v11']
def schedule(): return label('Date',inp('day',date.today().isoformat(),'date'))+label('Time',inp('kickoff','10:00','time'))
def match(p,t,rp,rt): return p and t and p['rated'] and t['approved'] and rp and rt and rp['active'] and rt['active'] and p['age']==t['age'] and rp['area']==rt['area'] and (rt['pos']=='Any' or rt['pos']==p['pos'])
def market_page(c,u,csrf,path):
    role=u['role']; aid=u['id']; own=owner(c,role,aid); parent=role=='parent'; body='<p class="muted">Private adult accounts · fictional records only. Refresh to see new requests.</p>'
    if path=='/transfer':
        if own and (own['rated'] if parent else own['approved']):
            tab='recruitment' if parent else 'recruitment_team'; key='player_id' if parent else 'team_id'; r=one(c,f'SELECT * FROM {tab} WHERE {key}=?',own['id']); fields=label('Area',sel('area',opts(AREAS),r['area'] if r else 'Liverpool'))+label('Listing status',sel('active',[('1','Open'),('0','Paused')],str(r['active']) if r else '0'))
            if not parent: fields+=label('Position needed',sel('pos',opts(POSITIONS),r['pos'] if r else 'Any'))
            body+=card('Recruitment preferences',form(csrf,'recruit-player' if parent else 'recruit-team',fields,'Save listing'))
            if r and r['active']:
                if parent:
                    for t in allr(c,'SELECT * FROM team WHERE approved=1 AND age=?',own['age']):
                        rt=one(c,'SELECT * FROM recruitment_team WHERE team_id=?',t['id'])
                        if match(own,t,r,rt): body+=card(t['name'],pill(LEVELS[t['level']])+form(csrf,'trial-send',hidden('team',t['id'])+schedule(),'Request training trial'))
                else:
                    for p in allr(c,'SELECT * FROM player WHERE rated=1 AND age=?',own['age']):
                        rp=one(c,'SELECT * FROM recruitment WHERE player_id=?',p['id'])
                        if match(p,own,rp,r): body+=card(p['alias'],pill(LEVELS[effective(c,p)])+e(p['pos'])+form(csrf,'trial-send',hidden('player',p['id'])+schedule(),'Invite to training'))
        for x in allr(c,'SELECT q.*,p.alias,t.name FROM trial q JOIN player p ON p.id=q.player_id JOIN team t ON t.id=q.team_id WHERE '+('p.parent_id=?' if parent else 't.manager_id=?')+' ORDER BY q.id DESC',aid):
            inner=pill(x['status'])+f'<p>{e(x["alias"])} · {e(x["name"])} · {e(x["day"])} {e(x["kickoff"])} · {e(x["area"])}</p>'
            if x['status']=='pending':
                choices=[('cancelled','Withdraw')] if x['sender']==role else [('accepted','Accept trial'),('declined','Decline')]
                inner+=''.join(form(csrf,'trial-answer',hidden('id',x['id'])+hidden('answer',a),b) for a,b in choices)
            if x['status']=='accepted' and x['day']>=date.today().isoformat(): inner+=form(csrf,'trial-answer',hidden('id',x['id'])+hidden('answer','cancelled'),'Cancel accepted trial')
            body+=card('Training trial',inner)
        return page('Transfer market',body,csrf,u)
    if parent:return page('Friendly finder',body+'<p>Available to approved managers.</p>',csrf,u)
    if own and own['approved']:
        fields=schedule()+label('Area',sel('area',opts(AREAS)))+label('Format',sel('format',opts(FORMATS),'7v7'))
        body+=card('Advertise friendly',form(csrf,'friendly-post',fields,'Publish friendly'))
        for x in allr(c,'SELECT f.*,t.name,t.age,t.level,t.manager_id FROM friendly f JOIN team t ON t.id=f.team_id WHERE f.open=1 AND f.day>=? AND t.approved=1 AND t.age=? AND t.level=? AND t.manager_id<>?',date.today().isoformat(),own['age'],own['level'],aid):
            body+=card(x['name'],f'<p>{e(x["day"])} · {e(x["kickoff"])} · {e(x["area"])} · {e(x["format"])}</p>'+form(csrf,'friendly-send',hidden('id',x['id']),'Request friendly'))
    for x in allr(c,'SELECT q.*,f.day,f.kickoff,f.area,f.format,h.name host,r.name guest,h.manager_id host_id,r.manager_id guest_id FROM friendly_request q JOIN friendly f ON f.id=q.friendly_id JOIN team h ON h.id=f.team_id JOIN team r ON r.id=q.team_id WHERE h.manager_id=? OR r.manager_id=? ORDER BY q.id DESC',aid,aid):
        inner=pill(x['status'])+f'<p>{e(x["host"])} v {e(x["guest"])} · {e(x["day"])} {e(x["kickoff"])}</p>'
        if x['status']=='pending': inner+=''.join(form(csrf,'friendly-answer',hidden('id',x['id'])+hidden('answer',a),b) for a,b in ([('accepted','Accept friendly'),('declined','Decline')] if x['host_id']==aid else [('cancelled','Withdraw')]))
        if x['status']=='accepted' and x['day']>=date.today().isoformat(): inner+=form(csrf,'friendly-answer',hidden('id',x['id'])+hidden('answer','cancelled'),'Cancel accepted friendly')
        body+=card('Friendly request',inner)
    return page('Friendly finder',body,csrf,u)
def team_booked(c,tid,day): return one(c,"SELECT q.id FROM friendly_request q JOIN friendly f ON f.id=q.friendly_id WHERE q.status='accepted' AND f.day=? AND (q.team_id=? OR f.team_id=?)",day,tid,tid)
def market_action(c,u,csrf,a,f,own):
    role=u['role']; aid=u['id']; parent=role=='parent'; target='/transfer' if a.startswith(('recruit','trial')) else '/friendlies'
    if a in ('recruit-player','recruit-team'):
        check(own and (parent and a=='recruit-player' and own['rated'] or not parent and a=='recruit-team' and own['approved']),'Verified profile required.')
        area=choice(f,'area',AREAS); active=int(choice(f,'active',['0','1']))
        if parent: c.execute('INSERT INTO recruitment VALUES(?,?,?) ON CONFLICT(player_id) DO UPDATE SET area=excluded.area,active=excluded.active',(own['id'],area,active))
        else: c.execute('INSERT INTO recruitment_team VALUES(?,?,?,?) ON CONFLICT(team_id) DO UPDATE SET area=excluded.area,pos=excluded.pos,active=excluded.active',(own['id'],area,choice(f,'pos',POSITIONS),active))
    elif a=='trial-send':
        check(own,'Profile required.'); p=own if parent else one(c,'SELECT * FROM player WHERE id=?',number(f,'player')); t=one(c,'SELECT * FROM team WHERE id=?',number(f,'team')) if parent else own
        check(p and t,'Profile missing.'); rp=one(c,'SELECT * FROM recruitment WHERE player_id=?',p['id']); rt=one(c,'SELECT * FROM recruitment_team WHERE team_id=?',t['id']); check(match(p,t,rp,rt),'Recruitment preferences do not match.'); day=valid_date(f); kickoff=valid_time(f,'kickoff'); check(not one(c,"SELECT id FROM trial WHERE player_id=? AND team_id=? AND day=? AND status IN ('pending','accepted')",p['id'],t['id'],day),'Trial already exists.'); c.execute('INSERT INTO trial(player_id,team_id,sender,day,kickoff,area) VALUES(?,?,?,?,?,?)',(p['id'],t['id'],role,day,kickoff,rp['area']))
    elif a=='trial-answer':
        x=one(c,'SELECT q.*,p.parent_id,t.manager_id FROM trial q JOIN player p ON p.id=q.player_id JOIN team t ON t.id=q.team_id WHERE q.id=?',number(f,'id')); check(x and (x['parent_id']==aid if parent else x['manager_id']==aid) and x['status'] in ('pending','accepted'),'Trial not accessible.'); ans=choice(f,'answer',['accepted','declined','cancelled']);
        if x['status']=='accepted': check(ans=='cancelled' and x['day']>=date.today().isoformat(),'Only future or same-day accepted trials may be cancelled.')
        else: check((x['sender']==role)==(ans=='cancelled'),'Only recipient can respond.');
        if ans=='accepted':
            p=one(c,'SELECT * FROM player WHERE id=?',x['player_id']); t=one(c,'SELECT * FROM team WHERE id=?',x['team_id']); rp=one(c,'SELECT * FROM recruitment WHERE player_id=?',p['id']); rt=one(c,'SELECT * FROM recruitment_team WHERE team_id=?',t['id']); check(match(p,t,rp,rt) and rp['area']==x['area'] and x['day']>=date.today().isoformat(),'Recruitment listing or date changed.'); check(not player_conflict(c,p['id'],x['day'],x['kickoff'],ignore_trial=x['id']),'Player has a conflicting booking.')
        c.execute('UPDATE trial SET status=? WHERE id=?',(ans,x['id']))
    elif a=='friendly-post':
        check(not parent and own and own['approved'],'Approved manager required.'); day=valid_date(f); check(not team_booked(c,own['id'],day),'Team already booked.'); c.execute('INSERT INTO friendly(team_id,day,kickoff,area,format) VALUES(?,?,?,?,?)',(own['id'],day,valid_time(f,'kickoff'),choice(f,'area',AREAS),choice(f,'format',FORMATS)))
    elif a=='friendly-send':
        check(not parent and own and own['approved'],'Approved manager required.'); x=one(c,'SELECT f.*,t.manager_id,t.age,t.level,t.approved FROM friendly f JOIN team t ON t.id=f.team_id WHERE f.id=?',number(f,'id')); check(x and x['open'] and x['approved'] and x['manager_id']!=aid and x['age']==own['age'] and x['level']==own['level'] and x['day']>=date.today().isoformat() and not team_booked(c,own['id'],x['day']),'Friendly not eligible.'); prior=one(c,'SELECT * FROM friendly_request WHERE friendly_id=? AND team_id=?',x['id'],own['id']); check(not prior or prior['status'] in ('cancelled','withdrawn'),'Request already exists.'); c.execute("INSERT INTO friendly_request(friendly_id,team_id) VALUES(?,?) ON CONFLICT(friendly_id,team_id) DO UPDATE SET status='pending'",(x['id'],own['id']))
    elif a=='friendly-answer':
        check(not parent,'Manager required.'); x=one(c,'SELECT q.*,f.team_id host,f.day,f.kickoff,f.open,h.manager_id host_id,r.manager_id guest_id,h.age ha,r.age ra,h.level hl,r.level rl,h.approved hp,r.approved rp FROM friendly_request q JOIN friendly f ON f.id=q.friendly_id JOIN team h ON h.id=f.team_id JOIN team r ON r.id=q.team_id WHERE q.id=?',number(f,'id')); check(x and x['status'] in ('pending','accepted') and aid in (x['host_id'],x['guest_id']),'Request not accessible.'); ans=choice(f,'answer',['accepted','declined','cancelled']);
        if x['status']=='accepted':
            check(ans=='cancelled' and x['day']>=date.today().isoformat(),'Only future or same-day accepted friendlies may be cancelled.'); 
            from security import suspended
            if not suspended(c,x['host_id']):c.execute('UPDATE friendly SET open=1 WHERE id=?',(x['friendly_id'],))
        else: check((aid==x['guest_id'])==(ans=='cancelled'),'Only host can respond.');
        if ans=='accepted':
            check(x['open'] and x['hp'] and x['rp'] and x['ha']==x['ra'] and x['hl']==x['rl'] and x['day']>=date.today().isoformat() and not team_booked(c,x['host'],x['day']) and not team_booked(c,x['team_id'],x['day']),'Friendly no longer eligible.'); check(not team_conflict(c,x['host'],x['day'],x['kickoff']) and not team_conflict(c,x['team_id'],x['day'],x['kickoff']),'Team has a conflicting fixture or training session.'); c.execute('UPDATE friendly SET open=0 WHERE id=?',(x['friendly_id'],)); c.execute("UPDATE friendly_request SET status='withdrawn' WHERE friendly_id=? AND id<>? AND status='pending'",(x['friendly_id'],x['id']))
        c.execute('UPDATE friendly_request SET status=? WHERE id=?',(ans,x['id']))
    return ('redirect',target)
