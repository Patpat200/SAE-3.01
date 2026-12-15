# SAE-3.01

Le dépôt contient un [projet App Inventor](app/README-APP.md) et un site Django.
Le site du Raspberry Pi est accessible sur [lerb.freeboxos.fr](http://lerb.freeboxos.fr/).

## Architecture du projet

L'[architecture cible](docs/architecture.md) relie les prises ESP8266 au
Raspberry Pi par MQTT, avec Django pour les pages et formulaires. Le
[sujet](sujet/SAE301_Projet_PriseElectriqueWifi_FI_2026_27.pdf) reste la référence du projet.

- [Messages MQTT](docs/protocoles.md).
- [Validation selon le barème](docs/validation.md).
- [Serveur Django et logique du Pi](docs/serveur-django.md).
- [Infrastructure du Pi](docs/README.md).
- [Simulateur de prise MQTT](test/README.md).

Le serveur contient le tableau de bord et les formulaires, dont l'ajout des
prises par leur adresse MAC (sans passer par l'administration).
`manage.py run_iot` traite MQTT et les horaires ; `manage.py run_alertes`
envoie les alertes (mail, SMS Free, Pushbullet). L'application Android utilise
le même broker, en MQTT simple (`mqtt://`) ou TLS (`mqtts://`).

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

`runserver` démarre le serveur web et le service MQTT de développement.

Ouvre <http://127.0.0.1:8000/>. L’administration est sur
<http://127.0.0.1:8000/admin/>. Pour y accéder, crée un compte avec
`manage.py createsuperuser` en utilisant le même interpréteur Python.

Tu n’as aucune clé à configurer pour le développement. Django génère une clé
en mémoire au démarrage, donc un redémarrage peut fermer ta session.

## Déploiement sur le Raspberry Pi

Le [guide de déploiement](docs/deploiement.md) décrit la configuration de
Gunicorn, Nginx et du service systemd.

La [recette CdC2 à CdC5](docs/recette-cdc2-a-cdc5.md) couvre le broker,
l'application Android, le firmware et les alertes SMTP, Free Mobile et Pushbullet.
