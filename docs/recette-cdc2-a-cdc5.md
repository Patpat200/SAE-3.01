# Mise en service et recette des CdC2 à CdC5

## Broker sécurisé et téléphone Android

Sur l'hôte du broker, utiliser [la configuration Mosquitto TLS](mosquitto-tls.conf.example)
avec [les ACL](mosquitto.acl), un certificat et une clé lisibles par Mosquitto.
Créer trois comptes distincts avec `mosquitto_passwd` pour le Pi, l'app et
les prises. Vérifier la configuration et retirer les listeners en clair
exposés sur Internet. Le certificat présenté doit inclure le nom du broker
et être accepté par le téléphone.

Renseigner dans `/etc/sae301/iot.env` sur le Pi le nom d'hôte, le port TLS,
le compte du Pi et `MQTT_CA_FILE` avec le fichier CA correspondant. Importer
le projet [.aia](../app/PriseWifiSAE301.aia), compiler l'APK, puis se connecter
avec le compte Android. Tester un mot de passe incorrect, puis le bon.
Vérifier sur deux prises les commandes, les retours du bouton, les deux plages
horaires, les LED collectives et les alertes dans l'app ouverte.

## Prises et installation

Définir un jeton aléatoire `PRISE_INSTALLATION_TOKEN` dans l'environnement
privé de Gunicorn. L'installation exige HTTPS et le même jeton côté firmware.
Suivre [le guide firmware](../firmware/README.md) pour le DS18B20, le portail
Wi-Fi, la conservation de l'identifiant après coupure et l'appui long.

## Mail et SMS Free

Activer **Notifications par SMS** dans [l'Espace Abonné Mobile Free](https://assistance.free.fr/articles/1907).
Le SMS arrive sur la ligne Free associée à la clé, sans numéro destinataire
à renseigner. Utiliser l'identifiant de la ligne et la clé de notification,
séparée du mot de passe de l'espace abonné.

Sur le Pi, créer `/etc/sae301/alertes.env` lisible par root uniquement :

```ini
FREE_MOBILE_SMS_USER=
FREE_MOBILE_SMS_KEY=
MAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_TLS=1
DEFAULT_FROM_EMAIL=
ALERT_EMAIL_TO=
```

Installer les deux unités [MQTT](sae301-iot.service) et [alertes](sae301-alertes.service)
dans systemd, recharger systemd, puis démarrer les deux services. Le Pi doit
charger le fichier d'alertes dans les deux unités : le service IoT met l'envoi
en file et le service d'alertes l'expédie.

Pour envoyer un SMS de test depuis le Pi une fois les réglages chargés :

```sh
sudo sh -c '
    set -a
    . /etc/sae301/gunicorn.env
    . /etc/sae301/alertes.env
    set +a
    cd /opt/SAE-3.01/web/myproject
    exec sudo -E -u sae301-web ../venv/bin/python manage.py tester_alertes "$1"
' sh sms
```

Remplacer `sms` par `mail` pour tester le courrier. Vérifier la réception,
puis faire franchir le seuil d'une prise de test et contrôler le journal
Django. Chaque canal n'envoie qu'une fois par épisode.
