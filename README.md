# SAE-3.01

Le dépôt contient un [projet App Inventor](app/README-APP.md) et un site Django.
Le site du Raspberry Pi est accessible sur [lerb.freeboxos.fr](http://lerb.freeboxos.fr/).

## Lancer Django après un clone

Installe Python 3.13 ou une version plus récente compatible avec Django, puis
exécute ces commandes à la racine du dépôt.

Sur Linux ou macOS :

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r web/requirements.txt
cd web/myproject
../../.venv/bin/python manage.py migrate
../../.venv/bin/python manage.py runserver
```

Sur Windows avec PowerShell :

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r web/requirements.txt
cd web/myproject
..\..\.venv\Scripts\python.exe manage.py migrate
..\..\.venv\Scripts\python.exe manage.py runserver
```

Ouvre <http://127.0.0.1:8000/>. L’administration est sur
<http://127.0.0.1:8000/admin/>. Pour y accéder, crée un compte avec
`manage.py createsuperuser` en utilisant le même interpréteur Python.

Tu n’as aucune clé à configurer pour le développement. Django génère une clé
en mémoire au démarrage, donc un redémarrage peut fermer ta session.

## Déploiement sur le Raspberry Pi

Le [guide de déploiement](docs/deploiement.md) décrit la configuration de
Gunicorn, Nginx et du service systemd.
