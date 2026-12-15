#include <ArduinoJson.h>
#include <DallasTemperature.h>
#include <ESP8266WiFi.h>
#include <LittleFS.h>
#include <OneWire.h>
#include <PubSubClient.h>
#include <WiFiClientSecureBearSSL.h>
#include <WiFiManager.h>
#include <ctype.h>
#include <time.h>
extern "C" {
#include <user_interface.h>
}

#if __has_include("sae301_config.h")
#include "sae301_config.h"
#else
#include "config.example.h"
#endif

// Broches : valeurs du PCB par défaut, modifiables dans sae301_config.h
// (Feather HUZZAH du banc d'essai : LED 5, SONDE 4, BOUTON 13).
#ifndef BROCHE_RELAIS
#define BROCHE_RELAIS 14
#endif
#ifndef BROCHE_LED
#define BROCHE_LED 13
#endif
#ifndef BROCHE_SONDE
#define BROCHE_SONDE 12
#endif
#ifndef BROCHE_BOUTON
#define BROCHE_BOUTON 0
#endif
constexpr uint8_t RELAIS = BROCHE_RELAIS, LED = BROCHE_LED, SONDE = BROCHE_SONDE, BOUTON = BROCHE_BOUTON;
constexpr unsigned long PERIODE_ETAT = 10000, APPUI_LONG = 5000;
constexpr char FICHIER_ID[] = "/id";

WiFiManager wifi;
// MQTT simple si TRUSTED_CA est vide, MQTT/TLS sinon.
WiFiClient liaisonSimple;
BearSSL::WiFiClientSecure liaisonTls;
PubSubClient mqtt;
OneWire bus(SONDE);
DallasTemperature sonde(&bus);
// identifiant = adresse MAC (topics MQTT) ; idServeur = identifiant à 8 caractères
// donné par le serveur à l'ajout de la prise, gardé en flash (CdC5.1).
String identifiant, idServeur, bootId, topic;
bool relais = false, led = false, temperatureConnue = false, flashDisponible = false;
bool provisionne = false, portailDemarre = false, boutonBrut = HIGH, boutonStable = HIGH;
float temperature = 0;
unsigned long sequence = 0, dernierEtat = 0, prochaineConnexion = 0, debutWifi = 0;
unsigned long dernierBouton = 0, debutAppui = 0, debutMesure = 0;

String aleatoireHex() {
  char valeur[33];
  for (size_t i = 0; i < 4; ++i) {
    snprintf(valeur + 8 * i, 9, "%08lx", static_cast<unsigned long>(os_random()));
  }
  return String(valeur);
}

bool hexadecimal(const String& valeur, unsigned taille, bool majuscules) {
  if (valeur.length() != taille) return false;
  for (unsigned i = 0; i < taille; ++i) {
    char ch = valeur[i];
    if (!(ch >= '0' && ch <= '9') &&
        !(majuscules ? ch >= 'A' && ch <= 'F' : ch >= 'a' && ch <= 'f')) return false;
  }
  return true;
}

String lireFlash(const char* chemin, size_t taille) {
  File fichier = LittleFS.open(chemin, "r");
  if (!fichier || fichier.size() != taille) return "";
  return fichier.readString();
}

bool ecrireFlash(const char* chemin, const String& valeur) {
  const char* temporaire = "/ecriture";
  File fichier = LittleFS.open(temporaire, "w");
  if (!fichier) return false;
  size_t ecrits = fichier.print(valeur);
  fichier.close();
  return ecrits == valeur.length() && LittleFS.rename(temporaire, chemin);
}

void sortie(uint8_t broche, bool valeur) {
  digitalWrite(broche, valeur ? HIGH : LOW);
  if (broche == RELAIS) relais = valeur;
  else led = valeur;
}

void etat(const char* origine, const char* commande = nullptr) {
  if (!mqtt.connected()) return;
  StaticJsonDocument<384> doc;
  doc["id"] = identifiant;
  if (idServeur.isEmpty()) doc["id_serveur"] = nullptr;
  else doc["id_serveur"] = idServeur;
  doc["boot_id"] = bootId;
  doc["sequence"] = ++sequence;
  doc["origine"] = origine;
  doc["commande_id"] = commande;
  doc["relais"] = relais;
  doc["led"] = led;
  if (temperatureConnue) doc["temperature"] = temperature;
  else doc["temperature"] = nullptr;
  char message[384];
  const size_t taille = serializeJson(doc, message, sizeof(message));
  if (mqtt.publish((topic + "/etat").c_str(), reinterpret_cast<const uint8_t*>(message), taille)) {
    dernierEtat = millis();
  }
}

void commandeMqtt(char*, byte* octets, unsigned taille) {
  StaticJsonDocument<256> demande;
  if (deserializeJson(demande, octets, taille)) return;
  const char* action = demande["action"] | "";
  const char* commande = demande["commande_id"] | "";
  if (strlen(commande) != 36) return;
  for (unsigned i = 0; i < 36; ++i) {
    if ((i == 8 || i == 13 || i == 18 || i == 23) ? commande[i] != '-'
        : !isxdigit(static_cast<unsigned char>(commande[i]))) return;
  }
  if (strcmp(action, "etat") == 0) {
    etat("commande", commande);
    return;
  }
  if (strcmp(action, "identifiant") == 0) {
    String id = demande["valeur"] | "";
    if (hexadecimal(id, 8, true) && id != idServeur && (!flashDisponible || ecrireFlash(FICHIER_ID, id))) {
      idServeur = id;
      Serial.println("Identifiant serveur : " + idServeur);
    }
    etat("commande", commande);
    return;
  }
  // PubSubClient ne transmet pas le flag retained au callback. L'expiration
  // empêche l'exécution d'une ancienne commande livrée au réabonnement.
  if (!demande["expire_le"].is<unsigned long>() ||
      demande["expire_le"].as<unsigned long>() <= static_cast<unsigned long>(time(nullptr))) return;
  if (!demande["valeur"].is<bool>()) return;
  bool valeur = demande["valeur"].as<bool>();
  // La LED est seulement un témoin : elle suit toujours le relais.
  if (strcmp(action, "relais") != 0) return;
  sortie(RELAIS, valeur);
  sortie(LED, valeur);
  etat("commande", commande);
}

void traiterBouton(unsigned long maintenant) {
  const bool brut = digitalRead(BOUTON);
  if (brut != boutonBrut) {
    boutonBrut = brut;
    dernierBouton = maintenant;
  }
  if (brut == boutonStable || maintenant - dernierBouton < 35) return;
  boutonStable = brut;
  if (brut == LOW) {
    debutAppui = maintenant;
  } else if (maintenant - debutAppui >= APPUI_LONG) {
    sortie(RELAIS, false);
    sortie(LED, false);
    etat("bouton");
    if (mqtt.connected()) {
      // « reset » non conservé : le serveur retire la prise, elle sera
      // de nouveau « détectée » et recevra un nouvel identifiant (CdC5.2).
      mqtt.publish((topic + "/disponibilite").c_str(), "reset", false);
      mqtt.publish((topic + "/disponibilite").c_str(), "offline", true);
      mqtt.loop();
      delay(200);
    }
    mqtt.disconnect();
    if (flashDisponible) LittleFS.remove(FICHIER_ID);
    wifi.resetSettings();
    ESP.restart();
  } else {
    sortie(RELAIS, !relais);
    sortie(LED, relais);
    etat("bouton");
  }
}

void mesurer(unsigned long maintenant) {
  if (maintenant - debutMesure < 2000) return;
  float mesure = sonde.getTempCByIndex(0);
  bool valide = mesure >= -55 && mesure <= 125;
  bool changee = valide != temperatureConnue || (valide && fabsf(mesure - temperature) >= 0.25f);
  temperatureConnue = valide;
  temperature = mesure;
  sonde.requestTemperatures();
  debutMesure = maintenant;
  if (changee) etat("temperature");
}

void setup() {
  digitalWrite(RELAIS, LOW);
  digitalWrite(LED, LOW);
  pinMode(RELAIS, OUTPUT);
  pinMode(LED, OUTPUT);
  pinMode(BOUTON, INPUT_PULLUP);
  Serial.begin(115200);
  sonde.begin();
  sonde.setWaitForConversion(false);
  sonde.requestTemperatures();
  flashDisponible = LittleFS.begin();
  if (flashDisponible) idServeur = lireFlash(FICHIER_ID, 8);
  if (!hexadecimal(idServeur, 8, true)) idServeur = "";
  WiFi.mode(WIFI_STA);
  identifiant = WiFi.macAddress();
  identifiant.replace(":", "");
  identifiant.toUpperCase();
  topic = "sae301/prises/" + identifiant;
  bootId = aleatoireHex();
  Serial.println("\nAdresse MAC : " + identifiant + "  identifiant serveur : " +
                 (idServeur.isEmpty() ? String("(pas encore ajoutée)") : idServeur));
  provisionne = strcmp(AP_PASSWORD, "A_CONFIGURER") != 0 && strlen(AP_PASSWORD) >= 8;
  if (!provisionne) {
    Serial.println("AP_PASSWORD manquant (8 caractères minimum) : bouton et sonde seulement.");
    return;
  }
  if (strlen(TRUSTED_CA) > 0) {
    static BearSSL::X509List ca(TRUSTED_CA);
    liaisonTls.setTrustAnchors(&ca);
    liaisonTls.setTimeout(3000);
    mqtt.setClient(liaisonTls);
  } else {
    mqtt.setClient(liaisonSimple);
  }
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(commandeMqtt);
  mqtt.setBufferSize(512);
  mqtt.setSocketTimeout(2);
  wifi.setConfigPortalBlocking(false);
  WiFi.begin();
  configTime(0, 0, "pool.ntp.org", "time.cloudflare.com");
  debutWifi = millis();
}

void loop() {
  unsigned long maintenant = millis();
  traiterBouton(maintenant);
  mesurer(maintenant);
  if (!provisionne) return;
  wifi.process();
  if (WiFi.status() != WL_CONNECTED) {
    if (!portailDemarre && maintenant - debutWifi >= 15000) {
      String nom = "SAE301-" + String(ESP.getChipId(), HEX);
      portailDemarre = true;
      wifi.startConfigPortal(nom.c_str(), AP_PASSWORD);
    }
    return;
  }
  if (mqtt.connected()) {
    mqtt.loop();
    if (maintenant - dernierEtat >= PERIODE_ETAT) etat("periodique");
    return;
  }
  if (time(nullptr) < 1700000000 || static_cast<long>(maintenant - prochaineConnexion) < 0) return;
  prochaineConnexion = maintenant + 10000;
  String client = "sae301-prise-" + identifiant;
  String presence = topic + "/disponibilite";
  const char* utilisateur = strlen(MQTT_USER) ? MQTT_USER : nullptr;
  const char* motDePasse = strlen(MQTT_PASSWORD) ? MQTT_PASSWORD : nullptr;
  if (!mqtt.connect(client.c_str(), utilisateur, motDePasse, presence.c_str(), 1, true, "offline")) {
    Serial.printf("MQTT %s:%d refusé (rc=%d)\n", MQTT_HOST, MQTT_PORT, mqtt.state());
    return;
  }
  Serial.println("MQTT connecté");
  if (!mqtt.subscribe((topic + "/commande").c_str(), 1) ||
      !mqtt.publish(presence.c_str(), "online", true)) {
    mqtt.disconnect();
    return;
  }
  etat("demarrage");
}
