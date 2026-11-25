// Vérifie le pont App Inventor en remplaçant uniquement le réseau.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const affichages = [];
const clients = [];
const temporisations = new Map();
let demande = '';
let numero = 0;

class ClientTest {
  constructor(adresse, id) {
    this.adresse = adresse;
    this.id = id;
    this.abonnements = [];
    this.envois = [];
    clients.push(this);
  }
  connect(options) { this.options = options; this.connecte = true; options.onSuccess(); }
  subscribe(topic, options) { this.abonnements.push(topic); options?.onSuccess(); }
  send(message) { this.envois.push(message); }
  isConnected() { return this.connecte; }
  disconnect() { this.connecte = false; }
}

const contexte = vm.createContext({
  Paho: {Client: ClientTest, Message: class { constructor(texte) { this.payloadString = texte; } }},
  window: {AppInventor: {
    getWebViewString: () => demande,
    setWebViewString: texte => affichages.push(JSON.parse(texte))
  }},
  setTimeout: action => { temporisations.set(++numero, action); return numero; },
  clearTimeout: id => temporisations.delete(id)
});
vm.runInContext(fs.readFileSync(__dirname + '/mqtt/mqtt.js', 'utf8'), contexte);

demande = JSON.stringify({action: 'connexion', adresse: 'ws://pi:9001/mqtt', utilisateur: 'mobile', mot_de_passe: 'test'});
contexte.executer();
const client = clients[0];
assert.equal(client.options.userName, 'mobile');
assert.equal(client.options.password, 'test');
assert.equal(client.options.useSSL, false);
assert(client.abonnements.includes('sae301/mobile/etat'));
assert.equal(JSON.parse(client.envois[0].payloadString).action, 'etat');
assert.equal(client.envois[0].retained, false);

client.onMessageArrived({destinationName: 'sae301/mobile/' + client.id + '/retour', payloadString: '{"prises":[]}'});
assert.deepEqual(affichages.pop(), {prises: []});
assert.equal(temporisations.size, 0);

demande = JSON.stringify({action: 'relais', id: 'A1B2C301', valeur: true});
contexte.executer();
client.onMessageArrived({destinationName: 'sae301/mobile/etat', payloadString: '{"prises":[]}'});
assert.equal(affichages.length, 0); // Le changement partagé n'est pas une confirmation.
client.onMessageArrived({destinationName: 'sae301/mobile/' + client.id + '/retour', payloadString: '{"erreur":"Hors ligne"}'});
assert.equal(affichages.pop().erreur, 'Hors ligne');
assert.equal(temporisations.size, 0);

contexte.executer();
[...temporisations.values()][0]();
assert.match(affichages.pop().erreur, /Raspberry Pi/);
demande = JSON.stringify({action: 'connexion', adresse: 'wss://pi/mqtt', utilisateur: 'mobile', mot_de_passe: 'test'});
contexte.executer();
assert.equal(clients[1].options.useSSL, true);
demande = '{"action":"deconnexion"}';
contexte.executer();
assert.equal(clients[1].connecte, false);
console.log('Pont MQTT : connexion, états, commandes, erreurs, délai et déconnexion vérifiés.');
