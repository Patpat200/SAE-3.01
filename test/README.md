# Prise virtuelle ESP32

`prise_virtuelle.py` lance une prise avec une interface dans le navigateur de
la machine qui l'exécute. Elle simule le relais, la LED et la sonde de
température de la prise, avec le [protocole MQTT du projet](../docs/protocoles.md).
Le broker par défaut est **130.61.213.241:20082**.

La sortie affiche **ALLUMÉE** ou **ÉTEINTE** en grand. Les boutons de cette
interface simulent le bouton physique et la LED. Le champ de température
permet de tester la sonde et les alertes. Les commandes reçues depuis Django
actualisent aussi l'interface automatiquement.

## Lancer sur Mac ou Linux

Depuis la racine du dépôt, avec Python 3.10 ou plus récent :

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r test/requirements.txt
.venv/bin/python test/prise_virtuelle.py --mac 60:01:94:25:90:FD
```

Si `.venv` existe déjà, utilise directement ses commandes Python. Le
navigateur s'ouvre sur une adresse locale affichée dans le terminal.

## Lancer sous Windows

Depuis la racine du dépôt, dans PowerShell :

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r test/requirements.txt
.\.venv\Scripts\python.exe test/prise_virtuelle.py --mac 60:01:94:25:90:FD
```

Le dossier `test` peut aussi être copié seul sur une autre machine. Dans ce
cas, place-toi dans ce dossier et retire `test/` devant les noms de fichiers
dans les commandes. Seul `paho-mqtt==2.1.0` est nécessaire au simulateur.

## Relier la prise au site

`--mac` est l'adresse MAC simulée de la prise. Au lancement, elle apparaît sur
le site dans **Ajouter une prise** (et dans l'application) : donne-lui un nom,
le serveur lui envoie son identifiant à huit caractères. Pour simuler deux
prises, lance deux simulateurs avec deux MAC différentes.

Lance une seule simulation par adresse MAC. Pour déplacer une simulation
vers une autre machine, arrête son ancien processus. Sur le Pi, l'ancienne
simulation de `104BB88E` se contrôle avec :

```sh
sudo systemctl disable --now sae301-simulateur
```

Le service `sae301-iot` doit rester actif sur le Pi. Il fait le lien entre
Django et le broker, même lorsque le simulateur tourne sur le Mac ou ailleurs.
Son fichier `/etc/sae301/iot.env` contient les réglages suivants :

```ini
MQTT_HOST=130.61.213.241
MQTT_PORT=20082
MQTT_USERNAME=
MQTT_PASSWORD=
MQTT_CA_FILE=
MQTT_CLIENT_ID=sae301-pi-104BB88E
```

La même base SQLite doit être utilisée par ce service et par Gunicorn.
Le service est décrit dans [le guide du serveur](../docs/serveur-django.md).
L'interface locale du simulateur est accessible uniquement sur la machine
qui l'exécute. Le site Django reçoit ses états par le broker.

## Utilisation

- **Allumer / Éteindre** change le relais et publie le nouvel état.
- La LED est un témoin : elle suit le relais.
- **Appui long (reset)** simule les 5 s sur le bouton : la prise quitte le
  système et redevient « détectée ».
- **Appliquer** envoie la température choisie. Un seuil d'alerte doit être
  configuré dans Django pour déclencher une alerte.
- **Débrancher la sonde** publie une température inconnue.
- Les boutons du tableau de bord Django commandent cette même prise virtuelle.

Pour arrêter la prise, fais **Ctrl+C dans son terminal**. Fermer l'onglet du
navigateur laisse le programme tourner. L'arrêt publie `offline` et une
coupure brutale déclenche le Last Will. Relance le programme si le broker
est interrompu.

## Options et mode terminal

Pour fixer le port de l'interface locale ou changer de broker :

```sh
.venv/bin/python test/prise_virtuelle.py --mac 60:01:94:25:90:FD --host 130.61.213.241 --port 20082 --port-interface 8765
```

`--sans-navigateur` affiche l'adresse sans ouvrir un onglet. Sans
`--port-interface`, un port libre est choisi automatiquement.

Le mode terminal seul reste disponible :

```sh
.venv/bin/python test/simulateur_prise.py --mac 60:01:94:25:90:FD
```

Il accepte `bouton`, `relais on`, `relais off`, `reset`,
`temperature 45`, `temperature inconnu`, `etat` et `quitter`.
`--sans-console` permet une exécution en arrière-plan.

Les variables `MQTT_HOST`, `MQTT_PORT`, `MQTT_USERNAME`, `MQTT_PASSWORD` et
`MQTT_CA_FILE` peuvent compléter ou remplacer la configuration du broker.
Le fichier `.env` n'est pas chargé automatiquement. Les détails de la
connexion sont documentés dans [Paho MQTT](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html).
