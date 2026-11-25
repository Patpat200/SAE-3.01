# Serveur Django et MQTT

Django affiche les prises et traite les formulaires. Le service MQTT envoie
les commandes aux prises et enregistre leurs réponses. L'application mobile
utilise aussi MQTT. Il n'y a pas d'API HTTP.

## Démarrer le site

Depuis la racine du dépôt :

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r web/requirements.txt
cd web/myproject
../../.venv/bin/python manage.py migrate
../../.venv/bin/python manage.py createsuperuser
../../.venv/bin/python manage.py runserver
```

Ouvrir <http://127.0.0.1:8000/> et se connecter. Dans `/admin/`, ajouter les
prises et noter leurs identifiants de huit caractères. Reporter ces
identifiants dans le firmware pour utiliser les [topics MQTT](protocoles.md).
Le site permet de commander les relais et les LED, renommer les prises et
régler deux plages quotidiennes. Le lien « Actualiser les états » recharge
les dernières valeurs reçues. Une prise reste hors ligne tant qu'elle n'a
pas envoyé d'état.

Un compte ordinaire doit avoir les permissions `app.view_prise` pour lire
et `app.change_prise` pour commander. Le superutilisateur a déjà ces droits.

## Démarrer le service MQTT

Configurer les variables de [web/.env.example](../web/.env.example) dans le
shell. Ce fichier sert d'exemple et n'est pas chargé automatiquement.
Dans un autre terminal, depuis la racine :

```sh
export MQTT_HOST=192.168.1.50
export MQTT_USERNAME=sae301-pi
# Définir aussi MQTT_PASSWORD.
cd web/myproject
../../.venv/bin/python manage.py run_iot
```

Lancer une seule instance. La boucle lit MQTT, applique les horaires et
publie les commandes en attente. Une erreur réseau ou de base peut arrêter
le programme ; le service systemd fourni le redémarre. Il n'y a pas de
verrou de processus ou de reconnexion automatique dans le code Python.

Les états affichés viennent des prises. Une commande attend leur réponse
pendant trois secondes. Les plages utilisent l'heure de Paris et peuvent
passer par minuit. Une commande manuelle reste effective jusqu'à la
prochaine transition programmée.

## Broker et application mobile

Les exemples [Mosquitto](mosquitto.conf) et [ACL](mosquitto.acl) prévoient deux
listeners : TCP 1883 pour le Pi et les prises, WebSocket 9001 pour App Inventor.
Depuis la racine du dépôt, sur le Pi avec Mosquitto installé :

```sh
sudo cp docs/mosquitto.conf /etc/mosquitto/conf.d/sae301.conf
sudo cp docs/mosquitto.acl /etc/mosquitto/sae301.acl
sudo touch /etc/mosquitto/sae301.passwd
sudo mosquitto_passwd /etc/mosquitto/sae301.passwd sae301-pi
sudo mosquitto_passwd /etc/mosquitto/sae301.passwd sae301-mobile
sudo mosquitto_passwd /etc/mosquitto/sae301.passwd sae301-prises
sudo chown root:mosquitto /etc/mosquitto/sae301.passwd
sudo chmod 640 /etc/mosquitto/sae301.passwd
sudo systemctl restart mosquitto
```

Conserver un seul listener par port si une configuration existe déjà.
Le Pi utilise son compte `sae301-pi`, les prises `sae301-prises` et le
téléphone `sae301-mobile`. Les droits autorisent le téléphone à publier ses
demandes et à lire les états ; seul le Pi publie les commandes matérielles.
Ces comptes sont communs au groupe de TP.

Importer le [projet App Inventor](../app/README-APP.md) et saisir
`ws://<adresse-du-pi>:9001/mqtt` avec le compte mobile. Le broker doit prendre
en charge WebSocket, selon la
[configuration Mosquitto](https://mosquitto.org/man/mosquitto-conf-5.html).
Les exemples sont destinés au LAN ; utiliser WSS pour chiffrer le transport.

## Alertes facultatives

Régler un seuil sur la fiche de la prise et configurer les destinataires
mail/SMS dans l'environnement. Puis lancer, dans un autre terminal :

```sh
cd web/myproject
../../.venv/bin/python manage.py run_alertes
```

Cette boucle envoie les alertes sans bloquer MQTT. Chaque envoi est tenté
une fois : son résultat est enregistré comme envoyé ou en échec.
Les mails vont dans la console par défaut. Un SMTP réel et un modem Gammu
sont nécessaires aux envois réels. Sans destinataires, aucune notification
n'est créée. Le retour sous le seuil moins 2 °C ferme l'alerte.

Le déploiement reprend les chemins de [deploiement.md](deploiement.md).
Les unités [MQTT](sae301-iot.service) et [alertes](sae301-alertes.service)
utilisent la même base et le même environnement que le site.

## Vérifier le code

```sh
cd web/myproject
../../.venv/bin/python manage.py check
../../.venv/bin/python manage.py test app
```

Les tests couvrent les formulaires, les commandes MQTT du site et du mobile,
les retours d'état, les horaires et les alertes. Le pont mobile possède aussi
un test JavaScript. Les essais avec les prises et le téléphone réels restent
à faire. L'installation automatique des prises sera traitée ensuite.
