# Messages MQTT des prises

Le Raspberry Pi et les prises utilisent un broker Mosquitto privé.
Chaque prise a un identifiant de huit caractères hexadécimaux majuscules,
visible dans l'administration Django. Il n'y a pas d'API HTTP.

## Topics

| Topic | Sens | Retained |
| --- | --- | --- |
| `sae301/prises/<id>/commande` | Pi vers prise | Non |
| `sae301/prises/<id>/etat` | Prise vers Pi | Non |
| `sae301/prises/<id>/disponibilite` | Prise vers Pi | Oui |

## Commander une prise

Sur `sae301/prises/A1B2C301/commande` :

```json
{
  "commande_id": "446081de-5039-47b5-b0a2-91f241ae8562",
  "action": "relais",
  "valeur": true
}
```

`action` vaut `relais` ou `led`. Le serveur peut aussi demander un état avec
`action: "etat"`, sans `valeur`. La prise doit fixer la valeur demandée,
puis répondre avec le même `commande_id`.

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
