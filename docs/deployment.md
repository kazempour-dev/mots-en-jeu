# Deployment guide

For one Ubuntu server, which may already host other websites. First followed on a real server on 2026-12-28 (`docs/launch-review.md`).

**Rules.** Look first, change later. Nothing on the server is changed before the owner approves the plan written in step 2. Existing sites are never stopped or modified.

## 0. What is needed

| Item | Detail |
|---|---|
| Server | Ubuntu LTS, 4 cores, 8 GB RAM, 20 GB free disk. The original site: Hetzner Cloud in Germany, plan CX23 with 2 cores and 4 GB (A42). It is comfortable for 3 classes at the same time; for a whole school, take 4 cores and 8 GB, such as CX33 |
| Domain | An `A` record (and `AAAA` only if IPv6 works) to the server |
| Email | SMTP host, port 587, user, password, and the SPF and DKIM records given by the provider. Hetzner Cloud blocks ports 25 and 465, not 587 |
| Address | One mailbox is enough, for example `contact@` the domain: it sends invitations and new passwords, and a person reads the answers |
| Legal texts | Read by a competent person: privacy page and legal notice |

## 1. Inspect the server (read-only)

```bash
lsb_release -d; nproc; free -h; df -h /
timedatectl | grep synchronized          # must be yes: scores depend on the clock
sudo ss -ltnp                            # who uses ports 80, 443, 8080, 8443
systemctl list-units --type=service --state=running
docker --version && docker compose version && docker ps
ls /etc/nginx/sites-enabled /etc/apache2/sites-enabled /etc/caddy 2>/dev/null
sudo ufw status; crontab -l
```

### A new, empty server at Hetzner

1. In the Hetzner console, accept the data processing agreement (DPA): the server holds personal data.
2. Create the server in Germany (Falkenstein or Nuremberg) with Ubuntu LTS and an SSH key, never a password.
3. Add a Hetzner firewall that lets in only TCP 22, 80 and 443, and UDP 443.
4. Update it, create a user for the site and install Docker from its official repository:

```bash
apt update && apt upgrade -y
adduser --disabled-password --gecos "" quiz
usermod -aG docker quiz                  # after the installation of Docker
install -d -m 700 -o quiz -g quiz /home/quiz/.ssh
install -m 600 -o quiz -g quiz ~/.ssh/authorized_keys /home/quiz/.ssh/
apt install -y unattended-upgrades       # security updates of Ubuntu
```

The group `docker` gives the same power as `root`: only the person who maintains the server uses this account. Then choose **block 2** below.

## 2. Write the plan and get approval

| Situation | Choice |
|---|---|
| Ports 80 and 443 are used | **Block 1** of `.env.prod.example`: the existing proxy receives this domain and passes it to `127.0.0.1:8080` |
| The server is empty | **Block 2**: our proxy uses 80 and 443 and obtains the certificate itself |

If 8080 or 8443 is taken, choose other local ports. If Docker is missing, install it from its [official repository](https://docs.docker.com/engine/install/ubuntu/) (Compose 2.24 or newer). Installing Docker adds firewall rules, so on a shared server it is part of the plan to approve.

## 3. Install

On the server, in an account that may use Docker:

```bash
sudo mkdir -p /srv/quiz && sudo chown "$USER" /srv/quiz
git clone https://github.com/kazempour-dev/mots-en-jeu.git /srv/quiz      # or your own version
cd /srv/quiz
cp .env.prod.example .env && chmod 600 .env
openssl rand -hex 32                     # twice: SECRET_KEY, then POSTGRES_PASSWORD
nano .env                                # fill in everything, keep one block
docker compose build
docker compose up -d --wait
docker compose ps -a                     # "migrate" is Exited (0), the others are running
```

Keep a copy of `.env` in a password manager. Never put it in Git.

### Block 1 only: tell the existing proxy

Example for nginx, in a **new** file. The other files are not touched.

```nginx
map $http_upgrade $quiz_connection { default upgrade; "" close; }

server {
    listen 80;
    server_name quiz.example.ch;
    # Student addresses must not be kept.
    access_log off;
    error_log /var/log/nginx/quiz-error.log crit;
    client_max_body_size 10m;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        # Replaces the header instead of adding to it, so nobody can forge an address.
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $quiz_connection;
        proxy_read_timeout 60s;
    }
}
```

```bash
sudo nginx -t && sudo systemctl reload nginx    # "reload" does not interrupt the other sites
sudo certbot --nginx -d quiz.example.ch
```

If another service such as Cloudflare also stands in front, `TRUSTED_PROXY_COUNT` must count it.

## 4. First use

```bash
docker compose exec web python manage.py createsuperuser
```

Then in the site, as administrator:

1. **Réglages du site**: the list shows what is missing. Complete identity and contact, then hosting and email, and send the test email. Tick the review box of the legal texts only after the human review.
2. The drawings, before the questions that use them: `docker compose exec web python manage.py load_pictures`.
3. **Questions → Importer**: the question files, from the laptop, with **Publier directement**. The public repository holds the 30 of `content/sample-questions.csv`; the complete set of the original site is kept apart (A41).
4. **Utilisateurs**: invite one teacher and check that the email arrives, not in the spam folder.

## 5. Checks before announcing the site

```bash
curl -sI http://quiz.example.ch | head -3        # redirects to https
curl -sI https://quiz.example.ch                 # 200, Strict-Transport-Security, Content-Security-Policy
docker compose exec web python manage.py check --deploy
docker compose logs --since 1h | grep -c "$(curl -s https://ifconfig.me)"    # run from the laptop's network: 0
```

- [ ] The link **Code source** at the bottom of the page opens the code of this version, without an account.
- [ ] The other websites still work.
- [ ] A complete game with at least two real phones, one on Wi-Fi and one on mobile data. Lock one phone during a question, then unlock it.
- [ ] A game in the classroom, on the school network and the real big screen.
- [ ] Wrong password 10 times from one computer: blocked there, but not from another connection.
- [ ] Backup made, copied elsewhere and restored (step 6).
- [ ] The server restarts, and the site comes back alone.

## 6. Backups

A backup holds the database and the media files. It contains personal data: protect it like the server.

```bash
scripts/backup.sh                        # backups/2026-12-26T145838Z
```

Every night, as the same user (`crontab -e`):

```
15 3 * * * cd /srv/quiz && scripts/backup.sh >> backups/backup.log 2>&1
```

- A backup is checked as soon as it is made. Old ones are deleted after `BACKUP_DAYS` (14), and only when a new one succeeds. If this number changes, correct the privacy page, which announces 14 days.
- Names disappear from backups after the same 30 days as on the site: a backup is made from a temporary copy of the database, without the names that would become too old before the backup is deleted (`anonymise_backup`). So a restored report shows `Joueur 1` for games older than about 15 days. The live site is not changed.
- **A copy must exist outside this server**, encrypted, in Switzerland or the European Union, with the same 14 days. The place is still to be chosen. If it is another company, name it in the privacy page.
- Look at `backups/backup.log` every week.

### Restore

```bash
scripts/restore.sh backups/2026-12-26T145838Z
```

The script checks the files, asks for confirmation, and prepares the data next to the live database. The site stops only for the exchange, a few seconds. The former database is renamed, not deleted; the script prints the command that removes it. Games anonymised since the backup are anonymised again within the hour.

On a new server: do step 3 with the saved `.env`, then restore.

Rehearse a restore every three months, on the laptop and never on the real site: copy a backup there, start a stack as in `docs/launch-review.md`, restore, look at a report, then delete everything with `docker compose down -v`.

## 7. Update

Never during a lesson: the site is unavailable for about ten seconds. Visitors see `Le site revient dans un instant`; games continue afterwards.

```bash
cd /srv/quiz                             # server, once the checks on GitHub are green
docker compose exec -T web python manage.py shell -c \
  "from apps.games.models import Game; print(Game.objects.exclude(state='FINISHED').count())"   # 0
scripts/backup.sh
git pull --ff-only
docker compose build --pull && docker compose up -d --wait
docker image prune -f                    # only removes images without a name
```

When the release adds pictures or corrects question files, bring them to the bank afterwards. Both commands can run again safely, and keep what was edited on the site:

```bash
docker compose exec -T web python manage.py load_pictures
docker compose exec -T web python manage.py update_questions BEFORE.csv AFTER.csv   # imported file, corrected file
```

The complete set is not in the public repository (A41): copy both versions of its files into the container first, for example with `docker compose cp`, and remove them afterwards.

### Go back

```bash
git log --oneline -5
git checkout PREVIOUS_COMMIT
docker compose build && docker compose up -d --wait
```

If the update changed the database (new files in a `migrations` folder), also restore the backup made just before. Return to normal with `git switch main` and `git pull` once a correction is on GitHub.

## 8. Maintenance

| When | What |
|---|---|
| Every week | `docker compose ps`, `backups/backup.log`, `df -h` |
| Every month | On the laptop: `scripts/audit.sh` in the tools container, then an update (step 7), with `docker compose pull postgres redis` before the build |
| After a month without problems | `SECURE_HSTS_SECONDS=31536000` |
| Every three months | Rehearse a restore |
| Before April 2028 | Django 5.2 is no longer supported: move to 6.2 LTS |

`docker compose logs -f web clock proxy` shows the messages. Logs are limited to 30 MB per service and contain no visitor address. PostgreSQL 18 to 19 is not automatic: it needs a backup and a restore.

**Never run** `docker compose down -v`, `docker volume rm` or `docker system prune --volumes` on the server: they delete the data.
