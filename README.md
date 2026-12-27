# ZENOBEGLOBE Formation

Socle initial de la plateforme de formation, construit avec Django.

## Démarrage local

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
py -m pip install -r requirements\base.txt
py manage.py makemigrations accounts
py manage.py migrate
py manage.py createsuperuser
py manage.py runserver
```

L’administration est disponible sur `/admin/`. Le modèle `accounts.User` est personnalisé dès le départ pour permettre l’ajout des rôles et profils liés à l’apprentissage.

La configuration charge les variables du fichier `.env`. `DATABASE_URL` permet de relier PostgreSQL ; sans cette variable, SQLite est utilisé pour le développement local. Avant de lancer le serveur, adapte les identifiants PostgreSQL de `.env` ou retire `DATABASE_URL` pour utiliser SQLite.

Les paramètres de production sont séparés dans `config.settings.production`. Tailwind et l’interface publique seront ajoutés dans l’étape de conception du frontend.
