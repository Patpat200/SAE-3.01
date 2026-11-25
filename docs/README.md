# Infrastructure du Raspberry Pi

Ce dossier accueillera les configurations de services. Le
[guide existant](deploiement.md) couvre actuellement Gunicorn et Nginx
en HTTP ; HTTPS, Mosquitto et le service IoT restent à ajouter.

## Services prévus

| Service | Accès | Rôle |
| --- | --- | --- |
| `nginx` | TCP 443 ; TCP 80 pour redirection et certificat | HTTPS et fichiers statiques. |
| `sae301-gunicorn` | `127.0.0.1:8001` | Application Django existante. |
| `mosquitto` | TCP 1883 sur le LAN pour le TP ; TLS 8883 si activé | Broker privé pour les prises et le service IoT. |
| `sae301-iot` | Connexion sortante au broker | Future commande `manage.py run_iot`, un seul processus. |
| SMTP et SMS | Sortant, ou modem local | Envois déclenchés par les événements de température. |

Le broker LAN n'est pas redirigé sur Internet. Un mot de passe MQTT sans TLS
ne chiffre pas les échanges ; pour chiffrer ce segment, configurer TLS sur
Mosquitto et vérifier le certificat dans le firmware. L'authentification,
les ACL et TLS sont décrits dans la
[documentation officielle Mosquitto](https://mosquitto.org/man/mosquitto-conf-5.html).

Pour le premier TP, prévoir un compte MQTT pour le service Pi et un compte
pour les firmwares, avec accès limité aux topics du projet et accès anonyme
refusé. Un compte commun aux firmwares ne les isole pas entre eux ; des
comptes et ACL par prise pourront être ajoutés ensuite.

## Fichiers à ajouter lors de l'implémentation

- `systemd/sae301-iot.service` : démarrage après réseau et broker, redémarrage
  en cas d'échec, même accès à la base que le site.
- `mosquitto/sae301.conf` et fichier d'ACL : listener LAN explicite,
  authentification et droits sur les topics.
- Configuration Nginx HTTPS et renouvellement du certificat.
- Exemple de variables d'environnement, sans secrets réels.

Les secrets de production restent sous `/etc/sae301/`, la base sous
`/var/lib/sae301/`, comme dans le déploiement existant. Le service IoT et
Gunicorn partagent la même configuration de base et de fuseau horaire.
Au démarrage du service, les anciennes commandes expirées sont clôturées et
les prises doivent renvoyer un état frais.

Pour les SMS, choisir au moment de l'intégration un modem/SIM avec Gammu
ou un fournisseur HTTP selon le matériel et les comptes disponibles.
Une simulation d'envoi ne valide pas la réception réelle prévue au CdC4.
