# PlayUp Stage 6C — private pilot deployment checklist

**Status: local fictional-data prototype. Not approved for production or real child data.** This is a handoff for Stage 7, not a claim that the service is deployed, legally compliant or audited.

## Local test on a computer

Install Python 3.11+ and run `python -m pip install -r requirements.txt`. Set a private `PLAYUP_TEST_CODE` and a dedicated `PLAYUP_DB`, then run `python server.py`. Open http://127.0.0.1:8000. For Windows use PowerShell `$env:PLAYUP_TEST_CODE='your-private-code'`; macOS/Linux use `export PLAYUP_TEST_CODE='your-private-code'`. Use fictional records only. Existing test databases upgrade in place from 6B; make a backup first.

## Private pilot infrastructure (not done)

- Use an HTTPS-only private deployment behind an authenticated access gate (including club sites). Do not expose the development WSGI server directly to the public. Choose a production WSGI server, configure trusted proxy handling and review resource limits, logging and session security. Set `PLAYUP_HTTPS=1` only once TLS is in place; `PLAYUP_TEST_CODE` must be a strong unique secret. Store the database on a private persistent volume, with restrictive OS permissions. Keep application backups, secrets and database outside source control. Dockerfile includes a health check at `/healthz`; building/running the container still needs verification.
- The local SQLite server serializes requests with write transactions. Review contention and scaling, consider migration to managed PostgreSQL before wider rollout. No load testing or multi-instance guarantees. Health check only checks database readability, not every service.
- Run every included regression script, real browser navigation over HTTPS, mobile Safari/Android testing and independent penetration/access-control testing. Confirm crash recovery, real backups and rollback. Test rate limiting with actual proxy topology.
- Arrange external email service, verified identity/parental authority/club roles, safeguarding and moderation staff, push notification infrastructure and genuine account recovery procedures. Real ID and DBS evidence must not be entered into this prototype. Two-step verification is optional; consider mandatory for privileged accounts. TOTP secrets are currently held in the local database; production requires encryption at rest and a proper secret management design. Never log setup keys or recovery tokens.
- Operator-mediated password recovery must verify account ownership independently before issuing a token. Tokens are valid for 30 minutes, single-use, hashed, and revoked after password changes; second-factor requirements remain. No automated email or lost-factor override. Do not send tokens over insecure channels.
- Review retained accepted commitments after a suspension. Pending requests and open discovery listings are withdrawn/closed; historical or accepted bookings remain for explicit review. Restore does not automatically reopen closed listings. Operator messaging restrictions prevent direct messages both ways and announcements sent by restricted managers; they do not erase historical content or hide all incoming announcements. Set up a staffed reporting/escalation process and moderation SLAs.
- Data governance: review privacy notices, DPIA, controller/processor agreements, retention, parent consent/authority, age-appropriate design and sports eligibility/safeguarding policies with appropriate specialists before any real use. Existing export is partial; erasure remains a review request, not deletion. Need complete data inventory, subject access workflow, lawful retention and verified erasure across live DB and backups. Review private child statistics and ratings, publication controls and adult-only messaging.

## Encrypted backups (implemented local tool)

Create a key in a protected directory outside the app and backup location:

```sh
python encrypted_backup.py keygen /private/path/playup-backup.key
python encrypted_backup.py backup /data/playup-v2.sqlite3 /backups/playup-2026-11-30.enc /private/path/playup-backup.key
python encrypted_backup.py restore /backups/playup-2026-11-30.enc /private/path/restored.sqlite3 /private/path/playup-backup.key
```

Uses AES-256-GCM authenticated encryption and a consistent SQLite snapshot; refuses overwrites and validates integrity before restore. Local limit 128 MiB. The restored database is plaintext and requires OS/disk protections. The key is 32 random bytes; keep a separate securely backed-up copy, restrict access, and never upload to source control. Loss of key prevents restore. Schedule the commands externally with secure key handling, retention and offsite storage, alert on failure, periodically rehearse restoration. No scheduler/offsite backup/rotation service has been installed.

## Free launch policy

No PlayUp fees, premium tiers, billing or payment processing enabled. First two years completely free as planned. Team dues bookkeeping is separate from platform pricing.

### Stage 7A mobile install preparation
- Serve the updated application via HTTPS on a private test host with synthetic data only; confirm `/manifest.webmanifest` and both icon URLs return the correct types, and validate the manifest under the deployed CSP.
- On a real iPhone, open the private HTTPS URL in Safari, use Share > Add to Home Screen, and check icon, standalone mode, navigation, forms, uploads and session expiry. Check Android Chrome separately. Installation behaviour varies by platform/browser.
- No service worker is shipped; do not cache private pages or authenticated API responses. Offline usage and push notifications are not available. Verify logout, multi-account isolation and no sensitive caching on shared devices.
- Build and test the actual Docker image and restore a backup in a separate environment before deployment. Complete outstanding verification, data rights and safeguarding review before real-data access.
