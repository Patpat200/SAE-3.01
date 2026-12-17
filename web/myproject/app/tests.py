"""Tests des formulaires, des commandes MQTT, des horaires et des alertes."""

import json
import uuid
from collections import deque
from datetime import datetime, time, timedelta, timezone as utc
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from app.models import Commande, Evenement, Notification, PlageHoraire, Prise
from app.integrations.mqtt import TransportMQTT
from app.services.horaires import appliquer_horaires, dans_plage
from app.services.iot import distribuer_commandes, traiter_messages
from app.services.notifications import envoyer_notifications
from app.services.prises import commander, creer_commandes, expirer_commandes
from app.services.retours import recevoir_etat
from app.services.mobile import etat_mobile, publier_mobile, recevoir_commande_mobile


class TransportTest:
    """Double du réseau seulement : la base et les services restent réels."""
    connecte = True

    def __init__(self) -> None:
        """Prépare les files utilisées à la place du réseau."""
        self.messages = deque()
        self.publications = []
        self.topics = []
        self.demandes_mobile = []
        self.dernier_etat_mobile = ""

    def publier(self, identifiant, donnees) -> bool:
        """Garde une commande publiée pour la vérifier dans le test."""
        self.publications.append((identifiant, donnees))
        return True

    def publier_topic(self, topic: str, donnees: dict, retained: bool = False) -> bool:
        """Conserve les publications destinées au téléphone."""
        self.topics.append((topic, donnees, retained))
        return True


class TransportResilienceTests(SimpleTestCase):
    """Vérifications des erreurs de connexion au broker."""
    def test_broker_inaccessible_signale_erreur(self) -> None:
        """Laisse remonter une erreur de connexion au broker."""
        transport = TransportMQTT()
        with patch("socket.create_connection", side_effect=ConnectionRefusedError):
            with self.assertRaises(ConnectionRefusedError):
                transport.connecter()
        self.assertFalse(transport.connecte)



class BaseTest(TestCase):
    """Données communes aux tests des prises."""
    @classmethod
    def setUpTestData(cls) -> None:
        """Crée le compte de test pour les pages Django."""
        cls.utilisateur = get_user_model().objects.create_superuser("louis", "", "mot-de-passe-test")

    def prise(self, identifiant="A1B2C301", **valeurs) -> Prise:
        """Crée une prise joignable pour le test. Son adresse MAC est « 6001 » + l'identifiant."""
        return Prise.objects.create(id=identifiant, identifiant_mqtt="6001" + identifiant, nom="Lampe",
            connectee=True, derniere_vue=timezone.now(), **valeurs)

    def message(self, prise, sequence=1, **valeurs) -> dict:
        """Prépare un message d'état MQTT."""
        message = {"id": prise.identifiant_mqtt, "id_serveur": prise.pk, "boot_id": "boot1", "sequence": sequence,
                   "commande_id": None, "origine": "periodique", "relais": False,
                   "led": False, "temperature": 22.4}
        message.update(valeurs)
        return message

    def plages(self, prise) -> None:
        """Ajoute deux plages quotidiennes à la prise."""
        PlageHoraire.objects.create(prise=prise, numero=1, debut=time(8), fin=time(10))
        PlageHoraire.objects.create(prise=prise, numero=2, debut=time(18), fin=time(22))



class RetoursTests(BaseTest):
    """Vérifications des états reçus depuis les prises."""
    def test_doublon_et_message_invalide_ignores(self) -> None:
        """Ignore les doublons et refuse les valeurs incorrectes."""
        prise = self.prise()
        self.assertTrue(recevoir_etat(prise.identifiant_mqtt, self.message(prise, relais=True)))
        self.assertFalse(recevoir_etat(prise.identifiant_mqtt, self.message(prise, relais=False)))
        self.assertTrue(Prise.objects.get().relais)
        for message in (self.message(prise, id="FFFFFFFF"), self.message(prise, temperature=float("nan")),
                        self.message(prise, relais=1), self.message(prise, sequence=-1)):
            with self.subTest(message=message), self.assertRaises(ValueError):
                recevoir_etat(prise.identifiant_mqtt, message)

    def test_confirmation_exige_uuid_valeur_et_prise(self) -> None:
        """Confirme seulement la commande qui correspond au retour de la prise."""
        prise = self.prise()
        commande = creer_commandes([prise], "relais", True)[0]
        Commande.objects.filter(pk=commande.pk).update(statut="envoyee")
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, commande_id=str(commande.pk), origine="commande", relais=False))
        commande.refresh_from_db()
        self.assertEqual(commande.statut, "envoyee")
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, sequence=2, commande_id=str(uuid.uuid4()), origine="commande", relais=True))
        commande.refresh_from_db()
        self.assertEqual(commande.statut, "envoyee")
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, sequence=3, commande_id=str(commande.pk), origine="commande", relais=True))
        commande.refresh_from_db()
        self.assertEqual(commande.statut, "confirmee")

    def test_retour_tardif_actualise_sans_confirmer(self) -> None:
        """Met à jour un état tardif sans confirmer une commande expirée."""
        prise = self.prise()
        commande = creer_commandes([prise], "relais", True)[0]
        Commande.objects.filter(pk=commande.pk).update(statut="envoyee", expire_le=timezone.now() - timedelta(seconds=1))
        expirer_commandes()
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, commande_id=str(commande.pk), origine="commande", relais=True))
        commande.refresh_from_db()
        self.assertEqual(commande.statut, "expiree")
        self.assertTrue(Prise.objects.get().relais)

    def test_une_commande_en_cours_par_prise(self) -> None:
        """Refuse une deuxième commande tant que la première attend sa réponse."""
        prise = self.prise()
        creer_commandes([prise], "relais", True)
        with self.assertRaises(ValueError):
            creer_commandes([prise], "relais", True)

    def test_disponibilite_retained_ne_valide_pas_presence(self) -> None:
        """Attend un état frais avant de considérer la prise en ligne."""
        prise = self.prise()
        transport = TransportTest()
        transport.messages.extend([("connexion", None, False),
            (f"sae301/prises/{prise.identifiant_mqtt}/disponibilite", b"online", True),
            (f"sae301/prises/{prise.identifiant_mqtt}/etat", json.dumps(self.message(prise)).encode(), True)])
        traiter_messages(transport)
        self.assertFalse(Prise.objects.get().en_ligne)
        self.assertEqual(transport.publications[0][1]["action"], "etat")
        transport.messages.append((f"sae301/prises/{prise.identifiant_mqtt}/etat", json.dumps(self.message(prise)).encode(), False))
        traiter_messages(transport)
        self.assertTrue(Prise.objects.get().en_ligne)

    def test_message_invalide_ne_bloque_pas_le_suivant(self) -> None:
        """Passe au message suivant après un JSON invalide."""
        prise = self.prise()
        transport = TransportTest()
        transport.messages.extend([(f"sae301/prises/{prise.identifiant_mqtt}/etat", b"invalid", False),
            (f"sae301/prises/{prise.identifiant_mqtt}/etat", json.dumps(self.message(prise)).encode(), False)])
        traiter_messages(transport)
        self.assertEqual(Prise.objects.get().temperature, 22.4)

    def test_commande_expiree_jamais_publiee(self) -> None:
        """Ne publie pas une commande dont le délai est dépassé."""
        prise = self.prise()
        commande = creer_commandes([prise], "relais", True)[0]
        Commande.objects.filter(pk=commande.pk).update(expire_le=timezone.now() - timedelta(seconds=1))
        transport = TransportTest()
        distribuer_commandes(transport)
        self.assertEqual(transport.publications, [])

    def test_prises_non_enregistrees_ne_sont_pas_creees_par_mqtt(self) -> None:
        """Ignore les états d'une prise qui n'est pas enregistrée."""
        prise = Prise(id="FFFFFFFF")
        self.assertFalse(recevoir_etat(prise.identifiant_mqtt, self.message(prise)))
        self.assertFalse(Prise.objects.exists())

    def test_etat_trop_ancien_passe_hors_ligne(self) -> None:
        """Considère la prise hors ligne quand son dernier état est trop ancien."""
        prise = self.prise()
        Prise.objects.filter(pk=prise.pk).update(derniere_vue=timezone.now() - timedelta(seconds=31))
        prise.refresh_from_db()
        self.assertFalse(prise.en_ligne)

    def test_coupure_et_nouveau_boot_rearment_programme(self) -> None:
        """Recalcule le programme après un redémarrage de la prise."""
        prise = self.prise(programme=True, programme_cible=True, boot_id="ancien", sequence=99)
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, boot_id="nouveau", sequence=0))
        prise.refresh_from_db()
        self.assertIsNone(prise.programme_cible)
        self.assertEqual(prise.sequence, 0)


class HorairesTests(BaseTest):
    """Vérifications des plages et de l’heure locale."""
    def test_limites_et_passage_minuit(self) -> None:
        """Vérifie les bornes horaires et les plages nocturnes."""
        for heure, debut, fin, resultat in [(time(8), time(8), time(10), True),
            (time(10), time(8), time(10), False), (time(23), time(22), time(6), True),
            (time(2), time(22), time(6), True), (time(12), time(22), time(6), False),
            (time(8), time(8), time(8), False)]:
            self.assertEqual(dans_plage(heure, debut, fin), resultat)

    def test_une_seule_plage_et_activation_automatique(self) -> None:
        """Enregistrer une plage (la 2e vide) active le programme et pilote le relais."""
        prise = self.prise()
        commander({"action": "horaires", "id": prise.id, "debut1": "08:00", "fin1": "09:00",
                   "debut2": "", "fin2": ""})
        prise.refresh_from_db()
        self.assertTrue(prise.programme)
        self.assertEqual(prise.plages.count(), 1)
        paris = ZoneInfo("Europe/Paris")
        appliquer_horaires(datetime(2026, 11, 25, 8, 30, tzinfo=paris))
        self.assertTrue(Commande.objects.get().valeur)
        # Depuis l'app, une plage 2 non choisie arrive en « --:-- ».
        commander({"action": "horaires", "id": prise.id, "debut1": "10:00", "fin1": "11:00",
                   "debut2": "--:--", "fin2": "--:--"})
        self.assertEqual(prise.plages.count(), 1)

    def test_programme_sans_plage_refuse(self) -> None:
        prise = self.prise()
        with self.assertRaisesMessage(ValueError, "au moins une plage"):
            commander({"action": "programme", "id": prise.id, "valeur": True})

    def test_manuel_conserve_jusqua_prochaine_transition(self) -> None:
        """Conserve une commande manuelle jusqu'au changement de plage."""
        prise = self.prise(programme=True)
        self.plages(prise)
        paris = ZoneInfo("Europe/Paris")
        appliquer_horaires(datetime(2026, 11, 25, 8, 30, tzinfo=paris))
        commande = Commande.objects.get()
        self.assertTrue(commande.valeur)
        Commande.objects.filter(pk=commande.pk).update(statut="confirmee")
        # L'utilisateur a éteint pendant la plage.
        Prise.objects.filter(pk=prise.pk).update(relais=False)
        appliquer_horaires(datetime(2026, 11, 25, 9, 30, tzinfo=paris))
        self.assertEqual(Commande.objects.count(), 1)
        appliquer_horaires(datetime(2026, 11, 25, 12, tzinfo=paris))
        self.assertEqual(Commande.objects.count(), 1)
        appliquer_horaires(datetime(2026, 11, 25, 18, 30, tzinfo=paris))
        self.assertEqual(Commande.objects.count(), 2)

    def test_union_des_plages(self) -> None:
        """Garde le relais allumé pendant le chevauchement des plages."""
        prise = self.prise(programme=True, relais=True, programme_cible=True)
        PlageHoraire.objects.create(prise=prise, numero=1, debut=time(8), fin=time(12))
        PlageHoraire.objects.create(prise=prise, numero=2, debut=time(10), fin=time(14))
        appliquer_horaires(datetime(2026, 11, 25, 12, 30, tzinfo=ZoneInfo("Europe/Paris")))
        self.assertFalse(Commande.objects.exists())

    def test_fuseau_et_heure_hiver_repetee(self) -> None:
        """Utilise l'heure de Paris lors du changement d'heure."""
        prise = self.prise(programme=True)
        PlageHoraire.objects.create(prise=prise, numero=1, debut=time(2), fin=time(3))
        PlageHoraire.objects.create(prise=prise, numero=2, debut=time(18), fin=time(19))
        appliquer_horaires(datetime(2026, 10, 25, 0, 30, tzinfo=utc.utc))
        self.assertTrue(Commande.objects.get().valeur)
        Commande.objects.update(statut="confirmee")
        appliquer_horaires(datetime(2026, 10, 25, 1, 30, tzinfo=utc.utc))
        self.assertEqual(Commande.objects.count(), 1)

    def test_contrainte_base_plage_vide(self) -> None:
        """Refuse une plage avec deux heures identiques."""
        prise = self.prise()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PlageHoraire.objects.create(prise=prise, numero=1, debut=time(8), fin=time(8))


@override_settings(ALERT_EMAIL_TO=["test@example.test"], FREE_MOBILE_SMS_USER="12345678",
                   FREE_MOBILE_SMS_KEY="cle-de-test")
class AlertesTests(BaseTest):
    """Vérifications des dépassements de température et des envois."""
    def test_episode_unique_et_hysteresis(self) -> None:
        """Crée une alerte par dépassement et attend le retour sous le seuil."""
        prise = self.prise(seuil_temperature=30)
        for sequence, temperature in enumerate((31, 32, None, 29, 28), 1):
            recevoir_etat(prise.identifiant_mqtt, self.message(prise, sequence=sequence, temperature=temperature))
            if sequence < 5:
                self.assertTrue(Prise.objects.get().alerte_temperature)
        self.assertFalse(Prise.objects.get().alerte_temperature)
        self.assertEqual(Evenement.objects.filter(type="temperature_haute").count(), 1)
        self.assertEqual(Notification.objects.count(), 2)
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, sequence=6, temperature=31))
        self.assertEqual(Notification.objects.count(), 4)

    def test_seuil_non_defini_ne_declenche_pas(self) -> None:
        """N'envoie pas d'alerte tant qu'aucun seuil n'est réglé."""
        prise = self.prise()
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, temperature=100))
        self.assertFalse(Notification.objects.exists())

    @override_settings(MAILERS={"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}},
                       FREE_MOBILE_SMS_KEY="")
    def test_mail_envoye_une_fois(self) -> None:
        """Ne renvoie pas un mail qui a déjà été traité."""
        prise = self.prise(seuil_temperature=30)
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, temperature=31))
        envoyer_notifications()
        envoyer_notifications()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(Notification.objects.get().statut, "envoyee")

    @override_settings(ALERT_EMAIL_TO=[])
    def test_sms_en_echec_pas_reessaye(self) -> None:
        """Note l'échec d'un SMS et ne relance pas automatiquement l'envoi."""
        prise = self.prise(seuil_temperature=30)
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, temperature=31))
        with patch("app.services.notifications.envoyer_sms_free", side_effect=OSError) as envoi:
            envoyer_notifications()
            envoyer_notifications()
        self.assertEqual(Notification.objects.get().statut, "echec")
        self.assertEqual(envoi.call_count, 1)

    @override_settings(ALERT_EMAIL_TO=[])
    def test_sms_free_transmis_en_post(self) -> None:
        prise = self.prise(seuil_temperature=30)
        prise.nom = "Prise été & bureau"
        prise.save(update_fields=["nom"])
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, temperature=31))
        with patch("app.services.notifications.build_opener") as construire:
            ouvrir = construire.return_value.open
            ouvrir.return_value.__enter__.return_value.status = 200
            envoyer_notifications()
            envoyer_notifications()
        ouvrir.assert_called_once()
        requete = ouvrir.call_args.args[0]
        self.assertEqual(requete.full_url, "https://smsapi.free-mobile.fr/sendmsg")
        self.assertEqual(requete.get_method(), "POST")
        self.assertEqual(requete.get_header("Content-type"), "application/json")
        donnees = json.loads(requete.data)
        self.assertEqual(donnees["user"], "12345678")
        self.assertEqual(donnees["pass"], "cle-de-test")
        self.assertIn("Prise été & bureau", donnees["msg"])
        self.assertEqual(Notification.objects.get().statut, "envoyee")

    @override_settings(ALERT_EMAIL_TO=[], FREE_MOBILE_SMS_USER="", FREE_MOBILE_SMS_KEY="",
                       PUSHBULLET_TOKEN="o.jeton-de-test")
    def test_pushbullet_notification_telephone(self) -> None:
        """Le dépassement de seuil part sur Pushbullet, même application fermée."""
        prise = self.prise(seuil_temperature=30)
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, temperature=31))
        with patch("app.services.notifications.build_opener") as construire:
            ouvrir = construire.return_value.open
            ouvrir.return_value.__enter__.return_value.status = 200
            envoyer_notifications()
            envoyer_notifications()
        ouvrir.assert_called_once()
        requete = ouvrir.call_args.args[0]
        self.assertEqual(requete.full_url, "https://api.pushbullet.com/v2/pushes")
        self.assertEqual(requete.get_header("Access-token"), "o.jeton-de-test")
        donnees = json.loads(requete.data)
        self.assertEqual(donnees["type"], "note")
        self.assertIn("31", donnees["body"])
        self.assertEqual(Notification.objects.get().canal, "pushbullet")
        self.assertEqual(Notification.objects.get().statut, "envoyee")


    @override_settings(ALERT_EMAIL_TO=["alerte@example.com"], FREE_MOBILE_SMS_USER="", FREE_MOBILE_SMS_KEY="",
                       PUSHBULLET_TOKEN="", BREVO_API_KEY="xkeysib-test", DEFAULT_FROM_EMAIL="no-reply@gregos.org")
    def test_mail_temperature_par_brevo(self) -> None:
        """Le dépassement de seuil part par l'API HTTP de Brevo depuis no-reply@gregos.org."""
        prise = self.prise(seuil_temperature=30)
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, temperature=31.5))
        with patch("app.services.notifications.build_opener") as construire:
            ouvrir = construire.return_value.open
            ouvrir.return_value.__enter__.return_value.status = 201
            envoyer_notifications()
            envoyer_notifications()
        ouvrir.assert_called_once()
        requete = ouvrir.call_args.args[0]
        self.assertEqual(requete.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(requete.get_header("Api-key"), "xkeysib-test")
        donnees = json.loads(requete.data)
        self.assertEqual(donnees["sender"]["email"], "no-reply@gregos.org")
        self.assertEqual(donnees["to"], [{"email": "alerte@example.com"}])
        self.assertIn("31.5", donnees["textContent"])
        self.assertIn("htmlContent", donnees)
        self.assertEqual(Notification.objects.get().statut, "envoyee")

    @override_settings(ALERT_EMAIL_TO=["alerte@example.com"], PUSHBULLET_TOKEN="", BREVO_API_KEY="xkeysib-faux",
                       FREE_MOBILE_SMS_USER="", FREE_MOBILE_SMS_KEY="")
    def test_brevo_refus_note_en_echec(self) -> None:
        """Une clé refusée par Brevo est notée en échec avec le code HTTP."""
        from urllib.error import HTTPError
        from io import BytesIO
        prise = self.prise(seuil_temperature=30)
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, temperature=31))
        refus = HTTPError("https://api.brevo.com/v3/smtp/email", 401, "Unauthorized", {},
                          BytesIO(b'{"message":"Key not found"}'))
        with patch("app.services.notifications.build_opener") as construire:
            construire.return_value.open.side_effect = refus
            envoyer_notifications()
        notification = Notification.objects.get()
        self.assertEqual(notification.statut, "echec")
        self.assertIn("401", notification.erreur)


class ChangementEtatTests(BaseTest):
    """Notification sur le téléphone quand une prise s'allume ou s'éteint."""
    @override_settings(PUSHBULLET_TOKEN="o.jeton-de-test", NOTIFIER_CHANGEMENT_ETAT=True)
    def test_allumage_et_extinction_notifies(self) -> None:
        prise = self.prise()
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, sequence=1, relais=False))
        self.assertFalse(Notification.objects.exists())  # premier état : pas de notification
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, sequence=2, relais=True, origine="bouton"))
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, sequence=3, relais=True))
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, sequence=4, relais=False, origine="bouton"))
        self.assertEqual(Notification.objects.filter(canal="pushbullet").count(), 2)
        with patch("app.services.notifications.build_opener") as construire:
            ouvrir = construire.return_value.open
            ouvrir.return_value.__enter__.return_value.status = 200
            envoyer_notifications()
        titres = [json.loads(appel.args[0].data)["title"] for appel in ouvrir.call_args_list]
        self.assertEqual(titres, ["Lampe allumée", "Lampe éteinte"])
        corps = json.loads(ouvrir.call_args_list[0].args[0].data)["body"]
        self.assertIn("bouton de la prise", corps)

    @override_settings(PUSHBULLET_TOKEN="o.jeton-de-test", NOTIFIER_CHANGEMENT_ETAT=True)
    def test_origine_plage_horaire(self) -> None:
        prise = self.prise(relais=False)
        commande = creer_commandes([prise], "relais", True, origine="horaires")[0]
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, relais=True, origine="commande",
                                                           commande_id=str(commande.pk)))
        evenement = Evenement.objects.get(type="relais")
        self.assertEqual(evenement.donnees["origine"], "horaires")
        from app.services.notifications import texte_notification
        self.assertIn("plage horaire", texte_notification(evenement)[1])

    @override_settings(PUSHBULLET_TOKEN="o.jeton-de-test", NOTIFIER_CHANGEMENT_ETAT=False)
    def test_desactivable(self) -> None:
        prise = self.prise(relais=False)
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, relais=True))
        self.assertFalse(Notification.objects.exists())


class SeuilTests(BaseTest):
    """Limite de température réglable depuis le site et le téléphone."""

    def test_seuil_depuis_le_site(self) -> None:
        prise = self.prise()
        self.client.force_login(self.utilisateur)
        self.client.post("/", {"action": "seuil", "id": prise.id, "seuil": "27,5"})
        prise.refresh_from_db()
        self.assertEqual(prise.seuil_temperature, 27.5)
        self.assertContains(self.client.get("/"), "27,5 °C")
        self.assertContains(self.client.get("/"), "value=\"27.5\"")
        self.assertEqual(self.client.get("/etats/").json()["prises"][0]["seuil_temperature"], 27.5)
        self.client.post("/", {"action": "seuil", "id": prise.id, "seuil": ""})
        prise.refresh_from_db()
        self.assertIsNone(prise.seuil_temperature)

    def test_seuil_depuis_le_telephone(self) -> None:
        prise = self.prise(seuil_temperature=30, alerte_temperature=True)
        transport = TransportTest()
        recevoir_commande_mobile(transport, "tel", {"action": "seuil", "id": prise.id, "seuil": "22"})
        donnees = transport.topics[-1][1]["prises"][0]
        self.assertEqual((donnees["seuil_temperature"], donnees["seuil_texte"]), (22.0, "22"))
        recevoir_commande_mobile(transport, "tel", {"action": "seuil", "id": prise.id, "seuil": "500"})
        self.assertIn("entre -55 et 125", transport.topics[-1][1]["erreur"])
        recevoir_commande_mobile(transport, "tel", {"action": "seuil", "id": prise.id, "seuil": ""})
        prise.refresh_from_db()
        self.assertEqual((prise.seuil_temperature, prise.alerte_temperature), (None, False))


class AjoutPrisesTests(BaseTest):
    """Prises identifiées par leur adresse MAC et ajoutées sans l'administration."""
    mac = "6001942590FD"

    def etat_inconnu(self, mac=None, **valeurs) -> tuple:
        """Message d'état d'une prise pas encore ajoutée (sans identifiant serveur)."""
        mac = mac or self.mac
        donnees = {"id": mac, "id_serveur": None, "boot_id": "b", "sequence": 1, "commande_id": None,
                   "origine": "periodique", "relais": False, "led": False, "temperature": 21.5}
        donnees.update(valeurs)
        return (f"sae301/prises/{mac}/etat", json.dumps(donnees).encode(), False)

    def test_prise_inconnue_detectee_puis_ajoutee_et_identifiant_envoye(self) -> None:
        transport = TransportTest()
        transport.messages.append(self.etat_inconnu())
        traiter_messages(transport)
        self.assertFalse(Prise.objects.exists())
        self.assertEqual(etat_mobile()["detectees"], [{"mac": self.mac, "temperature": 21.5}])

        commander({"action": "ajouter", "mac": "60:01:94:25:90:fd", "nom": "Salon"})
        prise = Prise.objects.get()
        self.assertEqual(prise.identifiant_mqtt, self.mac)
        self.assertRegex(prise.id, r"^[0-9A-F]{8}$")
        self.assertEqual(etat_mobile()["detectees"], [])

        transport.messages.append(self.etat_inconnu(sequence=2))
        traiter_messages(transport)
        self.assertTrue(Prise.objects.get().en_ligne)
        mac, donnees = transport.publications[-1]
        self.assertEqual((mac, donnees["action"], donnees["valeur"]), (self.mac, "identifiant", prise.id))

        transport.publications.clear()
        transport.messages.append(self.etat_inconnu(sequence=3, id_serveur=prise.id))
        traiter_messages(transport)
        self.assertEqual(transport.publications, [])

    def test_ajout_depuis_le_telephone_et_doublon_refuse(self) -> None:
        transport = TransportTest()
        recevoir_commande_mobile(transport, "tel", {"action": "ajouter", "mac": self.mac, "nom": "Bureau"})
        self.assertEqual(transport.topics[-1][1]["prises"][0]["nom"], "Bureau")
        recevoir_commande_mobile(transport, "tel", {"action": "ajouter", "mac": self.mac, "nom": "Autre"})
        self.assertIn("déjà", transport.topics[-1][1]["erreur"])
        recevoir_commande_mobile(transport, "tel", {"action": "ajouter", "mac": "XYZ", "nom": "Autre"})
        self.assertIn("MAC", transport.topics[-1][1]["erreur"])
        self.assertEqual(Prise.objects.count(), 1)

    def test_ajout_depuis_le_site(self) -> None:
        self.client.force_login(self.utilisateur)
        transport = TransportTest()
        transport.messages.append(self.etat_inconnu())
        traiter_messages(transport)
        self.assertContains(self.client.get("/"), self.mac)
        self.client.post("/", {"action": "ajouter", "mac": self.mac, "nom": "Cuisine"})
        self.assertEqual(Prise.objects.get().nom, "Cuisine")
        self.assertContains(self.client.get("/"), "Aucune nouvelle prise détectée")

    def test_reset_bouton_retire_la_prise_puis_nouvel_identifiant(self) -> None:
        commander({"action": "ajouter", "mac": self.mac, "nom": "Salon"})
        ancien = Prise.objects.get().id
        transport = TransportTest()
        transport.messages.append((f"sae301/prises/{self.mac}/disponibilite", b"reset", True))
        traiter_messages(transport)
        self.assertTrue(Prise.objects.get().active)
        transport.messages.append((f"sae301/prises/{self.mac}/disponibilite", b"reset", False))
        traiter_messages(transport)
        self.assertFalse(Prise.objects.get().active)
        transport.messages.append(self.etat_inconnu(id_serveur=ancien))
        traiter_messages(transport)
        self.assertEqual(len(etat_mobile()["detectees"]), 1)
        commander({"action": "ajouter", "mac": self.mac, "nom": "Salon"})
        nouvelle = Prise.objects.get(active=True)
        self.assertNotEqual(nouvelle.id, ancien)

    def test_retirer_une_prise(self) -> None:
        prise = self.prise()
        commander({"action": "supprimer", "id": prise.id})
        self.assertEqual(etat_mobile()["prises"], [])

    def test_plus_aucune_commande_de_led(self) -> None:
        prise = self.prise()
        for action in ("led", "led_toutes"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                commander({"action": action, "id": prise.id, "valeur": True})

    def test_horaires_incomplets_sans_plantage(self) -> None:
        prise = self.prise()
        transport = TransportTest()
        recevoir_commande_mobile(transport, "tel", {"action": "horaires", "id": prise.id, "debut1": "08:00"})
        self.assertEqual(transport.topics[-1][1], {"erreur": "Horaire invalide."})


class WebTests(BaseTest):
    """Vérifications des pages et formulaires Django."""

    def test_page_protegee(self) -> None:
        """Redirige vers la connexion tant que l'utilisateur n'est pas connecté."""
        self.assertRedirects(self.client.get("/"), "/connexion/?next=/")

    def test_etat_relais_visible_independamment_de_la_led(self) -> None:
        """Une LED allumée ne doit pas faire afficher le relais comme allumé."""
        prise = self.prise(relais=False, led=True, programme=True)
        self.client.force_login(self.utilisateur)
        response = self.client.get("/")
        self.assertContains(response, 'data-power role="status">ÉTEINTE</strong>')
        self.assertNotContains(response, "LED ON")
        self.assertContains(response, 'data-programme class="etat-badge is-active">activé</strong>')
        self.assertTrue(self.client.get("/etats/").json()["prises"][0]["programme"])
        Prise.objects.filter(pk=prise.pk).update(relais=True)
        self.assertContains(self.client.get("/"), 'data-power role="status">ALLUMÉE</strong>')

    def test_etat_ancien_affiche_inconnu(self) -> None:
        """Une prise silencieuse garde son dernier état sans le présenter comme actuel."""
        prise = self.prise(relais=True, temperature=0)
        Prise.objects.filter(pk=prise.pk).update(derniere_vue=timezone.now() - timedelta(seconds=31))
        self.client.force_login(self.utilisateur)
        response = self.client.get("/")
        self.assertContains(response, 'data-power role="status">ÉTAT INCONNU</strong>')
        self.assertContains(response, "Dernier état reçu : allumée")
        self.assertContains(response, 'data-temperature>0,0 °C</strong>')
        self.assertContains(response, 'Dernière mesure reçue · prise hors ligne')
        state = self.client.get("/etats/").json()["prises"][0]
        self.assertFalse(state["en_ligne"])
        self.assertTrue(state["relais"])
        self.assertEqual(state["temperature"], 0)

    def test_actualisation_protegee_et_lecture_seule(self) -> None:
        """Les états exigent le droit de lecture et excluent les prises désactivées."""
        self.prise()
        self.prise("A1B2C302", active=False)
        self.assertRedirects(self.client.get("/etats/"), "/connexion/?next=/etats/")
        user = get_user_model().objects.create_user("sans-permission", password="test")
        self.client.force_login(user)
        self.assertEqual(self.client.get("/etats/").status_code, 403)
        self.client.force_login(self.utilisateur)
        self.assertEqual(self.client.post("/etats/").status_code, 405)
        response = self.client.get("/etats/")
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual([state["id"] for state in response.json()["prises"]], ["A1B2C301"])

    def test_aucune_api_http(self) -> None:
        """Les anciennes routes API n'existent plus."""
        self.assertEqual(self.client.post("/installation/prise/").status_code, 404)
        for route in ("etat", "commande", "connexion", "installation", "evenements"):
            self.assertEqual(self.client.get(f"/api/{route}").status_code, 404)

    def test_formulaire_nom_et_horaires(self) -> None:
        """Enregistre un nom et deux plages depuis les formulaires du site."""
        prise = self.prise()
        self.client.force_login(self.utilisateur)
        self.assertRedirects(self.client.post("/", {
            "action": "nom", "id": prise.pk, "nom": "Salon"
        }), "/")
        self.client.post("/", {
            "action": "horaires", "id": prise.pk,
            "debut1": "08:00", "fin1": "10:00", "debut2": "18:00", "fin2": "22:00",
        })
        prise.refresh_from_db()
        self.assertEqual(prise.nom, "Salon")
        self.assertEqual(prise.plages.count(), 2)
        self.assertContains(self.client.get("/"), 'value="08:00"')

    def test_formulaire_invalide_affiche_erreur(self) -> None:
        """Affiche une erreur simple pour une prise hors ligne."""
        prise = self.prise()
        Prise.objects.filter(pk=prise.pk).update(connectee=False)
        self.client.force_login(self.utilisateur)
        reponse = self.client.post("/", {
            "action": "relais", "id": prise.pk, "valeur": "true"
        }, follow=True)
        self.assertContains(reponse, "hors ligne")
        self.assertFalse(Commande.objects.exists())

    def test_toutes_les_prises_sur_deux_prises(self) -> None:
        """Allume les deux prises (CdC3.1) et attend leurs confirmations MQTT."""
        premiere = self.prise()
        seconde = self.prise("A1B2C302")
        transport = TransportTest()

        def cycle(_) -> None:
            """Simule uniquement le réseau entre le service et les deux prises."""
            distribuer_commandes(transport)
            for identifiant, donnees in transport.publications:
                prise = premiere if identifiant == premiere.identifiant_mqtt else seconde
                recevoir_etat(identifiant, self.message(
                    prise, relais=True, led=True, origine="commande", commande_id=donnees["commande_id"]
                ))

        with patch("app.services.prises.time.sleep", side_effect=cycle):
            commander({"action": "toutes", "valeur": True})
        self.assertEqual(Prise.objects.filter(relais=True).count(), 2)
        self.client.force_login(self.utilisateur)
        self.assertContains(self.client.get("/"), 'id="etat-global" class="etat-badge is-active">toutes ON')
        self.assertEqual(Commande.objects.filter(statut="confirmee").count(), 2)


class MobileTests(BaseTest):
    """Échanges MQTT du téléphone avec la logique Django."""

    def test_lecture_etat_et_horaires(self) -> None:
        """Le téléphone obtient les états et les horaires sans requête HTTP."""
        prise = self.prise()
        self.plages(prise)
        transport = TransportTest()
        recevoir_commande_mobile(transport, "telephone", {"action": "etat"})
        topic, donnees, retained = transport.topics[0]
        self.assertEqual(topic, "sae301/mobile/telephone/retour")
        self.assertEqual(donnees["prises"][0]["debut1"], "08:00")
        self.assertFalse(retained)

    def test_commande_mobile_attend_reellement_la_prise(self) -> None:
        """Une demande mobile reste en attente jusqu'au retour matériel."""
        prise = self.prise()
        transport = TransportTest()
        recevoir_commande_mobile(transport, "telephone", {"action": "relais", "id": prise.id, "valeur": True})
        self.assertEqual(Commande.objects.get().statut, "attente")
        self.assertEqual(len(transport.demandes_mobile), 1)
        distribuer_commandes(transport)
        publier_mobile(transport)
        self.assertFalse(any(topic.endswith("/retour") for topic, _, _ in transport.topics))

        commande = Commande.objects.get()
        recevoir_etat(prise.identifiant_mqtt, self.message(prise, relais=True, origine="commande", commande_id=str(commande.id)))
        publier_mobile(transport)
        self.assertEqual(transport.topics[-1][0], "sae301/mobile/telephone/retour")
        self.assertTrue(transport.topics[-1][1]["prises"][0]["relais"])
        self.assertEqual(transport.demandes_mobile, [])

    def test_renommage_par_mqtt(self) -> None:
        """Le nom modifié depuis le téléphone est enregistré dans Django."""
        prise = self.prise()
        transport = TransportTest()
        contenu = json.dumps({"action": "nom", "id": prise.id, "nom": "Bureau"}).encode()
        transport.messages.append(("sae301/mobile/telephone/commande", contenu, False))
        traiter_messages(transport)
        self.assertEqual(Prise.objects.get().nom, "Bureau")
        self.assertEqual(transport.topics[-1][1]["prises"][0]["nom"], "Bureau")

    def test_commande_mobile_retained_ignoree(self) -> None:
        """Une ancienne commande conservée par le broker n'est pas exécutée."""
        prise = self.prise()
        transport = TransportTest()
        contenu = json.dumps({"action": "nom", "id": prise.id, "nom": "Ancien"}).encode()
        transport.messages.append(("sae301/mobile/telephone/commande", contenu, True))
        traiter_messages(transport)
        self.assertEqual(Prise.objects.get().nom, "Lampe")

    def test_erreur_mobile_uniquement_au_demandeur(self) -> None:
        """Une erreur de commande est publiée sur le retour du téléphone concerné."""
        transport = TransportTest()
        recevoir_commande_mobile(transport, "telephone", {"action": "inconnue"})
        self.assertEqual(transport.topics[0][0], "sae301/mobile/telephone/retour")
        self.assertIn("erreur", transport.topics[0][1])

    def test_commande_mobile_expiree(self) -> None:
        """Le téléphone reçoit une erreur si la prise n'a pas répondu."""
        prise = self.prise()
        transport = TransportTest()
        recevoir_commande_mobile(transport, "telephone", {"action": "relais", "id": prise.id, "valeur": True})
        Commande.objects.update(expire_le=timezone.now() - timedelta(seconds=1))
        distribuer_commandes(transport)
        publier_mobile(transport)
        self.assertIn("erreur", transport.topics[-1][1])

    def test_identifiant_mqtt_modifiable_sans_changer_la_fiche(self) -> None:
        prise = self.prise()
        self.plages(prise)
        self.client.force_login(self.utilisateur)
        reponse = self.client.post(f"/admin/app/prise/{prise.pk}/change/", {
            "nom": "Bureau", "identifiant_mqtt": "104BB88E0011", "active": "on",
            "plages-TOTAL_FORMS": "2", "plages-INITIAL_FORMS": "2",
            "plages-MIN_NUM_FORMS": "0", "plages-MAX_NUM_FORMS": "2",
            **{
                f"plages-{index}-{champ}": valeur
                for index, plage in enumerate(prise.plages.all())
                for champ, valeur in {
                    "id": plage.pk, "prise": prise.pk, "numero": plage.numero,
                    "debut": plage.debut, "fin": plage.fin,
                }.items()
            },
        })
        self.assertEqual(reponse.status_code, 302)
        prise.refresh_from_db()
        self.assertEqual(prise.nom, "Bureau")
        self.assertEqual(prise.identifiant_mqtt, "104BB88E0011")
        self.assertEqual(prise.plages.count(), 2)
        self.assertFalse(prise.en_ligne)
        self.assertFalse(recevoir_etat("6001A1B2C301", self.message(prise, id="6001A1B2C301")))
        self.assertTrue(recevoir_etat("104BB88E0011", self.message(prise, id="104BB88E0011")))

        transport = TransportTest()
        recevoir_commande_mobile(transport, "telephone", {"action": "relais", "id": prise.pk, "valeur": True})
        distribuer_commandes(transport)
        self.assertEqual(transport.publications[0][0], "104BB88E0011")

    def test_synchronisation_site_et_mobile(self) -> None:
        prise = self.prise(relais=True)
        transport = TransportTest()
        self.client.force_login(self.utilisateur)

        def confirmer(sequence):
            distribuer_commandes(transport)
            identifiant, commande = transport.publications[-1]
            etat = self.message(
                prise, sequence=sequence, relais=commande["valeur"],
                origine="commande", commande_id=commande["commande_id"],
            )
            transport.messages.append((
                f"sae301/prises/{identifiant}/etat", json.dumps(etat).encode(), False,
            ))
            traiter_messages(transport)
            publier_mobile(transport)

        with patch("app.services.prises.time.sleep", side_effect=lambda _: confirmer(1)):
            self.client.post("/", {"action": "relais", "id": prise.pk, "valeur": "false"})
        topic, etat, retained = transport.topics[-1]
        self.assertEqual(topic, "sae301/mobile/etat")
        self.assertTrue(retained)
        self.assertFalse(etat["prises"][0]["relais"])

        for sequence, valeur in ((2, True), (3, False)):
            commande = {"action": "relais", "id": prise.pk, "valeur": valeur}
            transport.messages.append((
                "sae301/mobile/telephone/commande", json.dumps(commande).encode(), False,
            ))
            traiter_messages(transport)
            confirmer(sequence)
            self.assertEqual(transport.topics[-1][0], "sae301/mobile/telephone/retour")
            self.assertEqual(self.client.get("/etats/").json()["prises"][0]["relais"], valeur)

    def test_diffusion_uniquement_si_etat_change(self) -> None:
        """Le serveur publie les changements et conserve le dernier état sur le broker."""
        prise = self.prise()
        transport = TransportTest()
        publier_mobile(transport)
        publier_mobile(transport)
        self.assertEqual(len(transport.topics), 1)
        self.assertTrue(transport.topics[0][2])
        Prise.objects.filter(pk=prise.id).update(derniere_vue=timezone.now() - timedelta(seconds=31))
        publier_mobile(transport)
        self.assertEqual(len(transport.topics), 2)
        self.assertFalse(transport.topics[-1][1]["prises"][0]["en_ligne"])
