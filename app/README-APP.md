# Application mobile MQTT

Le projet `PriseWifiSAE301.aia` conserve l'interface et le mode démo.
En mode réel, il communique avec le Raspberry Pi par MQTT sur WebSocket,
sur le même broker que les prises. Aucun appel à une API HTTP n'est utilisé.

## Essayer l'application

1. Importer le `.aia` dans [MIT App Inventor](https://ai2.appinventor.mit.edu/).
2. Ouvrir **Connect → AI Companion** et scanner le QR code sur Android.
3. Essayer les boutons et les deux plages en mode démo.
4. Dans **Réglages et connexion**, saisir le broker, par exemple
   `ws://192.168.1.50:9001/mqtt`, l'utilisateur `sae301-mobile` et le mot de passe
   configuré sur Mosquitto.
5. Appuyer sur **Connecter au broker MQTT**. Le Pi doit exécuter `run_iot`.

Le téléphone et le broker doivent être joignables sur le réseau de TP.
Utiliser `wss://domaine/mqtt` avec un certificat reconnu pour une connexion
chiffrée. Le mot de passe reste en mémoire et n'est pas enregistré dans TinyDB.

Le Pi reçoit les commandes du téléphone, applique les mêmes règles que le
site et renvoie les états confirmés. Un appui physique ou un changement de
température met aussi l'affichage à jour. Les notifications de l'application
fonctionnent pendant son utilisation ; aucun service push n'est ajouté.

## Fichiers à modifier

- `mqtt/mqtt.js` : connexion, abonnements, commandes et retour vers les blocs.
- `mqtt/mqtt.html` : page locale chargée par le WebViewer.
- `PriseWifiSAE301.aia` : interface et blocs modifiables dans App Inventor.
- `packager.py` : copie les fichiers du dossier `mqtt/` dans le `.aia`.

Après une modification du JavaScript, exécuter depuis la racine :

```sh
python3 app/packager.py
```

Les fichiers MQTT sont embarqués dans l'application. Le composant WebViewer
natif échange avec les blocs via `WebViewString`, selon la
[documentation MIT](https://ai2.appinventor.mit.edu/reference/components/userinterface.html#WebViewer).
La bibliothèque [Eclipse Paho JavaScript 1.1.0](https://github.com/eclipse-paho/paho.mqtt.javascript/tree/v1.1.0)
est incluse avec sa licence ; son code n'est pas du code métier du projet.

Le [protocole](../docs/protocoles.md) et la
[configuration du broker](../docs/serveur-django.md) décrivent le raccordement.
Le pont JavaScript se vérifie avec `node app/mqtt.test.cjs`. L'import,
la compilation et les essais sur téléphone doivent aussi être vérifiés
avec AI Companion et le broker réel.
