# Validation par cahier des charges

Cette recette prépare les démonstrations du sujet et du barème. Aucune case
n'est validée par la seule création de l'architecture. Conserver, pour chaque
essai, le résultat, la version du code et une capture ou un journal utile.

| CdC | Critères du barème | Essai et résultat attendu |
| --- | --- | --- |
| 1 | 1 à 4 | Présenter les critères de choix classés, les composants justifiés, le schéma et le routage EasyEDA. |
| 1 | 5 et 6 | Appuyer sur le bouton de chaque prise : relais et LED réagissent localement, même sans connexion au Pi. |
| 1 | 7 à 9 | Depuis le site, commander séparément les deux prises. Vérifier leur retour réel et l'affichage après un appui physique. |
| 1 | 10 | Définir deux plages dans la configuration du Pi, les activer depuis le site et observer les transitions sans navigateur ouvert. |
| 1 | 11 à 14 | Si les LED GPIO du Pi sont réalisées, vérifier relais et activation du programme pour chacune des deux prises. |
| 2 | 15 à 17 | Depuis Android en mode réel, commander les deux prises et voir un changement effectué avec leur bouton physique. |
| 2 | 18 | Modifier les deux plages sur le site ; constater qu'elles sont conservées après redémarrage. |
| 2 | 19 et 20 | Vérifier le mot de passe, l'accès anonyme refusé et HTTPS avec un certificat accepté par le navigateur. |
| 2 | 21 | Refuser une connexion MQTT anonyme ; faire fonctionner les deux prises sur le broker privé. |
| 3 | 22 et 23 | Tester « toutes les prises » ON, OFF et les états mixtes après commandes individuelles depuis le site et Android (les LED suivent les relais). |
| 3 | 24 à 27 | Afficher la température en série, sur le site et sur Android ; pendant la conversion du DS18B20, vérifier que bouton et MQTT restent réactifs. |
| 3 | 28 | Partir d'une prise sans configuration, choisir le WiFi depuis son AP puis constater sa connexion en STA. |
| 3 | 29 | Se connecter depuis Android avec un utilisateur/mot de passe ; refuser un mot de passe faux et un jeton révoqué. |
| 3 | 30 | Modifier les deux plages depuis Android et vérifier les valeurs sur le site. |
| 4 | 31 à 34 | Changer le relais, puis franchir le seuil de température : notification Android et indicateurs web/Android. Vérifier aussi la notification Pushbullet application fermée. |
| 4 | 35 et 36 | Recevoir un mail et un SMS pour un nouvel épisode de dépassement, sans nouvel envoi à chaque mesure. |
| 5 | 37 et 38 | Ajouter la prise par sa MAC depuis le site ou Android, observer l'identifiant de 8 caractères reçu (moniteur série), couper l'alimentation et retrouver le même identifiant. |
| 5 | 39 | Faire un appui long : relais OFF, retour AP, prise retirée du site puis nouvel identifiant après un nouvel ajout. |
| 5 | 40 | Renommer depuis le site et Android ; vérifier que l'identifiant en base reste inchangé. |

Les points annoncés sont CdC1 : 350, CdC2 : 270, CdC3 : 260, CdC4 : 170,
CdC5 : 150, soit 1 200 points. Les lignes 4 et 11 à 14 du barème n'ont pas
de points individuels renseignés ; ne pas leur attribuer un score inventé.

## Essais d'intégration à prévoir

| Cas | Attendu |
| --- | --- |
| Prise débranchée ou WiFi coupé | Passage hors ligne ; la commande échoue sans afficher un faux succès. |
| Retour de commande perdu | HTTP 409 dans le délai client ; l'état suivant peut réconcilier le dernier état connu. |
| Commande MQTT dupliquée | Aucun basculement supplémentaire ; réponse avec le même UUID. |
| Redémarrage du Pi | Un seul service IoT, configuration conservée, prises revalidées par un état frais et programme recalculé. |
| Base sollicitée par le site et le service | Pas de perte de commande ou d'état ; transactions courtes et traitement des verrous. |
| Plage nocturne ou plages superposées | Passage par minuit et union des plages corrects ; aucune coupure au milieu d'un chevauchement. |
| Heure d'été et heure d'hiver | Application de l'heure civile Europe/Paris, sans double commande contradictoire lors d'une heure répétée. |
| Commande manuelle pendant une plage | Valeur manuelle conservée jusqu'à la prochaine transition programmée définie dans l'architecture. |
| Température invalide ou capteur absent | Température inconnue affichée ; aucune fausse mesure normale. |
| Dépassement prolongé | Un seul événement par épisode ; reprises d'envoi bornées pour mail et SMS. |
| Identifiant perdu par la prise | Le Pi renvoie l'identifiant tant que l'état de la prise ne le contient pas. |
| Commande globale partiellement confirmée | Erreur signalée, états confirmés conservés et résultat mixte ou inconnu affiché. |

Les tests du serveur couvrent les formulaires Django, les horaires, les
commandes MQTT du mobile et les alertes. Le projet App Inventor est raccordé
en MQTT simple ou MQTT/TLS. L'ajout des prises par adresse MAC est implémenté côté serveur, firmware et application.
La [recette CdC2 à CdC5](recette-cdc2-a-cdc5.md) décrit les essais restant sur
téléphone, avec les prises physiques et avec les fournisseurs d'alertes.

Sources : [sujet](../sujet/SAE301_Projet_PriseElectriqueWifi_FI_2026_27.pdf) et
[barème](../sujet/BaremeFI2027.pdf).
