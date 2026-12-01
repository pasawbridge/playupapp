"""Stage 6B: local account controls, verification workflow and operator tools.
No third-party identity verification, automatic erasure or production compliance claim.
"""
import hashlib, hmac, json, os, sqlite3, time, re
from pathlib import Path
from datetime import datetime, timezone
THROTTLED={'sec-reset-password','sec-mfa-start','sec-mfa-enable','sec-mfa-disable','sec-sessions','login','register','sec-password','sec-verify','sec-delete-request','sec-report-message','safety-report','com-join'}
ACTIONS={'sec-password','sec-sessions','sec-verify','sec-delete-request','sec-delete-cancel','sec-report-message'}
def bind(ns):
 globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','text','number','choice','e','sel','opts','label','inp','form','hidden','card','pill','page','pw_hash','verify','owner'}})
def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def init(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS sec_account(account_id INTEGER PRIMARY KEY REFERENCES account(id), suspended INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS sec_attempt(bucket TEXT NOT NULL, at INTEGER NOT NULL);
 CREATE INDEX IF NOT EXISTS sec_attempt_bucket ON sec_attempt(bucket,at);
 CREATE TABLE IF NOT EXISTS sec_audit(id INTEGER PRIMARY KEY,account_id INTEGER REFERENCES account(id),event TEXT NOT NULL,at TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS sec_verification(id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES account(id),kind TEXT NOT NULL,object_id INTEGER NOT NULL,reference TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',created TEXT NOT NULL,reviewed TEXT);
 CREATE UNIQUE INDEX IF NOT EXISTS sec_verify_pending ON sec_verification(account_id,kind,object_id) WHERE state='pending';
 CREATE TABLE IF NOT EXISTS sec_erasure(account_id INTEGER PRIMARY KEY REFERENCES account(id),state TEXT NOT NULL,created TEXT NOT NULL,reviewed TEXT);
 CREATE TABLE IF NOT EXISTS sec_message_report(report_id INTEGER PRIMARY KEY REFERENCES safety_report(id),source TEXT NOT NULL,message_id INTEGER NOT NULL);
 ''')
def audit(c,aid,event):c.execute('INSERT INTO sec_audit(account_id,event,at) VALUES(?,?,?)',(aid,event,now()))
def suspended(c,aid):return bool(one(c,'SELECT 1 FROM sec_account WHERE account_id=? AND suspended=1',aid))
def throttle(c, action, ip, fields, aid=None):
 # Count before action in a separately committed transaction, including rejected passwords.
 # Only the socket peer address is used; do not trust forwarded headers.
 if action not in THROTTLED:return True
 t=int(time.time());c.execute('DELETE FROM sec_attempt WHERE at<?',(t-900,))
 keys=[(action+':ip:'+str(ip),160)]
 if action in ('login','register'):keys.append((action+':email:'+str(fields.get('email','')).strip().lower()[:120],8))
 if aid is not None:keys.append((action+':account:'+str(aid),10))
 keys=[(hashlib.sha256(k.encode()).hexdigest(),n) for k,n in keys]
 if any(one(c,'SELECT count(*) n FROM sec_attempt WHERE bucket=? AND at>=?',k,t-900)['n']>=n for k,n in keys):return False
 c.executemany('INSERT INTO sec_attempt VALUES(?,?)',[(k,t) for k,n in keys]);return True
def message_rows(c,u,kind):
 aid=u['id']
 if kind=='team':
  return allr(c,"""SELECT DISTINCT m.id,m.created,m.sender FROM com_message m JOIN com_link l ON (l.id=m.link_id OR (m.link_id IS NULL AND l.team_id=m.team_id)) JOIN player p ON p.id=l.player_id JOIN team t ON t.id=l.team_id WHERE l.active=1 AND t.approved=1 AND (p.parent_id=? OR t.manager_id=?) AND m.sender<>? ORDER BY m.id DESC LIMIT 100""",aid,aid,aid)
 return allr(c,"""SELECT m.id,m.created,m.sender FROM ref_thread m JOIN community_request r ON r.id=m.request_id JOIN community_listing l ON l.id=r.listing_id WHERE (r.requester=? OR l.owner_id=?) AND m.sender<>? ORDER BY m.id DESC LIMIT 100""",aid,aid,aid)
def scopes(c,u):
 aid=u['id']; result=[('adult:0','Adult account / identity')]
 if u['role']=='parent':result += [(f'parent:{r["id"]}', 'Parent authority · '+r['alias']) for r in allr(c,'SELECT id,alias FROM player WHERE parent_id=?',aid)]
 else:
  result += [(f'team:{r["id"]}','Manager / team · '+r['name']) for r in allr(c,'SELECT id,name FROM team WHERE manager_id=?',aid)]
  result += [(f'club:{r["id"]}','Club officer · '+r['name']) for r in allr(c,'SELECT id,name FROM club WHERE owner_id=?',aid)]
  result += [('provider:0','Referee / coach / venue / business provider')]
 return result
def action(c,u,csrf,a,f):
 aid=u['id']
 if a in ('sec-password','sec-sessions','sec-delete-request'):
  import production
  check(production.consume_factor(c,aid,f.get('factor','')),'Valid second factor required.')
 if a=='sec-password':
  old=f.get('current','');new=f.get('new','');check(12<=len(old)<=128 and verify(old,u['password']),'Incorrect current password.');check(12<=len(new)<=128 and new!=old,'Choose a different password of 12–128 characters.');check(new==f.get('confirm'),'Passwords do not match.');c.execute('UPDATE account SET password=? WHERE id=?',(pw_hash(new),aid));c.execute('DELETE FROM prod_reset WHERE account_id=?',(aid,));c.execute('DELETE FROM session WHERE account_id=?',(aid,));audit(c,aid,'password_changed');return ('session',aid)
 if a=='sec-sessions':
  check(12<=len(f.get('current',''))<=128 and verify(f['current'],u['password']),'Incorrect current password.');c.execute('DELETE FROM session WHERE account_id=?',(aid,));audit(c,aid,'sessions_revoked');return ('session',aid)
 if a=='sec-verify':
  scope=choice(f,'scope',[v for v,_ in scopes(c,u)]);kind,oid=scope.split(':');oid=int(oid);ref=text(f,'reference',80);check(not one(c,"SELECT id FROM sec_verification WHERE account_id=? AND kind=? AND object_id=? AND state='pending'",aid,kind,oid),'Request already pending.');c.execute('INSERT INTO sec_verification(account_id,kind,object_id,reference,created) VALUES(?,?,?,?,?)',(aid,kind,oid,ref,now()));audit(c,aid,'verification_requested')
 elif a=='sec-delete-request':
  check(12<=len(f.get('current',''))<=128 and verify(f['current'],u['password']),'Incorrect current password.');check(f.get('confirm')=='1','Confirm the request.');check(not one(c,"SELECT 1 FROM sec_erasure WHERE account_id=? AND state='pending'",aid),'Request already pending.');c.execute("INSERT INTO sec_erasure VALUES(?,'pending',?,NULL) ON CONFLICT(account_id) DO UPDATE SET state='pending',created=excluded.created,reviewed=NULL",(aid,now()));audit(c,aid,'erasure_requested')
 elif a=='sec-delete-cancel':
  check(one(c,"SELECT 1 FROM sec_erasure WHERE account_id=? AND state='pending'",aid),'No pending request.');c.execute("UPDATE sec_erasure SET state='cancelled',reviewed=? WHERE account_id=?",(now(),aid));audit(c,aid,'erasure_cancelled')
 elif a=='sec-report-message':
  kind=choice(f,'source',['team','marketplace']);mid=number(f,'message');check(any(r['id']==mid for r in message_rows(c,u,kind)),'Message not accessible.');check(not one(c,'SELECT 1 FROM sec_message_report m JOIN safety_report s ON s.id=m.report_id WHERE s.account_id=? AND m.source=? AND m.message_id=?',aid,kind,mid),'Message already reported.');rid=c.execute('INSERT INTO safety_report(account_id,category,detail,created) VALUES(?,?,?,?)',(aid,'Harassment',text(f,'detail',1500),now())).lastrowid;c.execute('INSERT INTO sec_message_report VALUES(?,?,?)',(rid,kind,mid));audit(c,aid,'message_reported');return ('redirect','/safety')
 else:check(False,'Unknown security action.')
 return ('redirect','/account-security')
def panel(c,u,csrf):
 aid=u['id'];factor=label('Authenticator or recovery code',inp('factor')) if one(c,'SELECT 1 FROM prod_mfa WHERE account_id=? AND enabled=1',aid) else '';b=card('Account security', '<p>Changing your password or revoking sessions signs out all other devices. Your current session is replaced.</p>'+form(csrf,'sec-password',label('Current password',inp('current',typ='password'))+label('New password',inp('new',typ='password'))+label('Confirm new password',inp('confirm',typ='password'))+factor,'Change password')+form(csrf,'sec-sessions',label('Current password',inp('current',typ='password'))+factor,'Sign out all other devices'))
 b+=card('Verification requests','<p>Private test only. Use a fictional reference, never upload ID, DBS certificates or real child information. Operator review here is a simulation, not real verification or permission to coach.</p>'+form(csrf,'sec-verify',label('Verification type',sel('scope',scopes(c,u)))+label('Fictional reference',inp('reference',extra='maxlength="80"')),'Request review')+''.join('<p>'+e(r['kind'])+' · '+e(r['state'])+' · '+e(r['created'])+'</p>' for r in allr(c,'SELECT kind,state,created FROM sec_verification WHERE account_id=? ORDER BY id DESC',aid)))
 req=one(c,'SELECT * FROM sec_erasure WHERE account_id=?',aid)
 b+=card('Your information','<p>Download your account and owned profile records, verification requests and submitted concern reports. This is a partial export, not a complete subject access response.</p><p><a href="/account-export.json">Download my account records (JSON)</a></p><p>Request account/data deletion for operator review. Shared club, finance and safeguarding records may need separate handling. No automatic erasure in this prototype.</p>'+(''+pill(req['state']) if req else '')+(form(csrf,'sec-delete-cancel','','Withdraw request') if req and req['state']=='pending' else form(csrf,'sec-delete-request',label('Current password',inp('current',typ='password'))+factor+'<label><input type="checkbox" name="confirm" value="1" required> Request deletion review</label>','Request deletion')))
 import production
 return page('Account & privacy',b+production.mfa_panel(c,u,csrf),csrf,u)
def reporting_panel(c,u,csrf):
 b=''
 for kind in ('team','marketplace'):
  rows=message_rows(c,u,kind)
  if rows:b+=form(csrf,'sec-report-message',hidden('source',kind)+label('Message reference',sel('message',[(r['id'],f'#{r["id"]} · {r["created"][:16]}') for r in rows]))+label('Reason','<textarea name="detail" maxlength="1500" required></textarea>'),'Report '+kind+' message')
 return card('Report a message', '<p>Only messages you can access are listed. Reports are not monitored in this test.</p>'+ (b or '<p>No reportable messages yet.</p>'))
def export(c,u):
 aid=u['id'];data={'scope':'Partial export: account, owned profiles, requests and concerns only','account':{k:u[k] for k in ('id','email','role')}}
 for name,query in [('players','SELECT * FROM player WHERE parent_id=?'),('teams','SELECT * FROM team WHERE manager_id=?'),('verification','SELECT kind,object_id,reference,state,created,reviewed FROM sec_verification WHERE account_id=?'),('deletion_requests','SELECT state,created,reviewed FROM sec_erasure WHERE account_id=?'),('concerns','SELECT category,detail,created,status FROM safety_report WHERE account_id=?')]:data[name]=[dict(r) for r in allr(c,query,aid)]
 audit(c,aid,'account_exported');return json.dumps(data,indent=2,ensure_ascii=False).encode()
COMMANDS={'verification-list','verification-review','erasure-list','erasure-review','account-suspend','account-restore','audit-list','message-report-list'}
def operator(c,args):
 cmd=args[0]
 if cmd=='verification-list':rows=allr(c,'SELECT v.*,a.email FROM sec_verification v JOIN account a ON a.id=v.account_id ORDER BY v.id');print(*(dict(r) for r in rows),sep='\n');return
 if cmd=='erasure-list':rows=allr(c,'SELECT r.*,a.email FROM sec_erasure r JOIN account a ON a.id=r.account_id');print(*(dict(r) for r in rows),sep='\n');return
 if cmd=='audit-list':print(*(dict(r) for r in allr(c,'SELECT * FROM sec_audit ORDER BY id')),sep='\n');return
 if cmd=='message-report-list':print(*(dict(r) for r in allr(c,'SELECT m.*,s.account_id,s.status FROM sec_message_report m JOIN safety_report s ON s.id=m.report_id')),sep='\n');return
 if cmd=='verification-review':
  rid=int(args[1]);state=args[2];check(state in ('test-approved','rejected'),'Use test-approved or rejected.');r=one(c,"SELECT * FROM sec_verification WHERE id=? AND state='pending'",rid);check(r,'Pending request required.');c.execute('UPDATE sec_verification SET state=?,reviewed=? WHERE id=?',(state,now(),rid));audit(c,r['account_id'],'verification_'+state);return
 r=one(c,'SELECT id FROM account WHERE email=?',args[1].lower());check(r,'Account not found.');aid=r['id']
 if cmd=='erasure-review':
  check(one(c,"SELECT 1 FROM sec_erasure WHERE account_id=? AND state='pending'",aid),'Pending request required.');c.execute("UPDATE sec_erasure SET state='review-required',reviewed=? WHERE account_id=?",(now(),aid));audit(c,aid,'erasure_review_required');return
 state=int(cmd=='account-suspend');c.execute('INSERT INTO sec_account VALUES(?,?) ON CONFLICT(account_id) DO UPDATE SET suspended=excluded.suspended',(aid,state));c.execute('DELETE FROM session WHERE account_id=?',(aid,));
 if state:
  import production
  production.suspend_cleanup(c,aid)
  c.execute('UPDATE player SET active=0 WHERE parent_id=?',(aid,));c.execute('UPDATE club_site SET published=0 WHERE club_id IN (SELECT id FROM club WHERE owner_id=?)',(aid,))
 audit(c,aid,'account_suspended' if state else 'account_restored')
def backup(db_path,destination):
 # Consistent SQLite online backup, exclusive new destination, restrictive permissions.
 src=Path(db_path).resolve();dst=Path(destination).resolve();check(src.is_file() and src!=dst,'Use existing source and a different new backup file.');fd=os.open(dst,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
 try:
  with sqlite3.connect(src) as a,sqlite3.connect(dst) as b:a.backup(b);check(b.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Backup integrity check failed.');check(not b.execute('PRAGMA foreign_key_check').fetchone(),'Backup foreign key check failed.')
 except BaseException:
  dst.unlink(missing_ok=True);raise
 print('Backup created and integrity checked:',dst)
