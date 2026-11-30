# Raspberry Pi

Le [guide du serveur](serveur-django.md) explique comment lancer Django,
MQTT et les alertes. L'[architecture](architecture.md) présente les fichiers
et le [protocole](protocoles.md) définit les messages des prises.

## Services

| Service | Rôle |
| --- | --- |
| Nginx et Gunicorn | Pages Django, connexion et administration. |
| Mosquitto privé | Transport des commandes et des états. |
| App Inventor | Connexion MQTT au même broker, via MQTT/TCP sur le port 20082 par défaut. |
| `manage.py run_iot` | Traitement MQTT et horaires. |
| `manage.py run_alertes` | Envoi facultatif des mails et SMS. |

Les fichiers [sae301-iot.service](sae301-iot.service) et
[sae301-alertes.service](sae301-alertes.service) reprennent les chemins du
[déploiement existant](deploiement.md). Ils partagent la base sous
`/var/lib/sae301/` et les paramètres sous `/etc/sae301/`.
Les exemples [Mosquitto](mosquitto.conf) et [ACL](mosquitto.acl) sont fournis.
Le broker reste sur le réseau local ; HTTPS/WSS reste à configurer pour un
accès chiffré depuis l'extérieur.
