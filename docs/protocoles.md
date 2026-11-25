# Protocoles entre interfaces et prises

Ces contrats décrivent l'API et les échanges MQTT à implémenter. Les routes
`/api/etat` et `/api/commande` conservent le format attendu par le projet
App Inventor existant. Elles ne sont pas encore présentes dans Django.

## Accès HTTP

En développement, l'adresse cible est `http://127.0.0.1:8000/api` sur le poste
qui lance Django. Depuis le téléphone, remplacer `127.0.0.1` par l'IP LAN du
Pi ou du poste. En déploiement, utiliser `https://<domaine>/api` via Nginx.
Le serveur doit écouter sur une interface accessible au téléphone pour un
essai LAN. Le port 5000 des exemples historiques Android n'est pas un service
à ajouter : l'application accepte une adresse personnalisée.

| Méthode et route | Accès et résultat |
| --- | --- |
| `GET /` | Tableau de bord protégé par la session Django. |
| `GET/POST /connexion/` | Formulaire Django avec utilisateur, mot de passe et protection CSRF. |
| `POST /api/connexion` | Extension prévue pour Android : utilisateur et mot de passe via HTTPS ; renvoie un jeton temporaire. |
| `POST /api/deconnexion` | Révoque le jeton Android courant. |
| `GET /api/etat` | Session autorisée ou `Authorization: Bearer <jeton>` ; renvoie les prises actives. |
| `POST /api/commande` | Même contrôle d'accès ; valide puis applique une commande. |
| `POST /api/installation` | Jeton d'installation distinct, à usage limité, pour attribuer l'identifiant d'une prise. |

Les chemins `/api/etat` et `/api/commande` n'ont pas de slash final afin
d'éviter une redirection d'un POST de l'application. Les corps et réponses
utilisent `application/json`. Les POST authentifiés par session exigent le
jeton CSRF, y compris sur l'API. L'accès Bearer est vérifié explicitement.

Le mode actuel de l'application accepte un jeton saisi. La connexion Android
par utilisateur/mot de passe nécessite un écran et des blocs supplémentaires
pour satisfaire le CdC3 ; masquer le jeton dans un champ ne remplace pas cette
fonction. Le jeton renvoyé reste en mémoire et peut être révoqué côté serveur.

## État attendu par Android

```json
{
  "prises": [
    {
      "id": "A1B2C301",
      "nom": "Lampe",
      "en_ligne": true,
      "relais": false,
      "led": false,
      "temperature": 22.4,
      "alerte_temperature": false,
      "programme": true,
      "debut1": "08:00",
      "fin1": "09:00",
      "debut2": "18:00",
      "fin2": "22:00"
    }
  ]
}
```

Les cinq indicateurs sont des booléens JSON. `temperature` est un nombre en °C
ou `null`. Les heures utilisent `HH:mm`, ou `--:--` tant qu'une plage n'est
pas configurée. Sans prise active : `{"prises":[]}`. Les identifiants suivent
`^[0-9A-F]{8}$` et gardent la même casse sur tous les supports.

## Commandes HTTP

| Action | Exemple de corps JSON |
| --- | --- |
| Relais | `{"action":"relais","id":"A1B2C301","valeur":true}` |
| LED d'une prise | `{"action":"led","id":"A1B2C301","valeur":false}` |
| Toutes les LED | `{"action":"led_toutes","valeur":false}` |
| Activation du programme | `{"action":"programme","id":"A1B2C301","valeur":true}` |
| Deux plages | `{"action":"horaires","id":"A1B2C301","debut1":"08:00","fin1":"09:00","debut2":"18:00","fin2":"22:00"}` |
| Nom d'usage | `{"action":"nom","id":"A1B2C301","nom":"Lampe du bureau"}` |

Réponse réussie : HTTP 200 et le même objet complet que pour `GET /api/etat`.
Le nom, les horaires et l'activation sont confirmés après enregistrement en
base. Activer le programme demande aussi au service IoT de recalculer la
consigne courante ; cela n'annonce pas que le relais a déjà changé.
Les commandes matérielles attendent au maximum trois secondes les retours
MQTT, pour rester sous les cinq secondes d'attente du client existant.

| Code | Signification |
| --- | --- |
| 400 | JSON, action, type, nom ou horaires invalides. |
| 401 | Authentification absente, invalide ou expirée. |
| 403 | Identité reconnue mais accès refusé. |
| 404 | Identifiant de prise inconnu. |
| 409 | Prise indisponible, commande non confirmée ou conflit matériel. |

Pour une erreur, utiliser `{"erreur":"CodeStable","message":"Explication"}`.
Une commande `led_toutes` crée une sous-commande par prise active et n'annonce
le succès que si toutes sont confirmées. En cas de résultat partiel, renvoyer
409, joindre l'objet `prises` avec les états réellement connus et laisser le
client refaire sa lecture habituelle. Aucun retour arrière matériel global
n'est garanti.

## Topics MQTT

Le préfixe retenu est `sae301/prises/<id>`. Les deux prises utilisent le même
firmware et des identifiants différents. Le mode initial vise MQTT 3.1.1.

| Topic | Émetteur vers destinataire | Retained | Usage |
| --- | --- | --- | --- |
| `sae301/prises/<id>/commande` | Pi vers prise | Non | Consigne relais ou LED et demande d'état. |
| `sae301/prises/<id>/etat` | Prise vers Pi | Non | État frais après connexion, commande, bouton ou mesure. |
| `sae301/prises/<id>/disponibilite` | Prise/broker vers Pi | Oui | `online` à la connexion, `offline` comme Last Will. |

Les sessions MQTT des prises sont propres à chaque connexion (`clean session`)
et les commandes ne sont pas conservées : une commande ancienne ne doit pas
être rejouée après une coupure. Le Pi publie à QoS 1 et l'ESP s'abonne à QoS 1.
Avec la bibliothèque du sujet, PubSubClient, les publications ESP vers Pi sont
à QoS 0. L'UUID et le retour applicatif confirment donc l'exécution ; le QoS
seul ne la prouve pas. La limite de publication est documentée dans le
[dépôt officiel PubSubClient](https://github.com/knolleary/pubsubclient#limitations).

Commande sur `sae301/prises/A1B2C301/commande` :

```json
{
  "commande_id": "446081de-5039-47b5-b0a2-91f241ae8562",
  "action": "relais",
  "valeur": true
}
```

État correspondant sur `sae301/prises/A1B2C301/etat` :

```json
{
  "id": "A1B2C301",
  "boot_id": "7B92F1C4",
  "sequence": 17,
  "commande_id": "446081de-5039-47b5-b0a2-91f241ae8562",
  "origine": "commande",
  "relais": true,
  "led": true,
  "temperature": 22.4
}
```

`action` accepte `relais`, `led` ou `etat`. La dernière demande un état sans
modifier les sorties et n'a pas de champ `valeur`. Les commandes fixent une
valeur ; elles ne demandent jamais un basculement, pour supporter les doublons.
Le firmware mémorise les derniers UUID en RAM et republie leur résultat sans
réappliquer une ancienne commande. Pour un appui local ou une mesure,
`commande_id` vaut `null` et `origine` vaut `bouton`, `temperature`, `demarrage`
ou `periodique` selon le cas.

`boot_id` change à chaque démarrage et `sequence` croît à chaque publication.
Le Pi valide l'identifiant du topic, les champs et l'ordre des messages dans
un démarrage. Il n'accepte une confirmation que pour l'UUID de la commande
concernée. Le Pi date les réceptions ; aucune horloge réglée n'est exigée de
l'ESP pour les horaires.

Choix initiaux : état périodique toutes les dix secondes, température toutes
les cinq secondes, hors ligne après trente secondes sans état frais ou dès
le Last Will. Après une reconnexion du service Pi, la disponibilité retained
ne suffit pas : demander un état frais avant de considérer la prise en ligne.

Prévoir un tampon MQTT de 512 octets, en comptant le topic et l'en-tête, et
vérifier les tailles sérialisées. PubSubClient utilise 256 octets par défaut
et expose `setBufferSize` dans sa
[documentation](https://github.com/knolleary/pubsubclient#limitations).

## Attribution de l'identifiant

`POST /api/installation` utilise HTTPS et `Authorization: Bearer
<jeton_installation>`. Ce jeton est distinct des jetons utilisateurs et
autorise uniquement l'attribution initiale. Le nonce est enregistré en flash
avant la première requête et conservé jusqu'au reset.

```json
{
  "nonce": "7c0494788e5d4ae6b423c6fd395b9ce1"
}
```

Le serveur renvoie `{"id":"A1B2C301"}` avec HTTP 201 à la création ou HTTP 200
lors d'une reprise identique. Un jeton déjà lié à un autre nonce est refusé.
L'association est conservée pendant une période de reprise définie, même si
la première réponse a été perdue. L'unicité de l'identifiant est imposée en
base, avec une nouvelle génération en cas de collision.

Les paramètres du broker sont fournis au firmware lors de la configuration
initiale. L'identifiant de prise n'est pas un mot de passe. Après sauvegarde
en flash, le firmware abandonne le jeton d'installation et utilise le broker
pour les commandes normales.
