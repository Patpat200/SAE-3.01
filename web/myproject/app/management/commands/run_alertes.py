"""Envoie les alertes sans bloquer les commandes MQTT."""

import time

from django.core.management.base import BaseCommand

from app.services.notifications import envoyer_notifications


class Command(BaseCommand):
    """Commande Django lancée depuis le terminal."""
    help = "Envoyer les alertes mail et SMS en attente."

    def handle(self, *args, **options) -> None:
        """Vérifie la file d'alertes toutes les cinq secondes."""
        self.stdout.write("Service d'alertes démarré. Ctrl+C pour arrêter.")
        try:
            while True:
                envoyer_notifications()
                time.sleep(5)
        except KeyboardInterrupt:
            self.stdout.write("Arrêt des alertes.")
