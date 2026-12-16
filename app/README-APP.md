# Application mobile MQTT/TCP

Le projet `PriseWifiSAE301.aia` utilise une connexion MQTT native Android.

## Importer et connecter l'application

Au lancement, l'application demande un identifiant : `admin` / `admin`.
C'est un simple verrou d'écran (le mot de passe est dans les blocs
`SeConnecter.Click`) : la sécurité réelle reste celle du broker MQTT.

1. Importer `app/PriseWifiSAE301.aia` dans
   [MIT App Inventor](https://ai2.appinventor.mit.edu/).
2. Ouvrir **Connect → AI Companion** et scanner le QR code sur Android.
   Après le remplacement d'une ancienne version du projet, reconnecter
   Companion pour charger l'extension native incluse.
3. Dans **Réglages et connexion**, saisir l'adresse du broker :
   `mqtt://130.61.213.241:20082/` (MQTT simple) ou `mqtts://hote:8883/` (TLS,
   avec un certificat reconnu par Android).
4. Si le broker demande un compte, renseigner **Utilisateur MQTT** et
   **Mot de passe MQTT** (par exemple `sae301-mobile`). Sinon, laisser vide.
5. La connexion démarre à l’ouverture de l’application. Après avoir modifié les
   réglages, appuyer sur **Connecter au broker MQTT**.

Le service `run_iot` du Raspberry Pi doit utiliser le même broker et gérer
les topics mobiles ci-dessous. Le mot de passe n'est pas conservé dans
TinyDB. L'adresse et l'utilisateur peuvent être mémorisés.

Le client utilise TCP pour `mqtt://` et TLS pour `mqtts://`. L'URL peut être
saisie sans le `/` final. Un utilisateur saisi sans mot de passe est refusé.

## Configuration des prises

Les cartes affichent les deux premières prises ; **Choisir une prise** donne
accès aux suivantes. Quand une nouvelle prise est branchée et connectée au
Wi-Fi, le bloc **Nouvelle prise détectée** apparaît : saisir un nom, puis
**Ajouter la prise** et choisir son adresse MAC. Aucun passage par
l'administration Django n'est nécessaire.

La LED d'une prise est un témoin de son relais : elle n'est plus commandable.
Le bouton **Toutes les prises** allume ou éteint toutes les prises en ligne
(CdC3.1). Les alertes de température arrivent aussi par Pushbullet, même
application fermée.

## Topics utilisés

| Topic | Utilisation |
| --- | --- |
| `sae301/mobile/etat` | États partagés des prises, reçus par l'app. |
| `sae301/mobile/<client_id>/commande` | Demandes de l'app au Pi. |
| `sae301/mobile/<client_id>/retour` | Réponses du Pi à cette app. |

L'extension génère un identifiant MQTT unique pour le téléphone. Le Pi
reçoit les demandes et renvoie les états après confirmation par les prises.
Les états partagés actualisent l'affichage même pendant une commande.
La réponse sur le topic privé `retour` termine la commande. Une absence de réponse du Pi est signalée après
cinq secondes. Les mises à jour périodiques restent espacées de trois secondes.

**Déconnecter** ferme la connexion MQTT.

## Sources et reconstruction

- `src/Screen1.scm` contient les composants de l'interface App Inventor.
- `src/Screen1.bky` contient les blocs, dont `PontMqtt`, `ConnecterMqtt`,
  `PublierMqtt`, `FermerMqtt`, `MqttTick` et les événements natifs.
- `extensions/` contient **UrsPahoMqttClient 1.1.0** et sa provenance.
- `packager.py` assemble les sources et l'extension dans le `.aia`.

L'extension est déjà embarquée dans le projet. Sa
[documentation officielle](https://www.ullisroboterseite.de/android-AI2-PahoMQTT-en.html)
décrit TLS, les propriétés et les événements utilisés.

Après une modification des sources, reconstruire depuis la racine :

```sh
python3 app/packager.py
```

Si les blocs ou l'interface sont modifiés directement dans App Inventor,
exporter le `.aia` et reporter ses fichiers `Screen1.scm` et `Screen1.bky`
dans `app/src/` avant de reconstruire.

## Vérification

```sh
python3 -m unittest discover -s app -p 'test_*.py' -v
```

Ces tests exécutent les blocs du raccordement avec des composants Android
remplacés par des doubles. Ils vérifient la validation des adresses, la
connexion, les topics, les retours privés, les délais, la déconnexion et
l'intégration exacte de l'extension dans l'archive.

La bibliothèque Java embarquée a aussi été testée contre le broker réel.
L'import du projet, la compilation APK et l'utilisation sur un téléphone
restent à vérifier avec App Inventor et AI Companion.
