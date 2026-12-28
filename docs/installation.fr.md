# Installation sur un ordinateur

[English](installation.md)

Pour essayer le site ou modifier son code. Pour l'ouvrir à une école, lisez [deployment.md](deployment.md) (en anglais).

## 1. Préparer

Installez [Docker Desktop](https://docs.docker.com/get-docker/) (Windows, macOS) ou Docker Engine avec l'extension Compose (Linux), et Git. Prévoyez environ 4 Go sur le disque. Les ports 8000 et 8025 doivent être libres.

## 2. Démarrer le site

```bash
git clone https://github.com/kazempour-dev/mots-en-jeu.git
cd mots-en-jeu
cp .env.example .env
docker compose up -d --build --wait
```

Le premier démarrage télécharge et prépare tout. Il dure quelques minutes.

## 3. Créer votre compte

```bash
docker compose exec web python manage.py createsuperuser
```

La commande demande une adresse e-mail, un nom et un mot de passe d'au moins 10 caractères. Ce compte est administrateur.

## 4. Ajouter les images et les 30 questions d'exemple

```bash
docker compose exec web python manage.py load_pictures
```

Ouvrez ensuite http://localhost:8000 et connectez-vous dans **Espace enseignant** :

1. **Questions → Importer** : choisissez `content/sample-questions.csv`, puis **Vérifier le fichier**. Cochez **Publier directement**, puis **Importer 30 questions**.
2. **Réglages du site** : écrivez le nom de votre site et complétez les parties marquées **À compléter**.
3. **Tableau de bord** montre vos premiers pas : une classe, un quiz, un essai, une partie. **Aide** les explique avec des images.

## Adresses

| Adresse | Contenu |
|---|---|
| http://localhost:8000 | Le site |
| http://localhost:8025 | Boîte de test : tous les e-mails envoyés par le site restent ici |

## Jouer avec un téléphone sur le même Wi-Fi

Seulement sur un réseau de confiance. Cherchez l'adresse de l'ordinateur (`hostname -I` sur Linux, `ipconfig` sur Windows), puis modifiez `.env`, ici pour `192.168.1.20` :

```
WEB_BIND=0.0.0.0
ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.20
PUBLIC_BASE_URL=http://192.168.1.20:8000
```

Lancez `docker compose up -d`, puis ouvrez le site avec cette nouvelle adresse, aussi sur l'ordinateur.

## Arrêter, mettre à jour, supprimer

```bash
docker compose stop                                # arrête, garde les données
git pull && docker compose up -d --build --wait    # nouvelle version
docker compose down -v                             # supprime le site ET toutes ses données
```

## Si quelque chose ne marche pas

| Problème | Réponse |
|---|---|
| `port is already allocated` | Un autre programme utilise le port 8000 ou 8025. Arrêtez-le, puis recommencez |
| La page ne s'ouvre pas | `docker compose ps`, puis `docker compose logs web` |
| Une question ne se ferme jamais | `docker compose logs clock`, puis `docker compose restart clock` |
| `image : … n'est pas dans la médiathèque` pendant l'import | Lancez d'abord `load_pictures` (étape 4) |
| Erreurs de permission sur Linux | Les conteneurs travaillent avec l'utilisateur 1000 : le dossier doit lui appartenir (`id -u`) |
