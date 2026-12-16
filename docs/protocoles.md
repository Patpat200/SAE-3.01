# Messages MQTT des prises

Le Raspberry Pi, les prises et l'application mobile utilisent le même broker
(par défaut `mqtt://130.61.213.241:20082`, MQTT simple ; MQTT/TLS reste possible).

Chaque prise est identifiée dans les topics par son **adresse MAC** (12 caractères
hexadécimaux majuscules, sans « : »). Quand un utilisateur l'ajoute, le serveur
lui attribue en plus un **identifiant à 8 caractères hexadécimaux** (CdC5.1) que la
prise garde en mémoire flash. Il n'y a pas d'API HTTP.

## Topics

| Topic | Sens | Retained |
| --- | --- | --- |
| `sae301/prises/<MAC>/commande` | Pi vers prise | Non |
| `sae301/prises/<MAC>/etat` | Prise vers Pi | Non |
| `sae301/prises/<MAC>/disponibilite` | Prise vers Pi | `online`/`offline` oui, `reset` non |
| `sae301/mobile/<client>/commande` | Téléphone vers Pi | Non |
| `sae301/mobile/<client>/retour` | Pi vers ce téléphone | Non |
| `sae301/mobile/etat` | Pi vers les téléphones | Oui |

## Ajouter une prise (sans l'administration Django)

1. La prise rejoint le Wi-Fi et publie ses états sur `sae301/prises/<MAC>/etat`.
2. Une MAC inconnue apparaît comme **prise détectée** sur le site (section
   « Ajouter une prise ») et dans l'application (bouton « Ajouter la prise »).
3. L'utilisateur lui donne un nom. Le serveur crée la fiche avec un nouvel
   identifiant à 8 caractères et l'envoie à la prise :

```json
{"action": "identifiant", "valeur": "7F8B8668", "commande_id": "446081de-5039-47b5-b0a2-91f241ae8562"}
```

4. Un appui long (5 s) sur le bouton publie `reset` (non retained) sur
   `disponibilite` : le serveur retire la prise, qui redevient « détectée ».
   Au prochain ajout, elle reçoit un nouvel identifiant (CdC5.2).

## Commander une prise

Sur `sae301/prises/6001942590FD/commande` :

```json
{
  "commande_id": "446081de-5039-47b5-b0a2-91f241ae8562",
  "action": "relais",
  "valeur": true,
  "expire_le": 1796890000
}
```

`action` vaut `relais`, `etat` (demande d'état, sans `valeur`) ou `identifiant`.
**La LED n'est pas commandable** : c'est un témoin qui suit toujours le relais.
La prise répond avec le même `commande_id`. `expire_le` est une date Unix en
secondes ; le firmware ignore les anciennes consignes de relais après cette date.

## Renvoyer l'état

Sur `sae301/prises/6001942590FD/etat` :

```json
{
  "id": "6001942590FD",
  "id_serveur": "7F8B8668",
  "boot_id": "boot1",
  "sequence": 17,
  "commande_id": "446081de-5039-47b5-b0a2-91f241ae8562",
  "origine": "commande",
  "relais": true,
  "led": true,
  "temperature": 22.4
}
```

`id` est la MAC du topic. `id_serveur` vaut `null` tant que la prise n'a pas été
ajoutée ; tant qu'il diffère de la fiche Django, le Pi renvoie la commande
`identifiant`. `boot_id` change au redémarrage et `sequence` augmente à chaque
message. Sans commande associée, `commande_id` vaut `null` et `origine` peut
valoir `bouton`, `temperature`, `demarrage` ou `periodique`. Une température
inconnue vaut `null`. Envoyer un état toutes les dix secondes ; sans état depuis
trente secondes, la prise apparaît hors ligne.

## Présence

Publier `online` à la connexion et configurer `offline` comme Last Will.
Le Pi demande ensuite un état frais. Les prises utilisent une session MQTT
sans conservation des anciennes commandes. Le Pi publie en QoS 1.

Le firmware gère le bouton local, la lecture du DS18B20 et le relais (la LED
suit le relais). Le serveur se charge des horaires, des noms et des alertes.

## Application mobile

Le téléphone crée un identifiant de client, publie sur
`sae301/mobile/<client_id>/commande` et s'abonne à
`sae301/mobile/<client_id>/retour` ainsi qu'à `sae301/mobile/etat`.

| Action | Message |
| --- | --- |
| Lire l'état | `{"action":"etat"}` |
| Relais | `{"action":"relais","id":"7F8B8668","valeur":true}` |
| Toutes les prises (CdC3.1) | `{"action":"toutes","valeur":false}` |
| Programme | `{"action":"programme","id":"7F8B8668","valeur":true}` |
| Nom | `{"action":"nom","id":"7F8B8668","nom":"Bureau"}` |
| Horaires | `{"action":"horaires","id":"7F8B8668","debut1":"08:00","fin1":"10:00","debut2":"18:00","fin2":"22:00"}` |
| Limite de température | `{"action":"seuil","id":"7F8B8668","seuil":"28"}` (`""` = pas d'alerte, de -55 à 125 °C) |
| Ajouter une prise | `{"action":"ajouter","mac":"6001942590FD","nom":"Salon"}` |
| Retirer une prise | `{"action":"supprimer","id":"7F8B8668"}` |

`id` est l'identifiant à 8 caractères. Le retour contient
La plage 2 est facultative : `"--:--"` ou vide l'ignore. Enregistrer des
horaires active le programme de la prise.
`{"prises":[...],"detectees":[...],"detectees_mac":[...]}` ou `{"erreur":"message"}`.
Pour le relais, la réponse réussie attend la confirmation des prises.
« Toutes les prises » agit sur les prises en ligne. Les commandes mobiles
retained sont ignorées. L'application signale une absence de réponse du Pi
après cinq secondes.

Les dépassements de température sont aussi envoyés par **Pushbullet** : la
notification arrive sur le téléphone même quand l'application est fermée
(voir [la recette](recette-cdc2-a-cdc5.md#notifications-pushbullet)).
