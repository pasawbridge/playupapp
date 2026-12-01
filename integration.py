"""Stage 4.1 integration improvements. All access scoped to authenticated adults."""
from datetime import date

def marketplace_entries(c, *, team=None, parent=None, linked=False):
    rows=[]
    def add(r,title,kind):
        rows.append(dict(day=r['day'],time=r['kickoff'],title=title,kind=kind,venue=r['area'],status=r['status'],id=None))
    if team is not None:
        for r in c.execute("SELECT q.status,f.*,h.name host,r.name guest FROM friendly_request q JOIN friendly f ON f.id=q.friendly_id JOIN team h ON h.id=f.team_id JOIN team r ON r.id=q.team_id WHERE q.status='accepted' AND (f.team_id=? OR q.team_id=?)",(team,team)):
            add(r,r['host']+' v '+r['guest'],'Booked friendly')
    if linked:return rows
    scope='v.team_id=?' if team is not None else 'p.parent_id=?'
    for r in c.execute(f"SELECT v.day,v.kickoff,v.area,i.status,p.alias,t.name FROM invitation i JOIN vacancy v ON v.id=i.vacancy_id JOIN team t ON t.id=v.team_id JOIN player p ON p.id=i.player_id WHERE i.status IN ('confirmed','completed') AND {scope}",(team if team is not None else parent,)):
        add(r,'Guest appearance: '+r['alias']+' · '+r['name'],'Guest booking')
    scope='q.team_id=?' if team is not None else 'p.parent_id=?'
    for r in c.execute(f"SELECT q.*,p.alias,t.name FROM trial q JOIN player p ON p.id=q.player_id JOIN team t ON t.id=q.team_id WHERE q.status='accepted' AND {scope}",(team if team is not None else parent,)):
        add(r,'Training trial: '+r['alias']+' · '+r['name'],'Trial booking')
    return rows

def team_conflict(c,tid,day,kickoff):
    """Known training/tournament intervals and scheduled fixture kickoffs; not travel estimates."""
    return any(c.execute(q,args).fetchone() for q,args in [
        ("SELECT 1 FROM hub_fixture f JOIN hub_season s ON s.id=f.season_id WHERE s.team_id=? AND f.day=? AND f.kickoff=? AND f.status='scheduled'",(tid,day,kickoff)),
        ("SELECT 1 FROM com_event WHERE team_id=? AND day=? AND status='scheduled' AND start<=? AND end>?",(tid,day,kickoff,kickoff)),
        ("SELECT 1 FROM eco_game g JOIN eco_tournament t ON t.id=g.tournament WHERE (g.home=? OR g.away=?) AND t.day=? AND g.home_score IS NULL AND g.kickoff<=? AND time(g.kickoff,'+'||t.duration||' minutes')>time(?)",(tid,tid,day,kickoff,kickoff))])

def player_conflict(c,pid,day,kickoff,*,ignore_trial=0):
    # No invented match/trial duration. Known training intervals and identical start times only.
    if any(team_conflict(c,r['team_id'],day,kickoff) for r in c.execute('SELECT team_id FROM com_link WHERE player_id=? AND active=1',(pid,))): return True
    return any(c.execute(q,args).fetchone() for q,args in [
      ("SELECT 1 FROM trial WHERE player_id=? AND day=? AND kickoff=? AND status='accepted' AND id<>?",(pid,day,kickoff,ignore_trial)),
      ("SELECT 1 FROM invitation i JOIN vacancy v ON v.id=i.vacancy_id WHERE i.player_id=? AND v.day=? AND v.kickoff=? AND i.status IN ('confirmed','completed')",(pid,day,kickoff)),
      ("SELECT 1 FROM com_link l JOIN hub_season s ON s.team_id=l.team_id JOIN hub_fixture f ON f.season_id=s.id WHERE l.active=1 AND l.player_id=? AND f.day=? AND f.kickoff=? AND f.status='scheduled'",(pid,day,kickoff)),
      ("SELECT 1 FROM com_link l JOIN com_event e ON e.team_id=l.team_id WHERE l.active=1 AND l.player_id=? AND e.day=? AND e.status='scheduled' AND e.start<=? AND e.end>?",(pid,day,kickoff,kickoff)),
      ("SELECT 1 FROM com_link l JOIN friendly_request q ON q.team_id=l.team_id OR q.friendly_id IN (SELECT id FROM friendly WHERE team_id=l.team_id) JOIN friendly f ON f.id=q.friendly_id WHERE l.active=1 AND l.player_id=? AND q.status='accepted' AND f.day=? AND f.kickoff=?",(pid,day,kickoff))])

def init(c):
    c.executescript('''CREATE TABLE IF NOT EXISTS guest_stat(invitation_id INTEGER PRIMARY KEY REFERENCES invitation(id),goals INTEGER NOT NULL CHECK(goals BETWEEN 0 AND 99),assists INTEGER NOT NULL CHECK(assists BETWEEN 0 AND 99),minutes INTEGER NOT NULL CHECK(minutes BETWEEN 0 AND 120));
    CREATE TABLE IF NOT EXISTS safety_report(id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES account(id),category TEXT NOT NULL,detail TEXT NOT NULL,created TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'open');''')

# Same-origin polling; never replace forms or drafts. Text-only feed is parsed and reinserted as text.
MESSAGE_JS=r'''(()=>{let busy=false;async function poll(){if(busy||document.hidden)return;busy=true;try{const r=await fetch('/messages',{credentials:'same-origin',cache:'no-store'});if(!r.ok)return;const doc=new DOMParser().parseFromString(await r.text(),'text/html');const fresh=new Map([...doc.querySelectorAll('[data-feed]')].map(n=>[n.dataset.feed,n]));let reload=false;for(const node of document.querySelectorAll('[data-feed]')){const next=fresh.get(node.dataset.feed);if(!next){node.textContent='Access changed. Refresh this page.';reload=true;continue;}if(node.innerHTML!==next.innerHTML){node.replaceChildren(...[...next.children].map(p=>{let n=document.createElement('p');n.textContent=p.innerText||p.textContent;return n;}));}}if(reload){for(const f of document.querySelectorAll('main form')){f.querySelectorAll('input,textarea,button,select').forEach(n=>n.disabled=true);}}}catch(e){}finally{busy=false;}}setInterval(poll,8000);})();'''
