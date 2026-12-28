# Mots en jeu

[English](README.md)

Un quiz de français en direct pour la classe, du niveau A1 au niveau B1. L'enseignant affiche les questions au grand écran. Les élèves répondent sur leur téléphone avec un code, sans compte.

![Le salon de l'enseignant, avec le code et les joueurs](static/img/aide/salon.webp)

- Parties en direct, seul ou en équipes, jusqu'à 200 joueurs
- Quatre types de questions : choix multiple, choix d'images, réponse écrite, mots à remettre dans l'ordre
- Banque de questions partagée, médiathèque, import CSV guidé
- Classes, rapports, export CSV et entraînement libre
- Peu de données personnelles : un prénom ou un pseudonyme, remplacé après 30 jours, même dans les sauvegardes. Aucun traceur, aucune requête vers un autre site
- Pages utilisables au clavier et contrôlées avec axe (WCAG 2.2 AA)

Responsable du site, conception et développement : Hossein Kazempour. Contact : [contact@motsenjeu.ch](mailto:contact@motsenjeu.ch).

## Essayer

Il faut [Docker](https://docs.docker.com/get-docker/) avec l'extension Compose.

```bash
git clone https://github.com/kazempour-dev/mots-en-jeu.git
cd mots-en-jeu
cp .env.example .env
docker compose up -d --build --wait
docker compose exec web python manage.py load_pictures
docker compose exec web python manage.py createsuperuser
```

Ouvrez http://localhost:8000 et connectez-vous. Le [guide d'installation](docs/installation.fr.md) explique chaque étape, les 30 questions d'exemple et l'essai avec un téléphone.

Les autres documents techniques sont en anglais, dans le dossier [docs](docs).

## Licence

Le code est un logiciel libre : [GNU Affero General Public License, version 3](LICENSE). Copyright (C) 2026 Hossein Kazempour.

Si vous modifiez le code et que d'autres personnes l'utilisent sur un site, vous devez leur proposer le code de votre version. Indiquez son adresse dans **Réglages du site → Identité et contact** : le lien se trouve en bas de chaque page.

Les images, les photos, la police et les questions ont leurs propres licences : voir [LICENSES.md](LICENSES.md). Ce dépôt contient 30 questions d'exemple, une par thème. La collection complète du site d'origine n'est pas incluse.
