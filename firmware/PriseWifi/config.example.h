#pragma once

// Copier ce fichier en sae301_config.h et l'adapter.

// Broker MQTT commun au Raspberry Pi, aux prises et à l'application.
#define MQTT_HOST "130.61.213.241"
#define MQTT_PORT 20082
// Compte des prises sur le broker (laisser "" si le broker n'en demande pas).
#define MQTT_USER ""
#define MQTT_PASSWORD ""
// Mot de passe du Wi-Fi « SAE301-… » ouvert par la prise à la première installation.
#define AP_PASSWORD "prise1234"

// Broches : décommenter pour le banc d'essai Feather HUZZAH (sinon broches du PCB).
// #define BROCHE_LED 5
// #define BROCHE_SONDE 4
// #define BROCHE_BOUTON 13

// Laisser vide pour du MQTT simple. Pour MQTT/TLS : certificat racine PEM du broker
// (et mettre le port TLS dans MQTT_PORT).
static const char TRUSTED_CA[] = R"PEM()PEM";
