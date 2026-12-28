# Installation on a computer

[Français](installation.fr.md)

To try the site or change its code. To open it to a school, read [deployment.md](deployment.md).

## 1. Prepare

Install [Docker Desktop](https://docs.docker.com/get-docker/) (Windows, macOS) or Docker Engine with the Compose plugin (Linux), and Git. Allow about 4 GB of disk space. Ports 8000 and 8025 must be free.

## 2. Start the site

```bash
git clone https://github.com/kazempour-dev/mots-en-jeu.git
cd mots-en-jeu
cp .env.example .env
docker compose up -d --build --wait
```

The first start downloads and builds everything, so it takes a few minutes.

## 3. Create your account

```bash
docker compose exec web python manage.py createsuperuser
```

It asks for an email address, a name and a password of at least 10 characters. This account is an administrator.

## 4. Add the pictures and the 30 sample questions

```bash
docker compose exec web python manage.py load_pictures
```

Then open http://localhost:8000 and sign in under **Espace enseignant**:

1. **Questions → Importer**, choose `content/sample-questions.csv`, then **Vérifier le fichier**. Tick **Publier directement**, then **Importer 30 questions**.
2. **Réglages du site**: write the name of your site and complete the parts marked **À compléter**.
3. **Tableau de bord** shows your first steps: a class, a quiz, a test, a game. **Aide** explains them with pictures.

## Addresses

| Address | Content |
|---|---|
| http://localhost:8000 | The site |
| http://localhost:8025 | Test mailbox: every email sent by the site stays here |

## Play with a phone on the same Wi-Fi

Only on a network that you trust. Find the address of the computer (`hostname -I` on Linux, `ipconfig` on Windows), then change `.env`, here for `192.168.1.20`:

```
WEB_BIND=0.0.0.0
ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.20
PUBLIC_BASE_URL=http://192.168.1.20:8000
```

Run `docker compose up -d`, and open the site with this new address, also on the computer.

## Stop, update, remove

```bash
docker compose stop                                # stops, keeps the data
git pull && docker compose up -d --build --wait    # new version
docker compose down -v                             # deletes the site AND all its data
```

## If something does not work

| Problem | Answer |
|---|---|
| `port is already allocated` | Another program uses port 8000 or 8025. Stop it, then start again |
| The page does not open | `docker compose ps`, then `docker compose logs web` |
| A question never closes | `docker compose logs clock`, then `docker compose restart clock` |
| `image : … n'est pas dans la médiathèque` during the import | Run `load_pictures` first (step 4) |
| Permission errors on Linux | The containers work as user 1000: the folder must belong to the user with this number (`id -u`) |
