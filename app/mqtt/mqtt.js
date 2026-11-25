/* Pont MQTT du WebViewer App Inventor. Les fichiers sont inclus dans l'app. */
let client = null;
let identifiant = '';
let attente = null;

/** Transmet un état ou une erreur aux blocs App Inventor. @returns {void} */
function informer(donnees) {
  window.AppInventor.setWebViewString(JSON.stringify(donnees));
}

/** Arrête l'attente de la réponse du Pi. @returns {void} */
function finAttente() {
  clearTimeout(attente);
  attente = null;
}

/** Ferme la connexion et oublie les identifiants de connexion. @returns {void} */
function deconnecter() {
  finAttente();
  if (client && client.isConnected()) client.disconnect();
  client = null;
}

/** Se connecte au broker WebSocket avec le compte MQTT mobile. @returns {void} */
function connecter(options) {
  deconnecter();
  identifiant = 'mobile_' + Math.random().toString(16).slice(2, 14);
  client = new Paho.Client(options.adresse, identifiant);
  client.onConnectionLost = function (erreur) {
    finAttente();
    if (erreur.errorCode !== 0) informer({erreur: 'Connexion MQTT perdue. Reconnecte-toi.'});
  };
  client.onMessageArrived = function (message) {
    if (message.destinationName.endsWith('/retour')) {
      finAttente();
    } else if (attente !== null) {
      return;
    }
    informer(JSON.parse(message.payloadString));
  };
  client.connect({
    userName: options.utilisateur,
    password: options.mot_de_passe,
    cleanSession: true,
    timeout: 5,
    useSSL: options.adresse.startsWith('wss://'),
    onSuccess: function () {
      client.subscribe('sae301/mobile/etat');
      client.subscribe('sae301/mobile/' + identifiant + '/retour', {
        onSuccess: function () { envoyer({action: 'etat'}); }
      });
    },
    onFailure: function () {
      informer({erreur: 'Connexion refusée. Vérifie le broker, le compte et le mot de passe.'});
    }
  });
}

/** Publie une demande au Pi et attend son retour cinq secondes. @returns {void} */
function envoyer(donnees) {
  if (!client || !client.isConnected()) {
    informer({erreur: 'Connecte-toi au broker MQTT.'});
    return;
  }
  finAttente();
  const message = new Paho.Message(JSON.stringify(donnees));
  message.destinationName = 'sae301/mobile/' + identifiant + '/commande';
  message.retained = false;
  message.qos = 0;
  client.send(message);
  attente = setTimeout(function () {
    attente = null;
    informer({erreur: 'Le Raspberry Pi ne répond pas. Vérifie le service run_iot.'});
  }, 5000);
}

/** Exécute la demande JSON préparée dans les blocs. @returns {void} */
function executer() {
  try {
    const demande = JSON.parse(window.AppInventor.getWebViewString());
    if (demande.action === 'connexion') connecter(demande);
    else if (demande.action === 'deconnexion') deconnecter();
    else envoyer(demande);
  } catch (erreur) {
    finAttente();
    informer({erreur: erreur.message});
  }
}
