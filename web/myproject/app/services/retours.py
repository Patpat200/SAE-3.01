"""Validation des messages des prises et mise à jour des états confirmés."""

import uuid

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from app.models import Commande, Evenement, Notification, Prise


def valider_message(identifiant: str, donnees: dict) -> None:
    """Vérifie l'identifiant, les états et la mesure de température."""
    if not isinstance(donnees, dict) or donnees.get("id") != identifiant:
        raise ValueError("Identifiant différent de celui du topic.")
    if type(donnees["relais"]) is not bool or type(donnees["led"]) is not bool:
        raise ValueError("Les états relais et LED doivent être des booléens.")
    if not isinstance(donnees["boot_id"], str) or not donnees["boot_id"]:
        raise ValueError("boot_id manquant.")
    if type(donnees["sequence"]) is not int or donnees["sequence"] < 0:
        raise ValueError("Séquence invalide.")
    if not isinstance(donnees.get("origine"), str):
        raise ValueError("Origine manquante.")
    commande_id = donnees.get("commande_id")
    if commande_id is not None:
        if not isinstance(commande_id, str):
            raise ValueError("Identifiant de commande invalide.")
        uuid.UUID(commande_id)
    id_serveur = donnees.get("id_serveur")
    if id_serveur is not None and not isinstance(id_serveur, str):
        raise ValueError("id_serveur invalide.")
    temperature = donnees.get("temperature")
    if temperature is not None and (type(temperature) not in (int, float) or not -55 <= temperature <= 125):
        raise ValueError("Température invalide.")


def actualiser_alerte(prise: Prise) -> None:
    """Détecte un dépassement et crée les alertes une fois par épisode."""
    alerte = prise.alerte_temperature
    if prise.seuil_temperature is None:
        alerte = False
    elif prise.temperature is not None:
        if prise.temperature > prise.seuil_temperature:
            alerte = True
        elif prise.temperature <= prise.seuil_temperature - settings.IOT_TEMPERATURE_HYSTERESIS:
            alerte = False
    if alerte == prise.alerte_temperature:
        return
    prise.alerte_temperature = alerte
    evenement = Evenement.objects.create(prise=prise,
        type="temperature_haute" if alerte else "temperature_normale",
        donnees={"temperature": prise.temperature, "seuil": prise.seuil_temperature})
    if alerte:
        lignes_free = ["Free Mobile"] if settings.FREE_MOBILE_SMS_USER and settings.FREE_MOBILE_SMS_KEY else []
        pushbullet = ["Pushbullet"] if settings.PUSHBULLET_TOKEN else []
        for canal, destinataires in (("mail", settings.ALERT_EMAIL_TO), ("sms", lignes_free),
                                     ("pushbullet", pushbullet)):
            for destinataire in destinataires:
                Notification.objects.get_or_create(evenement=evenement, canal=canal, destinataire=destinataire)


@transaction.atomic
def recevoir_etat(identifiant: str, donnees: dict) -> bool:
    """Enregistre un état récent et ignore les messages déjà reçus."""
    valider_message(identifiant, donnees)
    prise = Prise.objects.filter(identifiant_mqtt=identifiant, active=True).first()
    if not prise:
        return False
    if prise.boot_id == donnees["boot_id"] and prise.sequence is not None and donnees["sequence"] <= prise.sequence:
        return False
    if prise.boot_id != donnees["boot_id"] or not prise.en_ligne:
        prise.programme_cible = None
    if prise.relais != donnees["relais"]:
        origine = donnees["origine"]
        if origine == "commande" and donnees.get("commande_id"):
            # Distingue une commande manuelle d'une plage horaire.
            commande = Commande.objects.filter(pk=donnees["commande_id"], prise=prise).first()
            if commande:
                origine = commande.origine
        evenement = Evenement.objects.create(prise=prise, type="relais",
            donnees={"avant": prise.relais, "apres": donnees["relais"], "origine": origine})
        # Pas de notification pour le tout premier état connu (prise qui démarre).
        if prise.relais is not None and settings.NOTIFIER_CHANGEMENT_ETAT and settings.PUSHBULLET_TOKEN:
            Notification.objects.get_or_create(evenement=evenement, canal="pushbullet", destinataire="Pushbullet")
    prise.relais = donnees["relais"]
    prise.led = donnees["led"]
    prise.temperature = donnees.get("temperature")
    prise.boot_id = donnees["boot_id"]
    prise.sequence = donnees["sequence"]
    prise.connectee = True
    prise.derniere_vue = timezone.now()
    actualiser_alerte(prise)
    prise.save()
    if donnees.get("commande_id") and donnees["origine"] == "commande":
        confirmer_commande(prise, donnees["commande_id"])
    return True


def confirmer_commande(prise: Prise, identifiant: str) -> None:
    """Confirme une commande seulement si la sortie a la valeur attendue."""
    commande = Commande.objects.filter(
        pk=identifiant, prise=prise, statut="envoyee", expire_le__gt=timezone.now()
    ).first()
    if commande is None:
        return
    if prise.relais == commande.valeur:
        commande.statut = "confirmee"
        commande.confirmee_le = timezone.now()
        commande.save()
