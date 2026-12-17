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
horaires, le bouton « toutes les prises » et les alertes.

## Prises et installation

Les prises s'identifient par leur adresse MAC : aucun jeton n'est nécessaire.
Suivre [le guide firmware](../firmware/README.md) pour le DS18B20, le portail
Wi-Fi, l'ajout depuis le site ou l'application, la conservation de
l'identifiant après coupure et l'appui long.

## Notifications Pushbullet

Pushbullet affiche sur le téléphone, même quand l'application de la prise est
fermée :

- l'alerte de dépassement de température ;
- chaque allumage et extinction d'une prise (« Bureau allumée (bouton de la
  prise) », « … (site ou application) », « … (plage horaire) »). Mettre
  `NOTIFIER_CHANGEMENT_ETAT=0` dans `/etc/sae301/alertes.env` pour les couper.

1. Créer un compte sur <https://www.pushbullet.com> et installer l'application
   **Pushbullet** sur le téléphone, connectée au même compte.
2. Sur le site Pushbullet : **Settings → Account → Create Access Token**.
   Copier le jeton (il commence par `o.`).
3. Sur le Pi, ajouter `PUSHBULLET_TOKEN=o.xxxxx` dans `/etc/sae301/alertes.env`,
   chargé par les deux services `sae301-iot` et `sae301-alertes`, puis les
   redémarrer.
4. Sur le site (**Limite de température**) ou dans l'application
   (**Modifier**), régler le **seuil de température** de la prise, puis tester avec `manage.py tester_alertes` ou en chauffant la sonde.

## Mail d'alerte avec Brevo

Le mail de dépassement de température part de `no-reply@gregos.org` par
l'API HTTP de Brevo (pas de SMTP à configurer).

1. Dans Brevo : **Senders, Domains & Dedicated IPs → Domains**, vérifier et
   authentifier le domaine `gregos.org` (enregistrements DNS DKIM/DMARC
   fournis par Brevo). Sans cela, Brevo refuse ou classe en spam.
2. **SMTP & API → API Keys → Generate a new API key**. La clé commence par
   `xkeysib-`. Ne jamais la mettre dans Git.
3. Sur le Pi, dans `/etc/sae301/alertes.env` :

   ```ini
   BREVO_API_KEY=xkeysib-xxxxx
   DEFAULT_FROM_EMAIL=no-reply@gregos.org
   ALERT_EMAIL_TO=adresse1@exemple.fr,adresse2@exemple.fr
   ```

4. Redémarrer `sae301-iot` et `sae301-alertes`, puis tester avec
   `manage.py tester_alertes mail`.

Quand `BREVO_API_KEY` est vide, l'envoi utilise le serveur SMTP ci-dessous.

## Mail et SMS Free

Activer **Notifications par SMS** dans [l'Espace Abonné Mobile Free](https://assistance.free.fr/articles/1907).
Le SMS arrive sur la ligne Free associée à la clé, sans numéro destinataire
à renseigner. Utiliser l'identifiant de la ligne et la clé de notification,
séparée du mot de passe de l'espace abonné.

Sur le Pi, créer `/etc/sae301/alertes.env` lisible par root uniquement :

```ini
FREE_MOBILE_SMS_USER=
FREE_MOBILE_SMS_KEY=
PUSHBULLET_TOKEN=
NOTIFIER_CHANGEMENT_ETAT=1
BREVO_API_KEY=
MAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_TLS=1
DEFAULT_FROM_EMAIL=no-reply@gregos.org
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
