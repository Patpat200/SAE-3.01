"""Échange les commandes et les états avec les prises."""

import json
import uuid

from django.utils import timezone

from app.models import Commande, Prise, PriseDetectee
from .prises import expirer_commandes
from .retours import recevoir_etat, valider_message
from .mobile import recevoir_commande_mobile


def traiter_messages(transport) -> None:
    """Lit la file MQTT et enregistre les retours des prises."""
    while transport.messages:
        topic, contenu, retained = transport.messages.popleft()
        if topic in ("connexion", "deconnexion"):
            Prise.objects.update(connectee=False, programme_cible=None)
            continue

        parties = topic.split("/")
        if len(parties) != 4:
            continue
        identifiant = parties[2]
        categorie = parties[3]
        if parties[:2] == ["sae301", "mobile"] and categorie == "commande":
            if not retained:
                try:
                    demande = json.loads(contenu)
                    if not isinstance(demande, dict):
                        raise ValueError("Un objet JSON est attendu.")
                    recevoir_commande_mobile(transport, identifiant, demande)
                except ValueError:
                    transport.publier_topic(f"sae301/mobile/{identifiant}/retour", {"erreur": "JSON invalide."})
            continue
        if parties[:2] != ["sae301", "prises"] or not identifiant:
            continue
        if categorie == "etat" and not retained:
            try:
                traiter_etat(transport, identifiant, json.loads(contenu))
            except (ValueError, KeyError, TypeError):
                print(f"Message invalide pour la prise {identifiant}.")
        elif categorie == "disponibilite":
            if contenu == b"offline":
                Prise.objects.filter(identifiant_mqtt=identifiant).update(connectee=False, programme_cible=None)
            elif contenu == b"reset" and not retained:
                # Appui long sur le bouton (CdC5.2) : la prise quitte le système.
                # Elle réapparaîtra comme « détectée » et recevra un nouvel identifiant.
                from .prises import retirer_prise
                for prise in Prise.objects.filter(identifiant_mqtt=identifiant, active=True):
                    retirer_prise(prise)
                PriseDetectee.objects.filter(mac=identifiant).delete()
            elif contenu == b"online" and Prise.objects.filter(identifiant_mqtt=identifiant, active=True).exists():
                # On attend un état frais avant d'afficher la prise en ligne.
                transport.publier(identifiant, {"action": "etat", "commande_id": str(uuid.uuid4())})


def traiter_etat(transport, mac: str, donnees: dict) -> None:
    """Met à jour une prise ajoutée, ou note une prise inconnue comme « détectée »."""
    prise = Prise.objects.filter(identifiant_mqtt=mac, active=True).first()
    if prise is None:
        valider_message(mac, donnees)
        PriseDetectee.objects.update_or_create(mac=mac, defaults={
            "vue_le": timezone.now(), "temperature": donnees.get("temperature")})
        return
    recevoir_etat(mac, donnees)
    if donnees.get("id_serveur") != prise.id:
        # La prise garde l'identifiant donné par le serveur en mémoire flash (CdC5.1).
        transport.publier(mac, {"action": "identifiant", "valeur": prise.id,
                                "commande_id": str(uuid.uuid4())})


def distribuer_commandes(transport) -> None:
    """Publie les commandes en attente sur les topics des prises."""
    expirer_commandes()
    if not transport.connecte:
        return

    for commande in Commande.objects.filter(statut="attente").select_related("prise"):
        if commande.prise.en_ligne and commande.expire_le > timezone.now():
            commande.statut = "envoyee"
            commande.save()
            envoye = transport.publier(commande.prise.identifiant_mqtt, {
                "commande_id": str(commande.id),
                "action": commande.action,
                "valeur": commande.valeur,
                "expire_le": int(commande.expire_le.timestamp()) + 1,
            })
            if envoye:
                continue
        commande.statut = "echec"
        commande.save()
        if commande.origine == "horaires":
            Prise.objects.filter(pk=commande.prise_id).update(programme_cible=None)
