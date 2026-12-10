# Serveur Django et MQTT

Django affiche les prises et traite les formulaires. Le service MQTT envoie
les commandes aux prises et enregistre leurs réponses. L'application mobile
utilise aussi MQTT. Le firmware enregistre une nouvelle prise via HTTPS.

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

Ouvrir <http://127.0.0.1:8000/> et se connecter. Dans **Administration → Prises**,
renseigner le nom et l’identifiant MQTT de chaque prise. L’identifiant doit
correspondre aux huit caractères utilisés par son firmware dans le
[topic MQTT](protocoles.md). La première prise utilise `104BB88E`. La fiche
Prise 2 est à renseigner avec l’identifiant de son matériel.
Le site permet de commander les relais et les LED, renommer les prises et
régler deux plages quotidiennes. Le lien « Actualiser les états » recharge
les dernières valeurs reçues. Une prise reste hors ligne tant qu'elle n'a
pas envoyé d'état.

Un compte ordinaire doit avoir les permissions `app.view_prise` pour lire
et `app.change_prise` pour commander. Le superutilisateur a déjà ces droits.

## Démarrer le service MQTT

Configurer les variables de [web/.env.example](../web/.env.example) dans le
shell. Ce fichier sert d'exemple et n'est pas chargé automatiquement.
En développement, `manage.py runserver` démarre le service MQTT avec le site.
Un arrêt avec Ctrl+C arrête les deux. Pour utiliser un service MQTT déjà lancé,
démarrer le site avec `manage.py runserver --sans-iot`. En déploiement,
`manage.py run_iot` reste la commande du service systemd.

Django et l'application mobile utilisent par défaut `mqtt://130.61.213.241:20082`.
Si un fichier d'environnement redéfinit `MQTT_HOST` ou `MQTT_PORT`, vérifier
qu'il indique le même broker que le téléphone. Le site et `run_iot` doivent
aussi utiliser la même base Django (`DJANGO_DB_PATH`).

Lancer une seule instance. La boucle lit MQTT, applique les horaires et
publie les commandes en attente. En cas de coupure MQTT, le service indique
l’erreur dans le terminal et retente la connexion après cinq secondes.
Le service systemd fourni redémarre aussi le processus après un arrêt inattendu.

Les états affichés viennent des prises. Une commande attend leur réponse
pendant trois secondes. Les plages utilisent l'heure de Paris et peuvent
passer par minuit. Une commande manuelle reste effective jusqu'à la
prochaine transition programmée.

## Broker local facultatif

Les exemples [Mosquitto](mosquitto.conf) et [ACL](mosquitto.acl) permettent
d'utiliser un broker privé en MQTT/TCP sur le port 1883.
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
`mqtt://<adresse-du-pi>:1883/` avec le compte mobile. Configurer les variables
`MQTT_HOST`, `MQTT_PORT`, `MQTT_USERNAME` et `MQTT_PASSWORD` pour `run_iot`.

## Alertes facultatives

Régler un seuil sur la fiche de la prise et configurer les destinataires
mail/SMS dans l'environnement. Puis lancer, dans un autre terminal :

```sh
cd web/myproject
../../.venv/bin/python manage.py run_alertes
```

Cette boucle envoie les alertes sans bloquer MQTT. Chaque envoi est tenté
une fois : son résultat est enregistré comme envoyé ou en échec.
Les mails vont dans la console par défaut. Pour les livraisons réelles,
configurer SMTP et la clé Free Mobile selon la
[recette CdC2 à CdC5](recette-cdc2-a-cdc5.md). Le retour sous le seuil
moins 2 °C ferme l'alerte.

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
les retours d'état, les horaires, l'installation et les alertes. Les blocs
Android ont leurs propres tests Python. La
[recette CdC2 à CdC5](recette-cdc2-a-cdc5.md) décrit les essais physiques restant à faire.
