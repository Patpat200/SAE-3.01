"""Connexion MQTT entre le Raspberry Pi et les prises."""

import json
from collections import deque

import paho.mqtt.client as mqtt
from django.conf import settings


class TransportMQTT:
    """Envoie les commandes et garde les messages reçus dans une file."""

    def __init__(self) -> None:
        """Prépare le client MQTT et ses callbacks."""
        self.connecte = False
        self.messages = deque()
        self.demandes_mobile = []
        self.dernier_etat_mobile = ""
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=settings.MQTT_CLIENT_ID,
            clean_session=True,
        )
        self.client.on_connect = self._connexion
        self.client.on_disconnect = self._deconnexion
        self.client.on_message = self._message

    def connecter(self) -> None:
        """Se connecte au broker avec les paramètres de Django."""
        if settings.MQTT_USERNAME:
            self.client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)
        if settings.MQTT_CA_FILE:
            self.client.tls_set(ca_certs=settings.MQTT_CA_FILE)
        self.client.connect(settings.MQTT_HOST, settings.MQTT_PORT, keepalive=15)

    def _connexion(self, client, userdata, flags, reason_code, properties) -> None:
        """S'abonne aux états et à la présence des prises."""
        if reason_code.is_failure:
            raise ConnectionError("Connexion au broker refusée.")
        self.connecte = True
        client.subscribe("sae301/prises/+/etat")
        client.subscribe("sae301/prises/+/disponibilite")
        client.subscribe("sae301/mobile/+/commande")
        self.dernier_etat_mobile = ""
        self.messages.append(("connexion", None, False))

    def _deconnexion(self, client, userdata, flags, reason_code, properties) -> None:
        """Signale la coupure du broker."""
        self.connecte = False
        self.messages.append(("deconnexion", None, False))

    def _message(self, client, userdata, message) -> None:
        """Ajoute le message reçu dans la file à traiter."""
        self.messages.append((message.topic, message.payload, message.retain))

    def poll(self) -> None:
        """Lit les messages MQTT ; une coupure arrête le service."""
        if self.client.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError("Connexion MQTT perdue.")

    def publier(self, identifiant: str, donnees: dict) -> bool:
        """Envoie une commande à la prise et indique si l'envoi est accepté."""
        return self.publier_topic(f"sae301/prises/{identifiant}/commande", donnees)

    def publier_topic(self, topic: str, donnees: dict, retained: bool = False) -> bool:
        """Publie un objet JSON sur un topic et renvoie le résultat de l'envoi."""
        if not self.connecte:
            return False
        resultat = self.client.publish(
            topic,
            json.dumps(donnees),
            qos=1,
            retain=retained,
        )
        return resultat.rc == mqtt.MQTT_ERR_SUCCESS

    def fermer(self) -> None:
        """Ferme la connexion au broker."""
        self.client.disconnect()
        self.connecte = False
