"""Offline AES-256-GCM SQLite backup / restore. Operator must protect the separate key."""
import os, sqlite3, sys, secrets, stat
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
MAGIC=b'PLAYUP-BACKUP-1\x00'; LIMIT=128*1024*1024

def key(path):
 p=Path(path)
 if not p.is_file() or (os.name=='posix' and stat.S_IMODE(p.stat().st_mode)&0o077):raise ValueError('Key must be a private file (0600).')
 k=p.read_bytes()
 if len(k)!=32:raise ValueError('Key must contain exactly 32 random bytes.')
 return k

def write_new(path,data):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 try:
  with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
 except BaseException:
  Path(path).unlink(missing_ok=True);raise

def integrity(c):
 if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or c.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Database integrity check failed.')
 if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='account'").fetchone():raise ValueError('Not a PlayUp database.')

def backup(source,dest,keyfile):
 p=Path(source).resolve();out=Path(dest).resolve();k=key(keyfile)
 if not p.is_file() or p==out or p.stat().st_size>LIMIT:raise ValueError('Invalid source or backup exceeds local size limit.')
 with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(':memory:') as snapshot:
  if src.execute('PRAGMA page_count').fetchone()[0]*src.execute('PRAGMA page_size').fetchone()[0]>LIMIT:raise ValueError('Database exceeds local size limit.')
  src.backup(snapshot);integrity(snapshot);raw=snapshot.serialize()
 if len(raw)>LIMIT:raise ValueError('Backup exceeds local size limit.')
 # A copied SQLite WAL header is not portable without its WAL. Snapshot has all committed pages.
 if raw[18:20]==b'\x02\x02':raw=raw[:18]+b'\x01\x01'+raw[20:]
 nonce=secrets.token_bytes(12);write_new(out,MAGIC+nonce+AESGCM(k).encrypt(nonce,raw,MAGIC));print('Encrypted backup created.')

def restore(source,dest,keyfile):
 p=Path(source).resolve();out=Path(dest).resolve();k=key(keyfile)
 if p==out or not p.is_file() or p.stat().st_size>LIMIT+64:raise ValueError('Invalid encrypted backup.')
 blob=p.read_bytes()
 if not blob.startswith(MAGIC) or len(blob)<len(MAGIC)+28:raise ValueError('Invalid backup format.')
 i=len(MAGIC);raw=AESGCM(k).decrypt(blob[i:i+12],blob[i+12:],MAGIC)
 if len(raw)>LIMIT:raise ValueError('Backup exceeds local size limit.')
 with sqlite3.connect(':memory:') as snapshot:
  snapshot.deserialize(raw);integrity(snapshot)
 write_new(out,raw)
 try:
  with sqlite3.connect(out.as_uri()+'?mode=ro',uri=True) as c:integrity(c)
 except BaseException:out.unlink(missing_ok=True);raise
 print('Restored new database and verified integrity.')

def main():
 try:
  cmd,*args=sys.argv[1:]
  if cmd=='keygen' and len(args)==1:write_new(args[0],secrets.token_bytes(32));print('Created private backup key.')
  elif cmd=='backup' and len(args)==3:backup(*args)
  elif cmd=='restore' and len(args)==3:restore(*args)
  else:raise ValueError('Usage: encrypted_backup.py keygen KEY | backup DB OUTPUT KEY | restore BACKUP NEW_DB KEY')
 except (ValueError,OSError,sqlite3.Error,InvalidTag) as ex:sys.exit('Backup operation failed: '+('authentication failed' if isinstance(ex,InvalidTag) else str(ex)))
if __name__=='__main__':main()
