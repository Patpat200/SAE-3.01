"""Envoi simple des mails et SMS enregistrés en base."""

import subprocess

from django.conf import settings
from django.core.mail import EmailMessage

from app.models import Notification


def envoyer_notifications() -> None:
    """Essaie chaque alerte une fois et note le résultat en base."""
    notifications = Notification.objects.filter(statut="attente").select_related("evenement__prise")
    for notification in notifications:
        evenement = notification.evenement
        message = (
            f"SAE301 : {evenement.prise.nom}, "
            f"température {evenement.donnees['temperature']} °C, "
            f"seuil {evenement.donnees['seuil']} °C dépassé."
        )
        try:
            if notification.canal == "mail":
                EmailMessage(
                    subject="Alerte température SAE301",
                    body=message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=[notification.destinataire],
                ).send()
            else:
                subprocess.run(
                    ["gammu", "--config", settings.GAMMU_CONFIG, "sendsms", "TEXT",
                     notification.destinataire, "-text", message],
                    check=True,
                    timeout=15,
                )
            notification.statut = "envoyee"
        except Exception as erreur:
            notification.statut = "echec"
            notification.erreur = str(erreur)
        notification.save()
