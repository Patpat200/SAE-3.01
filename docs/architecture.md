# Architecture du serveur Raspberry Pi

Le projet se concentre sur le serveur Django et les échanges MQTT avec les
prises. Le navigateur utilise des pages et des formulaires Django classiques.
Aucune API HTTP n'est exposée.

```mermaid
flowchart LR
    WEB["Navigateur"] --> DJANGO["Django : pages et formulaires"]
    DJANGO <--> DB[("SQLite")]
    IOT["run_iot : MQTT et horaires"] <--> DB
    IOT <--> BROKER["Mosquitto privé"]
    BROKER <--> PRISES["Prises ESP8266"]
    ALERTES["run_alertes : mail et SMS"] <--> DB
```

## Fichiers utiles

| Fichier dans `web/myproject/app` | Rôle |
| --- | --- |
| `models.py` | Prises, plages, commandes, événements et notifications. |
| `views.py` | Affichage et traitement des formulaires. |
| `urls.py` | Accueil, connexion et déconnexion. |
| `services/prises.py` | Commandes et enregistrement des horaires. |
| `services/horaires.py` | Calcul de la consigne selon l'heure de Paris. |
| `services/retours.py` | Mise à jour des états et détection des alertes. |
| `services/iot.py` | Lecture des messages et publication des commandes. |
| `services/notifications.py` | Envoi des mails et SMS. |
| `integrations/mqtt.py` | Client MQTT Paho. |
| `management/commands/run_iot.py` | Boucle MQTT et horaires. |
| `management/commands/run_alertes.py` | Boucle d'envoi des alertes. |

## Parcours d'une commande

1. Le formulaire crée une commande en base.
2. `run_iot` la publie sur le topic de la prise.
3. La prise applique la consigne et renvoie son état avec le même UUID.
4. Django enregistre l'état et confirme la commande.
5. Le site affiche le résultat. Sans réponse dans les trois secondes, il
   affiche un message d'erreur.

Un appui physique remonte par le même topic d'état. Une annonce `online`
seule ne suffit pas à considérer une prise en ligne : le serveur attend son
état frais. Les plages sont exécutées par le Pi, même navigateur fermé.

Les vérifications restent simples. Les erreurs de saisie courantes ont un
message ; les erreurs imprévues peuvent arrêter le programme. Chaque
fonction possède une docstring courte et une annotation de retour.

Le [guide de lancement](serveur-django.md) et le [protocole MQTT](protocoles.md)
décrivent l'utilisation. Les fonctions Android, l'installation automatique
et les LED GPIO facultatives du Pi restent à intégrer.
