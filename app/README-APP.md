# Prises Wi-Fi SAE301

Le mode démo est disponible dans le projet fourni. Les routes du mode réel
ci-dessous constituent le contrat à implémenter côté Raspberry Pi ; le socle
Django ne les expose pas encore. Voir l'[architecture du projet](../docs/architecture.md)
et les [protocoles communs](../docs/protocoles.md).

## Tester l’application maintenant

1. Importe `PriseWifiSAE301.aia` dans [MIT App Inventor](https://ai2.appinventor.mit.edu/) via **Projects → Import project (.aia) from my computer**.
2. Ouvre **Connect → AI Companion** et scanne le QR code avec **MIT AI2 Companion** sur Android. Tu peux éditer l’interface dans **Designer** et la logique dans **Blocks**.
3. L’application démarre en mode démo avec deux prises. Essaie la sélection d’une prise, les boutons ON/OFF, les LED, le changement de nom et l’enregistrement des deux plages. **Simuler le bouton de la prise** imite un appui physique. **Simuler une température élevée** permet de vérifier l’affichage d’alerte.
4. Les données de démonstration sont remises à zéro à l’ouverture de l’application ou en relançant la démo. Le Raspberry Pi exécutera les horaires en mode réel.

## Raccorder le Raspberry Pi

Le téléphone appelle le Raspberry Pi en HTTP ou HTTPS. Le Pi commande les ESP8266 via votre broker MQTT privé et publie dans l’API les dernières informations confirmées par les prises. La page web et l’application peuvent utiliser la même API.

Dans **Réglages et connexion**, saisis l’adresse de base, par exemple `http://192.168.1.50:5000/api`, puis appuie sur **Connecter au Raspberry Pi**. Sur le réseau de TP, connecte le téléphone et le Pi au même réseau accessible et laisse le jeton vide pour un essai HTTP. Pour un accès authentifié, configure HTTPS avec un certificat reconnu par Android, puis saisis le jeton attendu par le serveur. L’application l’envoie dans l’en-tête `Authorization: Bearer <jeton>` et le garde uniquement en mémoire pendant la connexion. Le Pi doit vérifier le jeton sur les deux routes.

L’application ajoute les suffixes `/etat` et `/commande` à l’adresse saisie. Avec `http://192.168.1.50:5000/api`, les routes complètes sont donc `GET /api/etat` et `POST /api/commande`. Si votre équipe adopte d’autres chemins ou noms de champs, modifie les blocs `Demander`, `RecevoirEtat` et les blocs de commande.

### Lire l’état

**GET /api/etat** renvoie un HTTP 200 avec `Content-Type: application/json`. Exemple complet avec deux prises.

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
      "programme": false,
      "debut1": "08:00",
      "fin1": "09:00",
      "debut2": "18:00",
      "fin2": "22:00"
    },
    {
      "id": "A1B2C302",
      "nom": "Prise 2",
      "en_ligne": true,
      "relais": true,
      "led": true,
      "temperature": null,
      "alerte_temperature": false,
      "programme": false,
      "debut1": "08:00",
      "fin1": "09:00",
      "debut2": "18:00",
      "fin2": "22:00"
    }
  ]
}
```

- `id` est une chaîne unique de huit caractères hexadécimaux attribuée par le serveur et conservée par la prise. Garde le même format et la même casse à chaque retour.
- Renvoie des booléens JSON `true` et `false` pour les cinq indicateurs, et une température en °C ou `null` si elle est inconnue.
- Renvoie des horaires au format 24 h `HH:mm`. Utilise `"--:--"` pour chaque heure qui reste à configurer. Si aucune prise n’est enregistrée, renvoie `{"prises":[]}`.
- Après un appui physique, la prise remonte le nouvel état au Pi. L’application relit l’API toutes les trois secondes tant qu’elle est à l’écran. Elle affiche une notification dans l’app pour un changement de relais ou un nouveau dépassement détecté entre deux lectures.

### Envoyer une commande

**POST /api/commande** reçoit un corps JSON. Chaque ligne ci-dessous est une requête possible.

| Fonction | Corps JSON |
|---|---|
| Allumer le relais | `{"action":"relais","id":"A1B2C301","valeur":true}` |
| Éteindre le relais | `{"action":"relais","id":"A1B2C301","valeur":false}` |
| Régler une LED | `{"action":"led","id":"A1B2C301","valeur":true}` |
| Régler toutes les LED | `{"action":"led_toutes","valeur":false}` |
| Activer ou désactiver les plages | `{"action":"programme","id":"A1B2C301","valeur":true}` |
| Enregistrer les deux plages | `{"action":"horaires","id":"A1B2C301","debut1":"08:00","fin1":"09:00","debut2":"18:00","fin2":"22:00"}` |
| Renommer | `{"action":"nom","id":"A1B2C301","nom":"Lampe du bureau"}` |

Après une commande réussie, renvoie **HTTP 200 et le même objet JSON complet que pour GET**. Pour le relais et les LED, attends la confirmation des prises avant de renvoyer l’état mis à jour. Pour l’activation, le nom et les horaires, renvoie les valeurs effectivement enregistrées. L’application attend au maximum cinq secondes. Si une commande ne peut pas être confirmée, renvoie HTTP 409. Utilise 400 pour une commande invalide, 401 pour un jeton absent ou incorrect, et 403 si l’accès est refusé.

Le Pi exécute les deux plages tous les jours dans le fuseau horaire du projet, même téléphone éteint. Une plage dont la fin est avant le début passe par minuit. Une plage avec deux heures identiques est invalide. Lorsque les prises renvoient toutes le même état de LED, le bouton global affiche **LED toutes ON** ou **LED toutes OFF**. Lorsqu’elles sont toutes joignables et que leurs états diffèrent, il affiche **LED mixtes**.

Pour vérifier la lecture de l’API sur le réseau de TP.

```bash
curl -i http://192.168.1.50:5000/api/etat
```

### Première installation d’une prise

1. Démarre la prise en mode point d’accès et connecte le téléphone à son Wi-Fi temporaire.
2. Ouvre **Réglages et connexion → Ouvrir le portail Wi-Fi**. L’adresse proposée est `http://192.168.4.1` et tu peux la modifier.
3. Dans le portail du firmware, sélectionne le Wi-Fi définitif. Après le passage en mode client, reconnecte le téléphone au réseau du Pi et actualise l’application.

Le firmware gère le portail, la conservation de l’identifiant et la réinitialisation via le bouton physique. Le Pi gère l’attribution de l’identifiant, la base, les horaires, le seuil de température et l’envoi de mails/SMS. Les alertes de l’application sont visibles pendant son utilisation. Une notification Android lorsque l’application est fermée demanderait un service push.
