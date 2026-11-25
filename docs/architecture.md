# Architecture du projet de prises WiFi

Le Raspberry Pi centralise le site Django, l'API utilisée par Android, la base
de données, les horaires et les alertes. Chaque prise ESP8266 conserve la
commande locale de son relais et transmet son état au Pi via un broker MQTT
privé. Cette architecture vise les cinq cahiers des charges du sujet.

Il s'agit de la cible à construire. Le dépôt contient actuellement un socle
Django avec une page d'accueil, ainsi qu'une application App Inventor avec un
mode démo et un contrat HTTP. Les composants IoT décrits ici restent à coder.

## Vue générale

```mermaid
flowchart TB
    WEB["Navigateur web"]
    ANDROID["Application Android App Inventor"]
    subgraph PI["Raspberry Pi"]
        NGINX["Nginx · HTTPS"]
        DJANGO["Gunicorn + Django\nPages et API HTTP"]
        DB[("SQLite\nPrises, horaires, commandes, événements")]
        WORKER["Service IoT Python unique\nMQTT, horaires, alertes"]
        MQTT["Broker Mosquitto privé"]
        GPIO["4 LED GPIO facultatives\nRelais et programme de chaque prise"]
    end
    P1["Prise 1 · ESP8266\nRelais, bouton, LED, DS18B20"]
    P2["Prise 2 · ESP8266\nRelais, bouton, LED, DS18B20"]
    ALERTES["Mail SMTP et SMS"]
    WEB <-->|HTTPS| NGINX
    ANDROID <-->|HTTPS et JSON| NGINX
    NGINX <--> DJANGO
    DJANGO <--> DB
    WORKER <--> DB
    WORKER <-->|MQTT| MQTT
    MQTT <-->|WiFi et MQTT| P1
    MQTT <-->|WiFi et MQTT| P2
    WORKER --> GPIO
    WORKER --> ALERTES
```

Le navigateur utilise les pages Django et la même logique métier que l'API
Android. Les identifiants du broker restent côté Pi et firmware.

## Responsabilités

| Composant | Responsabilité |
| --- | --- |
| Firmware ESP8266 | Piloter les sorties, lire le bouton, mesurer la température, publier l'état, conserver l'identifiant en flash et gérer AP puis STA. |
| Mosquitto | Transporter les commandes et les états entre le Pi et les prises avec authentification. |
| Django | Authentifier les utilisateurs, valider les commandes, présenter les prises, enregistrer les paramètres et fournir l'API. |
| Service IoT | Publier les commandes MQTT, traiter les retours, appliquer les horaires, détecter les dépassements et déclencher les alertes. |
| SQLite | Conserver configuration, derniers états confirmés, commandes en attente et événements. |
| Android | Afficher les données de l'API, envoyer les commandes et avertir des changements détectés. |
| Nginx | Terminer HTTPS, servir les fichiers statiques et transmettre les requêtes à Gunicorn. |

Le service IoT est un processus séparé, lancé une seule fois par systemd.
Il ne démarre ni dans `views.py`, ni dans `AppConfig.ready()` : les processus
Gunicorn et les redémarrages du serveur de développement ne doivent pas
multiplier les abonnements MQTT ou l'exécution des horaires.

Pour deux prises, SQLite et une file de commandes en base suffisent comme
point de départ. Les transactions restent courtes ; aucune transaction
n'attend une réponse réseau. Les écritures concurrentes du site et du service
seront vérifiées lors de l'intégration.

## Organisation du dépôt

Les dossiers de premier niveau sont créés. Les modules Python et firmware
ci-dessous constituent le découpage prévu, à ajouter au fil du développement.

```text
sae301/
├── sujet/                         # Sujet et barème fournis
├── docs/
│   ├── architecture.md            # Architecture et décisions
│   ├── protocoles.md              # Contrats HTTP et MQTT
│   ├── validation.md              # Démonstrations liées au barème
│   └── deploiement.md             # Déploiement web existant
├── hardware/                      # EasyEDA, composants et exports
├── firmware/                      # Programme embarqué commun aux deux prises
├── infra/                         # Configurations Raspberry Pi à ajouter
├── app/
│   ├── PriseWifiSAE301.aia         # Application Android existante
│   └── README-APP.md
└── web/
    ├── requirements.txt
    ├── requirements-deploy.txt
    └── myproject/
        ├── manage.py
        ├── config/                # Réglages Django et routes principales
        └── app/                   # Application Django métier
            ├── models.py          # Prises, plages, commandes, événements
            ├── views.py           # Pages et contrôleurs HTTP
            ├── urls.py            # À créer : routes métier et API
            ├── services/          # À créer : commandes, horaires et alertes
            ├── integrations/      # À créer : MQTT, mail, SMS et GPIO
            ├── management/commands/run_iot.py  # À créer : service IoT
            ├── templates/app/     # À créer : connexion et tableau de bord
            └── static/app/        # À créer : CSS et rafraîchissement du site
```

On conserve une seule application Django métier au départ. Les services
portent les règles communes au site, à Android et à la programmation.

## Données à conserver

| Modèle prévu | Champs principaux et règle |
| --- | --- |
| `Prise` | `id` de 8 caractères hexadécimaux majuscules et unique, `nom`, `active`, `relais`, `led`, `temperature` nullable, `derniere_vue`, `programme`, `seuil_temperature`, `alerte_temperature`. Les états matériels viennent des retours de la prise. |
| `PlageHoraire` | Référence à la prise, numéro 1 ou 2, heure de début et de fin. Unicité du couple prise/numéro ; début et fin différents. |
| `Commande` | UUID de corrélation, prise, action, valeur, origine, statut, création, expiration, confirmation. Statuts : en attente, envoyée, confirmée, expirée ou échouée. |
| `Evenement` | Prise, type, date, données et origine ; conserve notamment changement de relais, entrée en alerte et retour normal. |
| `Notification` | Événement, canal mail/SMS, statut, essais et prochain essai. Évite de recréer un envoi à chaque mesure. |
| `JetonAPI` | Utilisateur Django, empreinte du jeton, expiration et révocation. Le secret complet n'est pas conservé en clair. |
| `Installation` | Empreinte du jeton d'installation, nonce de la prise, identifiant attribué et expiration ; permet de reprendre une réponse perdue. |

L'utilisateur et son mot de passe sont gérés par l'authentification Django.
`en_ligne` est calculé à partir de la connexion MQTT et de la fraîcheur des
messages. Un état conservé en base reste un dernier état connu si la prise
est hors ligne. Le seuil de température sera configurable ; le sujet ne
fixe aucune valeur numérique.

## Commande et retour réel

1. Django valide l'accès, la prise et la valeur demandée, puis crée une
   `Commande` avec un UUID et une expiration courte.
2. Le service IoT lit cette file et publie sur le topic de la prise.
3. L'ESP applique la valeur et publie son état avec le même UUID.
4. Le service enregistre cet état et confirme la commande correspondante.
5. L'API renvoie l'état confirmé. Sans retour dans le délai prévu, elle
   renvoie une erreur et garde le dernier état connu.

La publication MQTT seule ne vaut pas confirmation. Le firmware confirme
l'état de sa sortie de commande ; une mesure du contact du relais ou de la
consommation demanderait un capteur supplémentaire.

Le service traite une seule commande matérielle à la fois par prise. Une
commande qui expire avant son envoi n'est jamais publiée. Les envois mail et
SMS ont des délais bornés et sont traités hors de la boucle MQTT/horaires,
afin qu'un fournisseur indisponible ne bloque pas le pilotage.

Un appui physique suit le même chemin retour, avec l'origine `bouton` et sans
UUID de commande. Il agit localement même si le WiFi ou le Pi est indisponible.
Les interfaces relisent l'état toutes les trois secondes, comme l'application
existante. Les contrats et les délais sont dans [protocoles.md](protocoles.md).

## Règles de fonctionnement

| Situation | Comportement retenu pour le projet |
| --- | --- |
| Horaires | Deux plages quotidiennes par prise, exécutées sur le Pi dans `Europe/Paris`. Stockage des événements en UTC. |
| Passage par minuit | `22:00` à `06:00` est une plage valide ; début égal à fin est invalide. Les plages superposées forment une union. |
| Commande manuelle avec programme actif | L'appui ou la commande reste effectif jusqu'au prochain changement ON/OFF prévu par l'union des plages. Après redémarrage du service, l'état programmé courant est recalculé. |
| Perte réseau | Le bouton continue d'agir. Les horaires centralisés nécessitent le Pi et le réseau ; aucun fonctionnement autonome des plages n'est annoncé. |
| Démarrage d'une prise | Relais OFF avant la connexion. Publication d'un état frais, puis éventuelle application du programme par le Pi. |
| Commande périmée | Elle n'est pas rejouée à la reconnexion. Une réponse tardive peut actualiser l'état sans transformer un échec HTTP passé en succès. |
| LED de la prise | Par défaut elle suit le relais. Une commande LED force son état jusqu'au prochain changement du relais. Cela permet la commande de toutes les LED en conservant l'indication normale lors d'un changement de relais. |
| Bouton global LED | Reflète les états confirmés : toutes ON, toutes OFF, mixtes ou inconnu si une prise est hors ligne. Il agit sur les LED. |
| Température | Lecture périodique non bloquante. Une mesure invalide donne `null` ; elle ne constitue pas une température normale. |
| Alerte | Un événement au franchissement du seuil ; retour normal sous le seuil moins une hystérésis configurable, proposée à 2 °C. Les mails/SMS partent depuis cet événement. |
| Notifications Android | Le mode actuel détecte les différences pendant que l'application est ouverte. Pour notifier application fermée, il faudra ajouter un mécanisme push ou un service Android. |

Ces règles sont des choix d'implémentation. Le sujet impose notamment les
plages, les retours d'état et les alertes, sans fixer ces arbitrages.

## Installation et réinitialisation

1. Sans configuration, l'ESP ouvre un AP temporaire protégé par mot de passe.
   Le portail permet de saisir le WiFi cible, l'adresse du Pi et la
   configuration de connexion au broker privé.
2. En STA, la prise demande son identifiant au Pi avec un jeton d'installation
   préparé depuis une session administrateur et un nonce généré et enregistré
   en flash avant la demande.
3. Le Pi génère 8 caractères hexadécimaux, vérifie l'unicité en base et renvoie
   l'identifiant. Une répétition avec le même jeton et le même nonce rend le
   même identifiant ; elle ne crée pas une deuxième prise.
4. L'ESP enregistre cet identifiant en flash avant de démarrer ses échanges
   normaux. Une coupure de courant conserve l'identifiant et le WiFi.
5. Un appui long, proposé à cinq secondes, coupe le relais et efface WiFi,
   identifiant et paramètres d'installation. Il ouvre ensuite l'AP. L'ancien
   enregistrement reste archivé côté Pi ; une nouvelle installation obtient
   un nouvel identifiant. L'appui court ne part qu'au relâchement si le seuil
   d'appui long n'a pas été atteint.

Le nom d'usage est modifiable dans Django ou Android ; l'identifiant technique
reste inchangé. Le détail de l'échange initial figure dans les protocoles.

## Ordre de réalisation

| Étape | Résultat démontrable | Barème associé |
| --- | --- | --- |
| 1 | Choix des composants, schéma et routage ; bouton local, relais et LED. | CdC1, critères 1 à 6. |
| 2 | Deux prises pilotées depuis Django avec retour réel ; deux plages définies côté Pi et activation depuis le site. | CdC1, critères 7 à 14. |
| 3 | API raccordée à Android, édition web des plages, connexion web, HTTPS et broker privé. | CdC2, critères 15 à 21. |
| 4 | LED globales, DS18B20, AP puis STA, connexion Android par mot de passe et édition mobile des plages. | CdC3, critères 22 à 30. |
| 5 | Notifications, indicateurs de dépassement, mail et SMS. | CdC4, critères 31 à 36. |
| 6 | Attribution serveur de l'identifiant, persistance, reset et nom d'usage. | CdC5, critères 37 à 40. |

Le format de l'identifiant et les topics MQTT sont fixés dès le départ, même
si l'installation automatique est terminée à l'étape 6. L'électronique, le
firmware et les interfaces peuvent avancer en parallèle avec ces contrats.
À trois étudiants : électronique/firmware, Pi/web, Android/intégration.
À quatre : séparer l'électronique du firmware.

Les critères de recette sont dans [validation.md](validation.md). Le prochain
lot de code est `Prise`, `PlageHoraire` et `Commande`, puis la liaison MQTT
aller-retour avec une seule prise avant de dupliquer sur la seconde.

## Références

- [Sujet fourni](../sujet/SAE301_Projet_PriseElectriqueWifi_FI_2026_27.pdf), pages 1 et 2.
- [Barème fourni](../sujet/BaremeFI2027.pdf), critères 1 à 40, total de 1 200 points.
- [Contrat de l'application existante](../app/README-APP.md).
- [Authentification Django](https://docs.djangoproject.com/en/6.1/topics/auth/default/) et [transactions](https://docs.djangoproject.com/en/6.1/topics/db/transactions/).
- [Configuration officielle Mosquitto](https://mosquitto.org/man/mosquitto-conf-5.html).
