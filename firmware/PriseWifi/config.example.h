#pragma once

#define SERVER_URL "https://lerb.freeboxos.fr/installation/prise/"
#define MQTT_HOST "mqtt.example.org"
#define MQTT_PORT 8883
#define MQTT_USER "sae301-prises"
#define MQTT_PASSWORD "A_CONFIGURER"
#define INSTALL_TOKEN "A_CONFIGURER"
#define AP_PASSWORD "A_CONFIGURER"
// Certificats racines PEM réels de Django et du broker. Plusieurs PEM peuvent
// être concaténés dans cette chaîne. La vérification TLS reste obligatoire.
static const char TRUSTED_CA[] = R"PEM()PEM";
