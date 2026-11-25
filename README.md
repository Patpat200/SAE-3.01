# SAE-3.01

Le dépôt contient un [projet App Inventor](app/README-APP.md) et un site Django.
Le site du Raspberry Pi est accessible sur [lerb.freeboxos.fr](http://lerb.freeboxos.fr/).

## Architecture du projet

L'[architecture cible](docs/architecture.md) relie les prises ESP8266 au
Raspberry Pi par MQTT, avec Django pour le site et l'API Android. Elle couvre
les cinq cahiers des charges du [sujet](sujet/SAE301_Projet_PriseElectriqueWifi_FI_2026_27.pdf).

- [Protocoles HTTP et MQTT](docs/protocoles.md).
- [Validation selon le barème](docs/validation.md).
- [Firmware](firmware/README.md), [électronique](hardware/README.md) et
  [infrastructure du Pi](docs/README.md).

Le site contient actuellement une page d'accueil Django et l'application
Android possède un mode démo. L'API, le service IoT et le firmware décrits dans
l'architecture restent à implémenter.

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
