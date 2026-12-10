# Firmware de la prise ESP8266

Le dossier `PriseWifi` contient le sketch pour le module ESP-12F du schéma
EasyEDA. Il gère le bouton, le relais, la LED, le DS18B20 et les échanges MQTT.

| Fonction | Broche ESP8266 |
|---|---|
| Relais | GPIO14 |
| LED | GPIO13 |
| DS18B20 | GPIO12 |
| Bouton actif à l'état bas | GPIO0 |

Installer le cœur Arduino ESP8266 3.1.2 et les bibliothèques WiFiManager 2.0.17,
PubSubClient 2.8, OneWire 2.3.8, DallasTemperature 4.0.6 et ArduinoJson 6.21.5.
Le profil Arduino CLI est `esp8266:esp8266:generic`. Choisir un partitionnement
avec LittleFS adapté à la taille réelle de la flash.

Copier `PriseWifi/config.example.h` vers `PriseWifi/sae301_config.h` et compléter :

- L'URL HTTPS de Django et le même jeton que `PRISE_INSTALLATION_TOKEN` sur
  Gunicorn.
- L'adresse et le compte MQTT dédié aux prises. Le broker doit accepter MQTT
  avec TLS, et son nom d'hôte doit correspondre au certificat.
- Les certificats racines PEM de Django et du broker, au besoin concaténés
  dans `TRUSTED_CA`.
- Un mot de passe de huit caractères ou plus pour le point d'accès de la prise.

```sh
arduino-cli compile --fqbn esp8266:esp8266:generic firmware/PriseWifi
```

Sans configuration réseau valide le firmware reste en mode local. Pour les
essais matériels, commencer sur un banc basse tension, sans secteur.

## Première mise en service

1. Rejoindre le Wi-Fi `SAE301-…` de la prise. Le portail s'ouvre après environ
   quinze secondes sans connexion à un réseau enregistré.
2. Choisir le réseau et enregistrer son mot de passe. La prise rejoint le
   réseau en station, synchronise son horloge et contacte Django en HTTPS.
3. Django associe un nouvel identifiant à huit chiffres hexadécimaux à cette
   demande. Un renvoi de la même demande retourne le même identifiant. La
   prise le conserve dans LittleFS, puis publie ses états sur MQTT.
4. Couper puis rétablir l'alimentation et vérifier que le même identifiant
   apparaît dans Django. En mode normal, un appui court change le relais et
   sa LED. Le DS18B20 absent est affiché comme température inconnue.
5. Pour réinstaller, maintenir le bouton cinq secondes, puis le relâcher.
   Le relais est coupé et la prise efface le Wi-Fi et l'identifiant local. Au
   prochain enrôlement, Django attribue un nouvel identifiant. L'ancienne
   fiche reste en base et peut être désactivée dans Django.
