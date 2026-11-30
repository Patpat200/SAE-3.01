"""Commandes des prises et horaires du site Django."""

import time
from datetime import datetime, time as Heure, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from app.models import Commande, PlageHoraire, Prise


def expirer_commandes() -> None:
    """Clôture les commandes sans réponse après le délai prévu."""
    with transaction.atomic():
        expirees = Commande.objects.filter(statut__in=["attente", "envoyee"], expire_le__lte=timezone.now())
        Prise.objects.filter(pk__in=expirees.filter(origine="horaires").values("prise_id")).update(programme_cible=None)
        expirees.update(statut=Commande.Statut.EXPIREE)


def creer_commandes(prises: list[Prise], action: str, valeur: bool, origine: str = "utilisateur") -> list[Commande]:
    """Ajoute une commande par prise sans modifier les états affichés."""
    expirer_commandes()
    commandes = []
    with transaction.atomic():
        for prise in prises:
            if not prise.en_ligne:
                raise ValueError(f"{prise.nom} est hors ligne.")
            if Commande.objects.filter(prise=prise, statut__in=["attente", "envoyee"]).exists():
                raise ValueError("Une commande est déjà en cours.")
            commande = Commande.objects.create(
                prise=prise,
                action=action,
                valeur=valeur,
                origine=origine,
                expire_le=timezone.now() + timedelta(seconds=settings.IOT_COMMAND_TIMEOUT),
            )
            commandes.append(commande)
    return commandes


def attendre_commandes(commandes: list[Commande]) -> None:
    """Attend la confirmation des prises, au maximum trois secondes."""
    ids = [c.pk for c in commandes]
    limite = time.monotonic() + settings.IOT_COMMAND_TIMEOUT
    while time.monotonic() < limite:
        statuts = list(Commande.objects.filter(pk__in=ids).values_list("statut", flat=True))
        if len(statuts) == len(ids) and all(s == "confirmee" for s in statuts):
            return
        if any(s in ("expiree", "echec") for s in statuts):
            break
        time.sleep(0.05)
    expirer_commandes()
    raise ValueError("La prise n'a pas confirmé la commande.")


def lire_heure(valeur: str) -> Heure:
    """Convertit une heure HH:mm ou signale un horaire invalide."""
    try:
        return datetime.strptime(valeur, "%H:%M").time()
    except ValueError:
        raise ValueError("Horaire invalide.")


def enregistrer_horaires(prise: Prise, donnees: dict) -> None:
    """Vérifie les deux plages avant de les enregistrer ensemble."""
    plages = []
    for numero in (1, 2):
        debut = lire_heure(donnees.get(f"debut{numero}"))
        fin = lire_heure(donnees.get(f"fin{numero}"))
        if debut == fin:
            raise ValueError("Le début et la fin doivent être différents.")
        plages.append((numero, debut, fin))

    with transaction.atomic():
        for numero, debut, fin in plages:
            PlageHoraire.objects.update_or_create(
                prise=prise, numero=numero, defaults={"debut": debut, "fin": fin}
            )
        Prise.objects.filter(pk=prise.pk).update(programme_cible=None)


def preparer_commande(donnees: dict) -> list[Commande]:
    """Enregistre la demande et renvoie les commandes matérielles à confirmer."""
    action = donnees.get("action")
    if action not in ("relais", "led", "led_toutes", "programme", "horaires", "nom"):
        raise ValueError("Action inconnue.")
    if action in ("relais", "led", "led_toutes", "programme") and type(donnees.get("valeur")) is not bool:
        raise ValueError("La valeur doit être un booléen.")
    if action == "led_toutes":
        prises = list(Prise.objects.filter(active=True, identifiant_mqtt__isnull=False))
        if not prises:
            raise ValueError("Aucune prise enregistrée.")
        return creer_commandes(prises, "led", donnees["valeur"])
    identifiant = donnees.get("id")
    if not isinstance(identifiant, str) or len(identifiant) != 8:
        raise ValueError("Identifiant de prise invalide.")
    prise = Prise.objects.filter(pk=identifiant, active=True).first()
    if prise is None:
        raise ValueError("Prise inconnue.")
    if action in ("relais", "led"):
        return creer_commandes([prise], action, donnees["valeur"])
    elif action == "nom":
        nom = donnees.get("nom")
        if not isinstance(nom, str) or not nom.strip() or len(nom.strip()) > 80:
            raise ValueError("Le nom doit contenir entre 1 et 80 caractères.")
        Prise.objects.filter(pk=prise.pk).update(nom=nom.strip())
    elif action == "programme":
        if donnees["valeur"] and prise.plages.count() != 2:
            raise ValueError("Configure les deux plages avant d'activer le programme.")
        Prise.objects.filter(pk=prise.pk).update(programme=donnees["valeur"], programme_cible=None)
    else:
        enregistrer_horaires(prise, donnees)
    return []


def commander(donnees: dict) -> None:
    """Traite un formulaire web et attend les confirmations matérielles."""
    commandes = preparer_commande(donnees)
    if commandes:
        attendre_commandes(commandes)
