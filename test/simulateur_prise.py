"""Simule une prise du projet SAE-3.01 en échangeant de vrais messages MQTT."""

import argparse
import json
import math
import os
from queue import Empty, Queue
import re
import sys
from threading import Thread
import time
import uuid

import paho.mqtt.client as mqtt


def identifiant_prise(valeur: str) -> str:
    """Adresse MAC simulée, avec ou sans « : »."""
    valeur = valeur.replace(":", "").replace("-", "").upper()
    if not re.fullmatch(r"[0-9A-F]{12}", valeur):
        raise argparse.ArgumentTypeError("L'adresse MAC doit avoir 12 caractères hexadécimaux.")
    return valeur


def temperature(valeur: str) -> float | None:
    if valeur.lower() == "inconnu":
        return None
    try:
        mesure = float(valeur.replace(",", "."))
    except ValueError:
        raise argparse.ArgumentTypeError("Utilise une température en °C ou 'inconnu'.")
    if not math.isfinite(mesure) or not -55 <= mesure <= 125:
        raise argparse.ArgumentTypeError("La température doit être comprise entre -55 et 125 °C.")
    return mesure


def lire_console(lignes: Queue) -> None:
    for ligne in sys.stdin:
        lignes.put(ligne.strip())


class SimulateurPrise:
    def __init__(self, options: argparse.Namespace) -> None:
        self.options = options
        self.topic = f"sae301/prises/{options.id}"
        self.boot_id = uuid.uuid4().hex
        self.sequence = 0
        self.relais = False
        self.id_serveur = None
        self.temperature = options.temperature
        self.actif = True
        self.pret = False
        self.prochain_etat = 0.0
        self.derniere_origine = "demarrage"
        self.derniere_publication = None
        self.interface = None
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"simulateur-prise-{options.id}",
            clean_session=True,
        )
        self.client.connect_timeout = 5
        if options.username:
            self.client.username_pw_set(options.username, os.environ.get("MQTT_PASSWORD", ""))
        if options.ca_file:
            self.client.tls_set(ca_certs=options.ca_file)
        self.client.will_set(f"{self.topic}/disponibilite", "offline", qos=1, retain=True)
        self.client.on_connect = self._connexion
        self.client.on_subscribe = self._abonnement
        self.client.on_message = self._commande

    def _connexion(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            raise ConnectionError(f"Connexion MQTT refusée : {reason_code}.")
        code, _ = client.subscribe(f"{self.topic}/commande", qos=1)
        if code != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError("L'abonnement aux commandes a échoué.")

    def _abonnement(self, client, userdata, mid, reason_codes, properties) -> None:
        if not reason_codes or any(code.is_failure for code in reason_codes):
            raise ConnectionError("Le broker refuse l'abonnement aux commandes.")
        self.pret = True
        self._publier("disponibilite", "online", retain=True)
        self.publier_etat("demarrage")

    def _publier(self, categorie: str, contenu: str, retain: bool = False):
        resultat = self.client.publish(f"{self.topic}/{categorie}", contenu, qos=1, retain=retain)
        if resultat.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError("La publication MQTT a échoué.")
        return resultat

    def publier_etat(self, origine: str, commande_id: str | None = None) -> None:
        self.sequence += 1
        etat = {
            "id": self.options.id,
            "id_serveur": self.id_serveur,
            "boot_id": self.boot_id,
            "sequence": self.sequence,
            "commande_id": commande_id,
            "origine": origine,
            "relais": self.relais,
            "led": self.relais,
            "temperature": self.temperature,
        }
        contenu = json.dumps(etat, ensure_ascii=False, allow_nan=False)
        self._publier("etat", contenu)
        self.prochain_etat = time.monotonic() + 10
        self.derniere_origine = origine
        self.derniere_publication = time.time()
        mesure = "inconnue" if self.temperature is None else f"{self.temperature:g} °C"
        etat_relais = "ALLUMÉE" if self.relais else "ÉTEINTE"
        print(f"Prise {self.options.id} ({self.id_serveur or 'pas encore ajoutée'}) {etat_relais} | "
              f"Température {mesure} | {origine}", flush=True)

    def _commande(self, client, userdata, message) -> None:
        if message.retain:
            print("Ancienne commande retained ignorée.", flush=True)
            return
        try:
            commande = json.loads(message.payload)
            if not isinstance(commande, dict):
                raise ValueError("Un objet JSON est attendu.")
            action = commande.get("action")
            if action not in ("relais", "etat", "identifiant"):
                raise ValueError("Action inconnue.")
            commande_id = commande.get("commande_id")
            if commande_id is not None:
                if not isinstance(commande_id, str):
                    raise ValueError("commande_id doit être un UUID.")
                uuid.UUID(commande_id)
            if action == "identifiant":
                valeur = commande.get("valeur")
                if not isinstance(valeur, str) or not re.fullmatch(r"[0-9A-F]{8}", valeur):
                    raise ValueError("Identifiant serveur invalide.")
                self.id_serveur = valeur
                print(f"Identifiant serveur reçu : {valeur}", flush=True)
            elif action == "relais":
                if commande_id is None or type(commande.get("valeur")) is not bool:
                    raise ValueError("Un UUID et une valeur booléenne sont attendus.")
                self.relais = commande["valeur"]
        except (ValueError, UnicodeError) as erreur:
            print(f"Commande ignorée : {erreur}", flush=True)
            return
        self.publier_etat("commande", commande_id)

    def etat_interface(self) -> dict:
        return {
            "id": self.options.id,
            "broker": f"{self.options.host}:{self.options.port}",
            "connectee": self.pret and self.client.is_connected(),
            "relais": self.relais,
            "led": self.relais,
            "id_serveur": self.id_serveur,
            "temperature": self.temperature,
            "origine": self.derniere_origine,
            "derniere_publication": self.derniere_publication,
        }

    def commande_locale(self, action: str, valeur=None) -> None:
        if action == "bouton":
            self.relais = not self.relais
        elif action == "relais" and type(valeur) is bool:
            self.relais = valeur
        elif action == "reset":
            # Appui long : le serveur retire la prise, elle redevient « détectée ».
            self.relais = False
            self.id_serveur = None
            self._publier("disponibilite", "reset")
            self.boot_id = uuid.uuid4().hex
            self.sequence = 0
        elif action == "temperature":
            self.temperature = temperature("inconnu" if valeur is None else str(valeur))
        else:
            raise ValueError("Commande locale invalide.")
        origine = "temperature" if action == "temperature" else "bouton"
        self.publier_etat(origine)

    def console(self, ligne: str) -> None:
        mots = ligne.lower().split()
        if not mots:
            return
        if mots == ["quitter"]:
            self.actif = False
        elif mots == ["bouton"]:
            self.commande_locale("bouton")
        elif mots == ["etat"]:
            self.publier_etat("periodique")
        elif len(mots) == 2 and mots[0] == "temperature":
            try:
                self.commande_locale("temperature", mots[1])
            except argparse.ArgumentTypeError as erreur:
                print(erreur, flush=True)
                return
        elif mots == ["reset"]:
            self.commande_locale("reset")
        elif len(mots) == 2 and mots[0] == "relais" and mots[1] in ("on", "off"):
            self.commande_locale("relais", mots[1] == "on")
        else:
            print("Commandes : bouton | relais on/off | reset | temperature 45 | "
                  "temperature inconnu | etat | quitter", flush=True)

    def executer(self) -> None:
        print(f"Prise {self.options.id} → {self.options.host}:{self.options.port}", flush=True)
        self.client.connect(self.options.host, self.options.port, keepalive=15)
        limite = time.monotonic() + 8
        while not self.pret:
            self._poll()
            if time.monotonic() >= limite:
                raise ConnectionError("Le broker n'a pas confirmé la connexion et l'abonnement.")

        if self.options.interface:
            from interface_prise import InterfacePrise
            self.interface = InterfacePrise(self, self.options.port_interface)
            print(f"Interface de la prise : {self.interface.url}", flush=True)
            if not self.options.sans_navigateur:
                import webbrowser
                webbrowser.open(self.interface.url)

        lignes = Queue()
        if not self.options.sans_console:
            print("Tape 'aide' pour les commandes, Ctrl+C pour arrêter.", flush=True)
            Thread(target=lire_console, args=(lignes,), daemon=True).start()
        while self.actif:
            self._poll()
            if self.interface:
                self.interface.handle_request()
            if time.monotonic() >= self.prochain_etat:
                self.publier_etat("periodique")
            try:
                ligne = lignes.get_nowait()
            except Empty:
                continue
            self.console(ligne)

    def _poll(self) -> None:
        if self.client.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError("Connexion au broker perdue. Relance le simulateur.")

    def fermer(self) -> None:
        if self.interface:
            self.interface.server_close()
        if self.client.is_connected():
            publication = self._publier("disponibilite", "offline", retain=True)
            limite = time.monotonic() + 2
            while not publication.is_published() and time.monotonic() < limite:
                if self.client.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
                    break
            self.client.disconnect()


def main(interface: bool = False) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", "--mac", dest="id", required=True, type=identifiant_prise,
                        help="Adresse MAC simulée, par exemple 60:01:94:25:90:FD.")
    parser.add_argument("--host", default=os.environ.get("MQTT_HOST", "130.61.213.241"))
    parser.add_argument("--port", type=int, default=os.environ.get("MQTT_PORT", "20082"))
    parser.add_argument("--username", default=os.environ.get("MQTT_USERNAME", ""),
                        help="Compte MQTT. Le mot de passe se lit dans MQTT_PASSWORD.")
    parser.add_argument("--ca-file", default=os.environ.get("MQTT_CA_FILE", ""),
                        help="Certificat CA pour un broker MQTT avec TLS.")
    parser.add_argument("--temperature", type=temperature, default=22.4)
    parser.add_argument("--sans-console", action="store_true", help="Fonctionnement en arrière-plan.")
    parser.add_argument("--interface", action="store_true", default=interface,
                        help="Ouvre la prise virtuelle dans le navigateur de cette machine.")
    parser.add_argument("--port-interface", type=int, default=0,
                        help="Port HTTP local, choisi automatiquement par défaut.")
    parser.add_argument("--sans-navigateur", action="store_true",
                        help="Affiche l'adresse de l'interface sans ouvrir le navigateur.")
    options = parser.parse_args()
    if not options.host.strip() or not 1 <= options.port <= 65535:
        parser.error("L'hôte et le port du broker sont invalides.")
    if not 0 <= options.port_interface <= 65535:
        parser.error("Le port de l'interface doit être compris entre 0 et 65535.")
    simulateur = SimulateurPrise(options)
    try:
        simulateur.executer()
    except KeyboardInterrupt:
        pass
    except (OSError, ConnectionError, ValueError) as erreur:
        print(f"Erreur : {erreur}", file=sys.stderr)
        return 1
    finally:
        simulateur.fermer()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
