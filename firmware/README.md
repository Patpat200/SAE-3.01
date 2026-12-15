# Firmware de la prise ESP8266

Le dossier `PriseWifi` contient le sketch pour le module ESP-12F du schéma
EasyEDA. Il gère le bouton, le relais, la LED témoin (elle suit le relais),
le DS18B20 et les échanges MQTT. La prise est identifiée par son adresse MAC.

| Fonction | PCB (par défaut) | Banc Feather HUZZAH |
|---|---|---|
| Relais | GPIO14 | GPIO14 |
| LED témoin | GPIO13 | GPIO5 |
| DS18B20 | GPIO12 | GPIO4 |
| Bouton actif à l'état bas | GPIO0 | GPIO13 |

Installer le cœur Arduino ESP8266 3.1.2 et les bibliothèques WiFiManager 2.0.17,
PubSubClient 2.8, OneWire 2.3.8, DallasTemperature 4.0.6 et ArduinoJson 6.21.5.
Le profil Arduino CLI est `esp8266:esp8266:generic`. Choisir un partitionnement
avec LittleFS adapté à la taille réelle de la flash.

Copier `PriseWifi/config.example.h` vers `PriseWifi/sae301_config.h` et compléter :

- L'adresse et le port du broker (`130.61.213.241`, `20082` par défaut) et,
  si le broker en demande un, le compte MQTT des prises.
- `TRUSTED_CA` vide pour du MQTT simple ; pour MQTT/TLS, le certificat racine
  PEM du broker et le port TLS.
- Un mot de passe de huit caractères ou plus pour le point d'accès de la prise.
- Sur le banc Feather HUZZAH, décommenter les trois lignes `BROCHE_…`.

```sh
arduino-cli compile --fqbn esp8266:esp8266:generic firmware/PriseWifi
```

Sans configuration réseau valide le firmware reste en mode local. Pour les
essais matériels, commencer sur un banc basse tension, sans secteur.

## Première mise en service

1. Rejoindre le Wi-Fi `SAE301-…` de la prise. Le portail s'ouvre après environ
   quinze secondes sans connexion à un réseau enregistré.
2. Choisir le réseau et enregistrer son mot de passe. La prise rejoint le
   réseau, synchronise son horloge et publie ses états sur MQTT avec sa MAC.
3. Sur le site (« Ajouter une prise ») ou dans l'application (« Ajouter la
   prise »), la MAC apparaît : lui donner un nom. Django crée la fiche avec un
   identifiant à huit caractères et l'envoie à la prise, qui le garde dans LittleFS
   (affiché au démarrage dans le moniteur série).
4. Couper puis rétablir l'alimentation : la prise retrouve sa fiche et son
   identifiant. Un appui court change le relais (la LED suit). Le DS18B20 absent
   est affiché comme température inconnue.
5. Pour réinstaller, maintenir le bouton cinq secondes, puis le relâcher.
   Le relais est coupé, la prise publie `reset`, efface le Wi-Fi et son
   identifiant. Django la retire ; elle redevient « détectée » et recevra un
   nouvel identifiant à son prochain ajout.
