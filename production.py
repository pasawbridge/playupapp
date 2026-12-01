"""Stage 6C private pilot hardening. No live identity or email services."""
import base64, hashlib, hmac, secrets, struct, time, re, os, sqlite3, tempfile
from pathlib import Path
from datetime import date
import security
ACTIONS={'sec-mfa-start','sec-mfa-enable','sec-mfa-disable'}
PUBLIC={'sec-reset-password'}
COMMANDS={'recovery-issue','moderation-restrict','moderation-release','moderation-list'}
def bind(ns):
 globals().update({k:v for k,v in ns.items() if k in {'check','one','allr','text','e','label','inp','form','card','page','pw_hash','verify'}})
def init(c):
 c.executescript('''
 CREATE TABLE IF NOT EXISTS prod_mfa(account_id INTEGER PRIMARY KEY REFERENCES account(id),secret TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 0,last_step INTEGER NOT NULL DEFAULT -1,expires INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS prod_mfa_code(account_id INTEGER NOT NULL REFERENCES account(id),hash TEXT NOT NULL,PRIMARY KEY(account_id,hash));
 CREATE TABLE IF NOT EXISTS prod_reset(account_id INTEGER PRIMARY KEY REFERENCES account(id),hash TEXT NOT NULL UNIQUE,expires INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS prod_restriction(account_id INTEGER PRIMARY KEY REFERENCES account(id),reason TEXT NOT NULL,created TEXT NOT NULL);
 ''')
def sha(s):return hashlib.sha256(s.encode()).hexdigest()
def totp(secret,step):
 key=base64.b32decode(secret+'='*((-len(secret))%8)); d=hmac.new(key,struct.pack('>Q',step),hashlib.sha1).digest(); off=d[-1]&15
 return f'{(int.from_bytes(d[off:off+4],"big")&0x7fffffff)%1000000:06d}'
def otp_step(secret,code,last=-1):
 if not re.fullmatch(r'[0-9]{6}',code):return None
 t=int(time.time())//30
 return next((s for s in (t,t-1,t+1) if s>last and hmac.compare_digest(totp(secret,s),code)),None)
def consume_factor(c,aid,code):
 m=one(c,'SELECT * FROM prod_mfa WHERE account_id=? AND enabled=1',aid)
 if not m:return True
 s=otp_step(m['secret'],code,m['last_step'])
 if s is not None:c.execute('UPDATE prod_mfa SET last_step=? WHERE account_id=?',(s,aid));return True
 if re.fullmatch(r'[0-9a-f]{24}',code):
  return c.execute('DELETE FROM prod_mfa_code WHERE account_id=? AND hash=?',(aid,sha(code))).rowcount==1
 return False
def mfa_panel(c,u,csrf):
 m=one(c,'SELECT * FROM prod_mfa WHERE account_id=?',u['id']);current=label('Current password',inp('current',typ='password'));factor=label('Authenticator code or unused recovery code',inp('factor'))
 if m and m['enabled']:return card('Two-step verification · enabled','<p>Use your authenticator or an unused recovery code when signing in. Recovery codes are single-use.</p>'+form(csrf,'sec-mfa-disable',current+factor,'Disable two-step verification'))
 b='<p>Optional authenticator-based two-step verification. Use a fictional test account only. Save the recovery codes offline.</p>'+form(csrf,'sec-mfa-start',current,'Set up authenticator')
 if m and m['expires']>time.time():b+='<p>Enter this setup key manually in your authenticator (time based, six digits, 30 seconds):</p><p><b>'+e(m['secret'])+'</b></p>'+form(csrf,'sec-mfa-enable',current+label('Six-digit code',inp('factor')),'Confirm setup')
 return card('Two-step verification',b)
def action(c,u,csrf,a,f):
 aid=u['id'];pw=f.get('current','');check(12<=len(pw)<=128 and verify(pw,u['password']),'Incorrect current password.')
 m=one(c,'SELECT * FROM prod_mfa WHERE account_id=?',aid)
 if a=='sec-mfa-start':
  check(not m or not m['enabled'],'Two-step verification already enabled.');secret=base64.b32encode(secrets.token_bytes(20)).decode().rstrip('=');c.execute('INSERT INTO prod_mfa VALUES(?,?,0,-1,?) ON CONFLICT(account_id) DO UPDATE SET secret=excluded.secret,enabled=0,last_step=-1,expires=excluded.expires',(aid,secret,int(time.time())+600));return ('redirect','/account-security')
 if a=='sec-mfa-enable':
  check(m and not m['enabled'] and m['expires']>time.time(),'Start a new setup.');s=otp_step(m['secret'],f.get('factor',''));check(s is not None,'Invalid authenticator code.');codes=[secrets.token_hex(12) for _ in range(8)];c.execute('DELETE FROM prod_mfa_code WHERE account_id=?',(aid,));c.executemany('INSERT INTO prod_mfa_code VALUES(?,?)',[(aid,sha(x)) for x in codes]);c.execute('UPDATE prod_mfa SET enabled=1,last_step=?,expires=0 WHERE account_id=?',(s,aid));c.execute('DELETE FROM session WHERE account_id=? AND csrf<>?',(aid,csrf));security.audit(c,aid,'mfa_enabled');return ('html',page('Save your recovery codes',card('Shown once','<p>Save these eight single-use codes securely offline. Do not share them.</p>'+''.join('<p><code>'+e(x)+'</code></p>' for x in codes)+'<a href="/account-security">Back to account security</a>'),csrf,u))
 check(m and m['enabled'] and consume_factor(c,aid,f.get('factor','')),'Valid second factor required.');c.execute('DELETE FROM prod_mfa WHERE account_id=?',(aid,));c.execute('DELETE FROM prod_mfa_code WHERE account_id=?',(aid,));c.execute('DELETE FROM session WHERE account_id=?',(aid,));security.audit(c,aid,'mfa_disabled');return ('session',aid)
def recovery_form(csrf):return card('Account recovery','<p>For private testing only: contact the operator through an independently confirmed channel for a single-use recovery token. No automated email delivery.</p>'+form(csrf,'sec-reset-password',label('Recovery token',inp('token',typ='password'))+label('New password',inp('new',typ='password'))+label('Confirm new password',inp('confirm',typ='password')),'Reset password'))
def reset(c,u,f):
 check(not u,'Sign out first.');token=f.get('token','');new=f.get('new','');check(12<=len(new)<=128 and new==f.get('confirm'),'Choose matching passwords of 12–128 characters.');r=one(c,'SELECT * FROM prod_reset WHERE hash=? AND expires>?',sha(token),int(time.time())) if 20<=len(token)<=100 else None;check(r and not security.suspended(c,r['account_id']),'Invalid or expired recovery token.');aid=r['account_id'];c.execute('UPDATE account SET password=? WHERE id=?',(pw_hash(new),aid));c.execute('DELETE FROM prod_reset WHERE account_id=?',(aid,));c.execute('DELETE FROM session WHERE account_id=?',(aid,));security.audit(c,aid,'password_recovered');return ('redirect','/')
def message_allowed(c,*aids):
 for aid in set(aids):check(not security.suspended(c,aid) and not one(c,'SELECT 1 FROM prod_restriction WHERE account_id=?',aid),'Messaging is restricted for this conversation.')
def operator(c,args):
 cmd=args[0]
 if cmd=='moderation-list':print(*(dict(r) for r in allr(c,'SELECT * FROM prod_restriction ORDER BY account_id')),sep='\n');return
 r=one(c,'SELECT id FROM account WHERE email=?',args[1].lower());check(r,'Account not found.');aid=r['id']
 if cmd=='recovery-issue':
  check(not security.suspended(c,aid),'Account unavailable.');token=secrets.token_urlsafe(32);c.execute('INSERT INTO prod_reset VALUES(?,?,?) ON CONFLICT(account_id) DO UPDATE SET hash=excluded.hash,expires=excluded.expires',(aid,sha(token),int(time.time())+1800));security.audit(c,aid,'recovery_issued');print(token);return
 if cmd=='moderation-restrict':
  reason=args[2].strip();check(1<=len(reason)<=200,'Provide an internal reason (no child details).');c.execute('INSERT INTO prod_restriction VALUES(?,?,?) ON CONFLICT(account_id) DO UPDATE SET reason=excluded.reason,created=excluded.created',(aid,reason,security.now()));security.audit(c,aid,'messaging_restricted')
 else:c.execute('DELETE FROM prod_restriction WHERE account_id=?',(aid,));security.audit(c,aid,'messaging_released')
def suspend_cleanup(c,aid):
 # Retain historic and accepted commitments for explicit operator review. Close discovery and pending requests.
 c.execute('DELETE FROM prod_reset WHERE account_id=?',(aid,));c.execute('UPDATE recruitment SET active=0 WHERE player_id IN (SELECT id FROM player WHERE parent_id=?)',(aid,));c.execute('UPDATE recruitment_team SET active=0 WHERE team_id IN (SELECT id FROM team WHERE manager_id=?)',(aid,));c.execute('UPDATE vacancy SET open=0 WHERE team_id IN (SELECT id FROM team WHERE manager_id=?)',(aid,));c.execute('UPDATE friendly SET open=0 WHERE team_id IN (SELECT id FROM team WHERE manager_id=?)',(aid,));c.execute('UPDATE com_code SET used=1 WHERE team_id IN (SELECT id FROM team WHERE manager_id=?)',(aid,));
 c.execute("UPDATE invitation SET status='withdrawn' WHERE status='pending' AND (player_id IN (SELECT id FROM player WHERE parent_id=?) OR vacancy_id IN (SELECT v.id FROM vacancy v JOIN team t ON t.id=v.team_id WHERE t.manager_id=?))",(aid,aid))
 c.execute("UPDATE trial SET status='cancelled' WHERE status='pending' AND (player_id IN (SELECT id FROM player WHERE parent_id=?) OR team_id IN (SELECT id FROM team WHERE manager_id=?))",(aid,aid))
 c.execute("UPDATE friendly_request SET status='cancelled' WHERE status='pending' AND (team_id IN (SELECT id FROM team WHERE manager_id=?) OR friendly_id IN (SELECT f.id FROM friendly f JOIN team t ON t.id=f.team_id WHERE t.manager_id=?))",(aid,aid))
 c.execute("UPDATE community_listing SET state='closed' WHERE owner_id=? AND state='open'",(aid,));c.execute("UPDATE community_request SET state='withdrawn' WHERE state='pending' AND (requester=? OR listing_id IN (SELECT id FROM community_listing WHERE owner_id=?))",(aid,aid));c.execute("UPDATE opp_listing SET state='closed' WHERE owner_id=? AND state IN ('open','review')",(aid,));c.execute("UPDATE opp_request SET state='withdrawn' WHERE state='pending' AND (requester=? OR listing_id IN (SELECT id FROM opp_listing WHERE owner_id=?))",(aid,aid));c.execute('UPDATE eco_service SET active=0 WHERE provider=?',(aid,));c.execute("UPDATE eco_booking SET state='withdrawn' WHERE state='pending' AND (service IN (SELECT id FROM eco_service WHERE provider=?) OR team_id IN (SELECT id FROM team WHERE manager_id=?))",(aid,aid));c.execute("UPDATE eco_tournament SET state='suspended' WHERE organiser=? AND state='open'",(aid,));c.execute("UPDATE eco_entry SET state='declined' WHERE state='pending' AND (tournament IN (SELECT id FROM eco_tournament WHERE organiser=?) OR team_id IN (SELECT id FROM team WHERE manager_id=?))",(aid,aid))
