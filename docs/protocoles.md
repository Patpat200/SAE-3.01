# Messages MQTT des prises

Le Raspberry Pi, les prises et l'application mobile utilisent un broker Mosquitto privé.
Chaque prise a un identifiant de huit caractères hexadécimaux majuscules,
visible dans l'administration Django. Il n'y a pas d'API HTTP.

## Topics

| Topic | Sens | Retained |
| --- | --- | --- |
| `sae301/prises/<id>/commande` | Pi vers prise | Non |
| `sae301/prises/<id>/etat` | Prise vers Pi | Non |
| `sae301/prises/<id>/disponibilite` | Prise vers Pi | Oui |
| `sae301/mobile/<client>/commande` | Téléphone vers Pi | Non |
| `sae301/mobile/<client>/retour` | Pi vers ce téléphone | Non |
| `sae301/mobile/etat` | Pi vers les téléphones | Oui |

## Commander une prise

Sur `sae301/prises/A1B2C301/commande` :

```json
{
  "commande_id": "446081de-5039-47b5-b0a2-91f241ae8562",
  "action": "relais",
  "valeur": true,
  "expire_le": 1796890000
}
```

`action` vaut `relais` ou `led`. Le serveur peut aussi demander un état avec
`action: "etat"`, sans `valeur`. La prise doit fixer la valeur demandée,
puis répondre avec le même `commande_id`.
`expire_le` est une date Unix en secondes. Le firmware ignore les anciennes
consignes de relais ou de LED après cette date.

## Renvoyer l'état

Sur `sae301/prises/A1B2C301/etat` :

```json
{
  "id": "A1B2C301",
  "boot_id": "boot1",
  "sequence": 17,
  "commande_id": "446081de-5039-47b5-b0a2-91f241ae8562",
  "origine": "commande",
  "relais": true,
  "led": true,
  "temperature": 22.4
}
```

`boot_id` change au redémarrage et `sequence` augmente à chaque message.
Sans commande associée, `commande_id` vaut `null`. `origine` peut alors
valoir `bouton`, `temperature`, `demarrage` ou `periodique`.
Une température inconnue vaut `null`. Envoyer aussi un état toutes les dix
secondes ; sans état depuis trente secondes, la prise apparaît hors ligne.

## Présence

Publier `online` à la connexion et configurer `offline` comme Last Will.
Le Pi demande ensuite un état frais. Les prises utilisent une session MQTT
sans conservation des anciennes commandes. Le Pi publie en QoS 1 et les
prises peuvent renvoyer leur état en QoS 0.

Le firmware doit gérer le bouton local, la lecture du DS18B20 et la commande
du relais. Le serveur se charge des horaires, des noms et des alertes.

## Application mobile

Le téléphone et Django utilisent par défaut le broker
`mqtt://130.61.213.241:20082`. Le téléphone crée un identifiant de client,
publie sur `sae301/mobile/<client_id>/commande` et s'abonne à
`sae301/mobile/<client_id>/retour` ainsi qu'à `sae301/mobile/etat`.
Django conserve le dernier état partagé sur le broker et le met à jour
quand l'état confirmé d'une prise change. Le navigateur actualise ses
indicateurs toutes les deux secondes à partir du même état enregistré
par Django.

Les demandes utilisent ces objets JSON sur le topic `commande` du téléphone :

| Action | Message |
| --- | --- |
| Lire l'état | `{"action":"etat"}` |
| Relais | `{"action":"relais","id":"A1B2C301","valeur":true}` |
| LED | `{"action":"led","id":"A1B2C301","valeur":false}` |
| Toutes les LED | `{"action":"led_toutes","valeur":false}` |
| Programme | `{"action":"programme","id":"A1B2C301","valeur":true}` |
| Nom | `{"action":"nom","id":"A1B2C301","nom":"Bureau"}` |
| Horaires | `{"action":"horaires","id":"A1B2C301","debut1":"08:00","fin1":"10:00","debut2":"18:00","fin2":"22:00"}` |

Le retour contient `{"prises":[...]}` avec les états et horaires, ou
`{"erreur":"message"}`. Pour le relais et les LED, la réponse réussie attend
la confirmation des prises. Les commandes mobiles retained sont ignorées.
L'application attend au maximum cinq secondes avant de signaler une absence
de réponse du Pi.

La configuration [Mosquitto](mosquitto.conf) et les [droits par compte](mosquitto.acl)
séparent le Pi, les prises et les téléphones. Les téléphones ne publient pas
directement sur les topics matériels.
