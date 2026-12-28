# Hosting Swingdesk

The server edition hosts separate private accounts in **one process on one server**. It runs Caddy in front of Waitress. Caddy handles HTTPS, redirects HTTP and renews certificates. The application port is private to Docker. Never publish port 8765 or put the unauthenticated Mac launcher behind a proxy.

## Before deploying

- Use a Linux host with Bash, Docker Engine and Docker Compose v2.20+ or v5. Allow roughly 2 GB RAM and several GB free for building images. Use a trusted administrator account with access to Docker. The image builds the frontend and installs pinned Python dependencies; no host Python, Node, database or cron is required.
- Point a dedicated public hostname to the server using a DNS A record. Only add an AAAA record if IPv6 reaches the same server. Use DNS-only mode for this configuration. An address such as `desk.example.com` below is a placeholder.
- Allow inbound **TCP 80 and 443** to Caddy. Restrict SSH to trusted administrators. Both web ports must be free. Allow outbound DNS, HTTPS, Docker, npm, PyPI, certificate issuance and the market data domains in the README. Host time must be correct. The app uses Asia/Kolkata regardless of host timezone.
- Enable Docker at boot. On a systemd host with Docker Engine installed: `sudo systemctl enable --now docker`. Both containers use `restart: unless-stopped`. A manually stopped stack stays stopped until you run `docker compose up -d`.

## First deployment

If you cloned the repository on your server, run `./scripts/deploy.sh` from the repository root. To deploy from an archive instead, copy `swingdesk-deploy.tar.gz` to your server. From the directory containing it, run:

```bash
tar -xzf swingdesk-deploy.tar.gz
cd swingdesk
./scripts/deploy.sh
```

Enter the hostname without `https://`, a port or path. Choose your owner username and a unique password of 14–256 characters. Use the interactive terminal prompts. The script writes the hostname to `.env`; it never puts a password in `.env` or on a command line. Passwords are hashed with Argon2id. There is no default account or web registration. Do not set a conflicting `SWING_DOMAIN` in your shell.

The script builds the application, provisions your account and recovery key once, starts the services and checks application readiness. Certificate issuance also needs functioning public DNS and reachable ports. After the first start:

```bash
docker compose ps
docker compose logs --tail=50 app proxy
curl -fsS https://desk.example.com/healthz
curl -sS -o /dev/null -w '%{http_code}\n' https://desk.example.com/api/desk
```

Expect `{"ok": true}` and `401` respectively. Open the HTTPS domain, sign in and confirm a recent NSE close. The first scan can take a few minutes. Prices and research depend on external services, which may restrict your server’s IP. An unavailable market feed is separate from HTTPS or server health.

Sessions use Secure, HttpOnly, SameSite=Strict cookies and expire after 12 hours; demo visits expire after one hour. A restart signs out all sessions. Eight failed password sign-ins within five minutes temporarily pause password sign-ins. Write requests require the configured HTTPS origin and the tab's session header. Change the domain by updating `.env` then running `docker compose up -d --force-recreate --wait`.

## Private accounts and demo

The first deployment creates the primary owner. Add named private accounts or enable the public demo with the app stopped and restart to apply the change:

```bash
docker compose stop app
docker compose run --rm --no-deps app python -m backend.manage add-user
docker compose run --rm --no-deps app python -m backend.manage enable-demo
docker compose up -d --wait
```

`add-user` prompts for a username and a unique password of 14–256 characters. Usernames are unique ignoring case; `demo` is reserved while the demo is enabled. There is no web registration. Each private account has its own journal, watchlist, settings, automated paper portfolios, saved shortlists, news preferences and read state, analysis caches, and scheduled updates. The primary owner keeps the original journal and files; each additional account is stored in its own directory under `members/` in the data volume. Accounts share only public market data, holidays and the stock universe. They cannot view each other's records.

`enable-demo` adds a **Try demo** button on the sign-in form. It creates no shared password: each visit gets a disposable workspace with fictional example trades, saved research and a sample automated portfolio. Visitors cannot select or reach a private workspace. Up to 24 concurrent visits and 12 new visits per minute are allowed; individual jobs and writes are rate-limited. Visits end on sign-out, after one hour, or on restart. Their temporary files are never included in encrypted backups. Use `disable-demo` instead of `enable-demo` to remove the button; restart signs out active visitors.

**Reset a private password** while keeping its workspace and recovery key:

```bash
docker compose stop app
docker compose run --rm --no-deps app python -m backend.manage reset-user
docker compose up -d --wait
```

`reset-user` prompts for the existing username and a new password. `reset` resets the primary owner, including its username, without changing other accounts. Neither command changes the backup key.

## Save the recovery key now

**An encrypted backup is unusable without its original key.** From a trusted workstation, substitute your SSH login and actual server directory. This command reads the key directly into a private file. Store it in a secure location separate from the backups.

```bash
umask 077
ssh admin@your-server 'cd /path/to/swingdesk && docker compose exec -T app cat /data/backup.key' > swingdesk-recovery.key
wc -c swingdesk-recovery.key
```

Expect exactly 44 bytes. Do not share this file or overwrite a prior installation’s recovery key. Password resets keep the key. A new installation creates a different one.

## Optional: move an existing Mac journal

The deployment archive contains no personal records. To transfer your settings, watchlist, paper and real fills, stop editing the local journal. Run this **from the Mac's Trading folder** before entering anything on the new server:

```bash
ssh admin@your-server 'cd /path/to/swingdesk && docker compose stop app && docker compose run --rm --no-deps -T app python -m backend.manage import-journal && docker compose up -d --wait' < .data/desk.json
```

The import rejects an existing journal and makes an encrypted backup. If an import fails, review the message and restart with `docker compose up -d --wait`. Market prices and holidays are downloaded separately. The two installations do not synchronize.

## Backups and recovery

Docker volumes `data`, `backups`, `caddy_data` and `caddy_config` persist across container replacement. The data volume holds unencrypted working files, member directories, password hashes and the backup key. Use encrypted host storage and protect Docker access. **Never run `docker compose down -v` on the production project**; it deletes the volumes. Keep the Compose project name `swingdesk` unchanged and use one app replica.

An in-process task checks every five minutes for a backup due at **8 PM IST daily**. It catches up after downtime once data exists, verifies each encrypted archive, and retains the 30 latest daily archives. Manual and pre-restore copies are kept separately; monitor disk usage. Archives include the primary owner's and each private member's journal, automated paper portfolios, saved shortlists, news archive, preferences, market cache and trading holidays when available, plus the access audit log for sign-ins and demo visits. Account credentials, recovery keys, certificates and temporary demo visits are excluded. Backup failures appear in logs and in the signed-in dashboard. Run these from the server deployment directory:

```bash
docker compose exec -T app python -m backend.manage backup
docker compose exec -T app python -m backend.manage list
docker compose exec -T app python -m backend.manage verify ARCHIVE.sdb
```

Encrypted archives also include news observations, read status, feed preferences and the event calendar for each private account. Restore replaces the archived data for the primary owner and for each member workspace present in the archive. Restoring an older archive removes newer books, lists or news within those accounts. Legacy archives without member entries leave separate member workspaces untouched. Restore never changes account passwords or the whole installation's backup key. The pre-restore copy retains the previous data. `import-journal` imports only the primary owner's manual books and settings. Use a full encrypted archive to move all accounts, automated portfolios, shortlists and historical news.

Replace `ARCHIVE.sdb` with an exact name from `list`. Both volumes reside on the **same host**. For protection against server loss, copy archives off the server. For example, run this on your trusted workstation or backup host, using your own scheduler for recurring copies:

```bash
umask 077
ssh admin@your-server 'cd /path/to/swingdesk && docker compose exec -T app tar -C /backups -czf - .' > "swingdesk-$(date +%F).tar.gz"
```

To restore an archive on the same server, stop the writer first. A restore verifies the archive before changing files and saves a pre-restore copy if data exists.

```bash
docker compose stop app
docker compose run --rm --no-deps -T app python -m backend.manage restore ARCHIVE.sdb
docker compose up -d --wait
```

For a replacement host, deploy a fresh installation and save its new key separately. Extract your off-site backup bundle on the workstation. Send the original 44-byte key followed by the chosen archive over SSH, replacing the placeholders:

```bash
cat swingdesk-recovery.key ARCHIVE.sdb | ssh admin@your-server 'cd /path/to/swingdesk && docker compose stop app && docker compose run --rm --no-deps -T app python -m backend.manage restore - --with-key && docker compose up -d --wait'
```

This retains the replacement installation’s credentials and backup key. Check the portfolio, then create and verify a new manual backup. A failed verification leaves existing data intact. If the service is stopped, restart with `docker compose up -d --wait`.

## Maintenance

**Reset the primary owner's password or username** using an interactive server terminal. Use `reset-user` for a named member; use `add-user` to create one and `enable-demo` or `disable-demo` to toggle the public demo:

```bash
docker compose stop app
docker compose run --rm --no-deps app python -m backend.manage reset
docker compose up -d --wait
```

**Upgrade:** create and export a verified backup, extract the new release over the source directory preserving your `.env`, then rerun `./scripts/deploy.sh`. Existing primary and member records stay in place; enable the demo separately if wanted. If only `deployment/Caddyfile` changed, also run `docker compose restart proxy`. Review `docker compose logs --tail=100 app proxy`. Keep the previous release to roll back. Never run two application instances against the same volume.

**Development checks:** from the repository root, run the following with a Python 3.13 virtual environment active. The Mac launcher is independent of these production Python packages.

```bash
npm --prefix frontend ci
npm --prefix frontend run build
python -m pip install --require-hashes -r backend/requirements.txt
python -m unittest discover -s tests
```
