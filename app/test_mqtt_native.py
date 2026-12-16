"""Vérifie les blocs natifs du .aia en remplaçant seulement les composants Android."""

import json
import math
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from packager import packager


APP = Path(__file__).resolve().parent
NAMESPACE = "{http://www.w3.org/1999/xhtml}"
BROKER = "mqtts://broker.exemple.fr:8883/"


def child(node, kind, name=None):
    query = NAMESPACE + kind
    if name is not None:
        query += f"[@name='{name}']"
    return node.find(query)


class Blocs:
    """Exécute les blocs du raccordement MQTT sans émuler Android ni le réseau."""

    def __init__(self):
        self.root = ET.parse(APP / "src/Screen1.bky").getroot()
        self.procedures = {
            child(block, "field", "NAME").text: block
            for block in self.root
            if block.get("type", "").startswith("procedures_def")
        }
        self.globals = {"mode": "reel", "occupe": True, "mqttExpiration": 0,
                        "mqttProchainEtat": 0, "ecriture": False}
        self.properties = {"IsConnected": False, "IsDisconnected": True,
                           "ClientID": "mobile-test", "LastErrorMessage": "Réseau coupé"}
        self.now = 10000
        self.calls = []
        self.received = []
        self.errors = []

    def invoke(self, name, *args):
        if name == "Echec":
            self.errors.append(args[0])
            self.globals.update(occupe=False, donneesValides=False, mqttExpiration=0)
            return
        if name == "RecevoirEtat":
            self.received.append(args[0])
            return
        if name == "Rafraichir":
            self.calls.append((name, []))
            return
        procedure = self.procedures[name]
        params = [arg.get("name") for arg in child(procedure, "mutation")]
        env = dict(zip(params, args, strict=True))
        if procedure.get("type") == "procedures_defreturn":
            return self.value(procedure, "RETURN", env)
        self.statement(procedure, "STACK", env)

    def event(self, name, **params):
        event = next(block for block in self.root
                     if block.get("type") == "component_event"
                     and child(block, "mutation").get("instance_name") == "MqttNatif"
                     and child(block, "mutation").get("event_name") == name)
        self.statement(event, "DO", params)

    def connected(self):
        self.properties.update(IsConnected=True, IsDisconnected=False)
        self.event("ConnectionStateChanged", NewState=2, StateString="Connected")

    def value(self, block, name, env):
        holder = child(block, "value", name)
        return self.evaluate(holder[0], env) if holder is not None else None

    def statement(self, block, name, env):
        holder = child(block, "statement", name)
        current = holder[0] if holder is not None and len(holder) else None
        while current is not None:
            self.evaluate(current, env)
            next_holder = child(current, "next")
            current = next_holder[0] if next_holder is not None else None

    def evaluate(self, block, env):
        kind = block.get("type")
        fields = {field.get("name"): field.text or "" for field in block.findall(NAMESPACE + "field")}
        value = lambda name: self.value(block, name, env)
        if kind == "text":
            return fields.get("TEXT", "")
        if kind == "math_number":
            return float(fields["NUM"])
        if kind == "logic_boolean":
            return fields["BOOL"] == "TRUE"
        if kind == "lexical_variable_get":
            name = fields["VAR"]
            return self.globals[name[7:]] if name.startswith("global ") else env[name]
        if kind == "lexical_variable_set":
            self.globals[fields["VAR"][7:]] = value("VALUE")
            return
        if kind == "logic_operation":
            if fields["OP"] == "AND":
                return value("A") and value("B")
            return value("A") or value("B")
        if kind == "logic_negate":
            return not value("BOOL")
        if kind == "logic_compare":
            return value("A") == value("B")
        if kind == "math_compare":
            a, b = float(value("A")), float(value("B"))
            return {"EQ": a == b, "GT": a > b, "GTE": a >= b, "LTE": a <= b}[fields["OP"]]
        if kind == "math_add":
            return value("NUM0") + value("NUM1")
        if kind == "math_single":
            self.assert_operation(fields["OP"], "FLOOR")
            return math.floor(float(value("NUM")))
        if kind == "math_is_a_number":
            try:
                return math.isfinite(float(value("NUM")))
            except ValueError:
                return False
        if kind == "text_trim":
            return value("TEXT").strip()
        if kind == "text_starts_at":
            return value("TEXT").find(value("PIECE")) + 1
        if kind == "text_contains":
            return value("PIECE") in value("TEXT")
        if kind == "text_split":
            return value("TEXT").split(value("AT"))
        if kind == "lists_select_item":
            return value("LIST")[int(value("NUM")) - 1]
        if kind == "lists_length":
            return len(value("LIST"))
        if kind == "text_join":
            count = int(child(block, "mutation").get("items"))
            return "".join(str(value(f"ADD{i}")) for i in range(count))
        if kind == "dictionaries_create_with":
            count = int(child(block, "mutation").get("items"))
            return dict(value(f"ADD{i}") for i in range(count))
        if kind == "pair":
            return value("KEY"), value("VALUE")
        if kind == "dictionaries_lookup":
            return value("DICT").get(value("KEY"), value("NOTFOUND"))
        if kind == "controls_if":
            mutation = child(block, "mutation")
            branches = (int(mutation.get("elseif", "0")) if mutation is not None else 0) + 1
            for i in range(branches):
                if value(f"IF{i}"):
                    self.statement(block, f"DO{i}", env)
                    return
            self.statement(block, "ELSE", env)
            return
        if kind == "controls_choose":
            return value("THENRETURN") if value("TEST") else value("ELSERETURN")
        if kind.startswith("procedures_call"):
            mutation = child(block, "mutation")
            return self.invoke(mutation.get("name"), *(value(f"ARG{i}") for i in range(len(mutation))))
        if kind == "component_set_get":
            mutation = child(block, "mutation")
            name = mutation.get("property_name")
            if mutation.get("set_or_get") == "set":
                self.properties[name] = value("VALUE")
                return
            propre = f"{mutation.get('instance_name')}.{name}"
            return self.properties[propre] if propre in self.properties else self.properties[name]
        if kind == "component_method":
            mutation = child(block, "mutation")
            name = mutation.get("method_name")
            args = [value(f"ARG{i}") for i in range(len(block.findall(NAMESPACE + "value")))]
            if name == "SystemTime":
                return self.now
            if name == "JsonObjectEncode":
                return json.dumps(args[0])
            if name == "JsonTextDecodeWithDictionaries":
                return json.loads(args[0])
            self.calls.append((name, args))
            if name == "Connect":
                self.properties.update(IsDisconnected=False)
            elif name == "Disconnect":
                self.properties.update(IsConnected=False, IsDisconnected=True)
            return
        raise AssertionError(f"Bloc non pris en charge dans le raccordement : {kind}")

    @staticmethod
    def assert_operation(actual, expected):
        if actual != expected:
            raise AssertionError(f"Opération inattendue : {actual}")


class MqttNativeTests(unittest.TestCase):
    def setUp(self):
        self.blocs = Blocs()

    def test_adresses_mqtt_et_entrees_invalides(self):
        for address in (BROKER, BROKER.rstrip("/"), "mqtts://broker.local:8883/", "  " + BROKER + "  ",
                        "mqtt://pi:1883/", "mqtt://130.61.213.241:20082/", "mqtt://130.61.213.241:20082"):
            with self.subTest(address=address):
                self.assertTrue(self.blocs.invoke("AdresseMqttValide", address))
        for address in ("", "mqtts:/pi:1883/", "130.61.213.241:20082", "ws://pi:9001/mqtt", "http://pi", "mqtt://",
                        "mqtts://pi", "mqtt://:1883/", "mqtts://pi:0/", "mqtts://pi:65536/",
                        "mqtts://pi:18.5/", "mqtts://pi:bad/", "mqtts://pi:1883/path", "mqtt://u@pi:1883/",
                        "mqtts://pi:1883/?secret", "mqtts://pi :1883/", "mqtts://pi:NaN/", "mqtts://pi:1883/\nextra"):
            with self.subTest(address=address):
                self.assertFalse(self.blocs.invoke("AdresseMqttValide", address))

    def test_connexion_abonnements_et_demande_initiale(self):
        self.blocs.invoke("PontMqtt", {"action": "connexion", "adresse": BROKER,
                                      "utilisateur": "sae301-mobile", "mot_de_passe": "secret-test"})
        self.assertEqual(self.blocs.properties["Broker"], "broker.exemple.fr")
        self.assertEqual(int(self.blocs.properties["Port"]), 8883)
        self.assertEqual(self.blocs.properties["Protocol"], "TLS")
        self.assertEqual(self.blocs.calls[-1], ("Connect", [True]))
        self.blocs.connected()
        subscriptions = [args for name, args in self.blocs.calls if name == "Subscribe"]
        self.assertEqual(subscriptions, [["sae301/mobile/etat", 1], ["sae301/mobile/mobile-test/retour", 1]])
        name, publication = self.blocs.calls[-1]
        self.assertEqual(name, "PublishEx")
        self.assertEqual(publication[0], "sae301/mobile/mobile-test/commande")
        self.assertEqual(json.loads(publication[1]), {"action": "etat"})
        self.assertEqual(publication[2:], [False, 0])

    def test_broker_simple_sans_compte_en_tcp(self):
        self.blocs.invoke("PontMqtt", {"action": "connexion", "adresse": "mqtt://130.61.213.241:20082/",
                                      "utilisateur": "", "mot_de_passe": ""})
        self.assertEqual(self.blocs.properties["Broker"], "130.61.213.241")
        self.assertEqual(int(self.blocs.properties["Port"]), 20082)
        self.assertEqual(self.blocs.properties["Protocol"], "TCP")
        self.assertEqual(self.blocs.calls[-1], ("Connect", [True]))

    def test_toutes_les_prises_et_plus_de_commande_led(self):
        self.blocs.globals.update(occupe=False, donneesValides=True, prises=[{"id": "A"}, {"id": "B"}],
                                  ledActives=0, ledInconnues=0)
        self.blocs.properties.update(IsConnected=True, IsDisconnected=False)
        evenement = next(b for b in self.blocs.root if b.get("type") == "component_event"
                         and child(b, "mutation").get("instance_name") == "ToutesLED")
        self.blocs.statement(evenement, "DO", {})
        self.assertEqual(json.loads(self.blocs.calls[-1][1][1]), {"action": "toutes", "valeur": True})

    def test_ajout_dune_prise_detectee(self):
        self.blocs.globals.update(occupe=False, donneesValides=True)
        self.blocs.properties.update(IsConnected=True, IsDisconnected=False, Selection="6001942590FD")
        evenement = next(b for b in self.blocs.root if b.get("type") == "component_event"
                         and child(b, "mutation").get("instance_name") == "AjouterPrise")
        self.blocs.properties["Text"] = "  "
        self.blocs.statement(evenement, "DO", {})
        self.assertFalse(any(name == "PublishEx" for name, _ in self.blocs.calls))
        self.blocs.properties["Text"] = " Salon "
        self.blocs.statement(evenement, "DO", {})
        self.assertEqual(json.loads(self.blocs.calls[-1][1][1]),
                         {"action": "ajouter", "mac": "6001942590FD", "nom": "Salon"})

    def evenement(self, composant):
        return next(b for b in self.blocs.root if b.get("type") == "component_event"
                    and child(b, "mutation").get("instance_name") == composant)

    def test_ecran_de_connexion_admin(self):
        valeurs = {}
        original = self.blocs.properties
        self.blocs.properties = valeurs
        valeurs["Text"] = "admin"
        self.blocs.statement(self.evenement("SeConnecter"), "DO", {})
        self.assertIs(valeurs.get("Visible"), True)
        valeurs.clear(); valeurs["Text"] = "faux"
        self.blocs.statement(self.evenement("SeConnecter"), "DO", {})
        self.assertEqual(valeurs["Text"], "Identifiant ou mot de passe incorrect.")
        self.blocs.properties = original

    def test_envoi_de_la_limite_de_temperature(self):
        self.blocs.globals.update(occupe=False, donneesValides=True, selection="A1B2C301", active={"id": "A1B2C301", "en_ligne": True},
                                  prises=[{"id": "A1B2C301", "en_ligne": True}])
        self.blocs.properties.update(IsConnected=True, IsDisconnected=False, Text=" 28 ")
        self.blocs.statement(self.evenement("EnregistrerSeuil"), "DO", {})
        self.assertEqual(json.loads(self.blocs.calls[-1][1][1]),
                         {"action": "seuil", "id": "A1B2C301", "seuil": "28"})

    def test_horaires_avec_une_seule_plage(self):
        self.blocs.globals.update(occupe=False, donneesValides=True, selection="A1B2C301",
                                  active={"id": "A1B2C301", "en_ligne": True})
        heures = {"Debut1": "08:00", "Fin1": "09:00", "Debut2": "--:--", "Fin2": "--:--"}
        self.blocs.properties.update({f"{c}.Text": v for c, v in heures.items()})
        self.blocs.properties.update(IsConnected=True, IsDisconnected=False)
        self.blocs.statement(self.evenement("Horaires"), "DO", {})
        envoi = json.loads(self.blocs.calls[-1][1][1])
        self.assertEqual((envoi["action"], envoi["debut1"], envoi["debut2"]), ("horaires", "08:00", "--:--"))

    def test_refuse_une_connexion_sans_compte(self):
        self.blocs.invoke("PontMqtt", {"action": "connexion", "adresse": BROKER,
                                      "utilisateur": "sae301-mobile", "mot_de_passe": ""})
        self.assertFalse(any(name == "Connect" for name, _ in self.blocs.calls))
        self.assertTrue(self.blocs.errors)

    def test_etat_partage_recu_sans_terminer_la_commande(self):
        self.blocs.properties.update(IsConnected=True, IsDisconnected=False)
        command = {"action": "relais", "id": "104BB88E", "valeur": True}
        self.blocs.invoke("PontMqtt", command)
        self.assertEqual(json.loads(self.blocs.calls[-1][1][1]), command)
        state = {"prises": [{"id": "104BB88E", "relais": True}]}
        self.blocs.event("MessageReceived", Topic="sae301/mobile/etat", Message=json.dumps(state))
        self.assertEqual(self.blocs.received, [state])
        self.assertTrue(self.blocs.globals["occupe"])
        self.assertGreater(self.blocs.globals["mqttExpiration"], 0)
        self.blocs.event("MessageReceived", Topic="sae301/mobile/mobile-test/retour", Message=json.dumps(state))
        self.assertEqual(self.blocs.received, [state, state])
        self.assertEqual(self.blocs.globals["mqttExpiration"], 0)
        self.assertFalse(self.blocs.globals["occupe"])
        self.blocs.event("MessageReceived", Topic="sae301/mobile/etat", Message=json.dumps(state))
        self.assertEqual(len(self.blocs.received), 3)

    def test_erreur_et_delai_de_reponse(self):
        self.blocs.properties.update(IsConnected=True, IsDisconnected=False)
        self.blocs.invoke("PublierMqtt", {"action": "etat"})
        self.blocs.now += 4000
        self.blocs.invoke("MqttTick")
        self.assertFalse(self.blocs.errors)
        self.blocs.now += 1000
        self.blocs.invoke("MqttTick")
        self.assertIn("Raspberry Pi", self.blocs.errors[-1])
        self.assertEqual(self.blocs.globals["mqttExpiration"], 0)
        self.blocs.invoke("PublierMqtt", {"action": "etat"})
        self.blocs.event("MessageReceived", Topic="sae301/mobile/mobile-test/retour", Message='{"erreur":"Hors ligne"}')
        self.assertEqual(self.blocs.errors[-1], "Hors ligne")

    def test_deconnexion_et_effacement_du_mot_de_passe(self):
        self.blocs.invoke("PontMqtt", {"action": "connexion", "adresse": BROKER,
                                      "utilisateur": "compte", "mot_de_passe": "secret-test"})
        self.assertEqual(self.blocs.properties["UserPassword"], "secret-test")
        self.blocs.connected()
        self.assertEqual(self.blocs.properties["UserPassword"], "")
        self.blocs.globals["mode"] = "hors_ligne"
        count = len(self.blocs.calls)
        self.blocs.invoke("MqttTick")
        self.blocs.event("MessageReceived", Topic="sae301/mobile/etat", Message='{"prises":[]}')
        self.assertEqual(len(self.blocs.calls), count)
        self.assertFalse(self.blocs.received)
        self.blocs.connected()
        self.assertEqual(self.blocs.calls[-1], ("Disconnect", []))

    def test_reconnexion_et_coupure(self):
        self.blocs.properties.update(IsConnected=True, IsDisconnected=False)
        self.blocs.invoke("PontMqtt", {"action": "connexion", "adresse": BROKER, "utilisateur": "sae301-mobile", "mot_de_passe": "secret-test"})
        self.assertEqual([name for name, _ in self.blocs.calls], ["Disconnect", "Connect"])
        self.blocs.event("ConnectionStateChanged", NewState=4, StateString="ConnectionAborted")
        self.assertIn("Réseau coupé", self.blocs.errors[-1])
        self.assertFalse(self.blocs.properties["TimerEnabled"])

    def test_archive_et_contrat_de_lextension(self):
        packager()
        metadata_file = "de.ullisroboterseite.ursai2pahomqtt/components.json"
        with ZipFile(APP / "extensions/de.ullisroboterseite.ursai2pahomqtt.aix") as extension:
            metadata = json.loads(extension.read(metadata_file))[0]
            with ZipFile(APP / "PriseWifiSAE301.aia") as project:
                self.assertIsNone(project.testzip())
                self.assertNotIn("assets/mqtt.js", project.namelist())
                for entry in extension.infolist():
                    if not entry.is_dir():
                        self.assertEqual(project.read("assets/external_comps/" + entry.filename), extension.read(entry))
                properties = dict(
                    line.split("=", 1)
                    for line in project.read("youngandroidproject/project.properties").decode().splitlines()
                    if "=" in line
                )
                screen = "src/" + properties["main"].replace(".", "/")
                for suffix in ("scm", "bky"):
                    self.assertEqual(
                        project.read(f"{screen}.{suffix}"),
                        (APP / f"src/Screen1.{suffix}").read_bytes(),
                    )
                form = json.loads(project.read(f"{screen}.scm").decode().split("$JSON\n")[1].split("\n|#")[0])
                mqtt = next(
                    component for component in form["Properties"]["$Components"]
                    if component["$Name"] == "MqttNatif"
                )
                self.assertEqual(mqtt["$Type"], metadata["name"])
                components = [form["Properties"]]
                versions_by_type = {}
                while components:
                    component = components.pop()
                    component_type = component["$Type"]
                    version = component["$Version"]
                    self.assertEqual(versions_by_type.setdefault(component_type, version), version, component_type)
                    components.extend(component.get("$Components", []))
                blocks = ET.fromstring(project.read(f"{screen}.bky"))
                versions = child(blocks, "yacodeblocks")
                self.assertIsNotNone(versions)
                self.assertEqual(versions.get("ya-version"), form["YaVersion"])
                self.assertEqual(versions.get("language-version"), "39")
        methods = {method["name"]: method for method in metadata["methods"]}
        properties = {prop["name"] for prop in metadata["blockProperties"]}
        events = {event["name"]: event for event in metadata["events"]}
        for block in self.blocs.root.iter(NAMESPACE + "block"):
            mutation = child(block, "mutation")
            if mutation is None or mutation.get("instance_name") != "MqttNatif":
                continue
            self.assertEqual(mutation.get("component_type"), "UrsPahoMqttClient")
            kind = block.get("type")
            if kind == "component_method":
                method = methods[mutation.get("method_name")]
                self.assertEqual(len(block.findall(NAMESPACE + "value")), len(method["params"]))
            elif kind == "component_set_get":
                self.assertIn(mutation.get("property_name"), properties)
            elif kind == "component_event":
                self.assertIn(mutation.get("event_name"), events)
        block_ids = [block.get("id") for block in self.blocs.root.iter(NAMESPACE + "block")]
        self.assertEqual(len(block_ids), len(set(block_ids)))


if __name__ == "__main__":
    unittest.main()
