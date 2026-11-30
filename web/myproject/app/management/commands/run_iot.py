"""Lance la boucle MQTT et les horaires."""

import time

from django.core.management.base import BaseCommand

from app.integrations.mqtt import TransportMQTT
from app.models import Prise
from app.services.horaires import appliquer_horaires
from app.services.iot import distribuer_commandes, traiter_messages
from app.services.mobile import publier_mobile


class Command(BaseCommand):
    """Commande Django lancée depuis le terminal."""
    help = "Recevoir les états MQTT et exécuter les horaires."

    def handle(self, *args, **options) -> None:
        """Lance le service IoT et réessaie après une coupure MQTT."""
        Prise.objects.update(connectee=False, programme_cible=None)
        transport = TransportMQTT()
        try:
            self.stdout.write("Service MQTT démarré. Ctrl+C pour arrêter.")
            while True:
                try:
                    transport.connecter()
                    while True:
                        transport.poll()
                        traiter_messages(transport)
                        appliquer_horaires()
                        distribuer_commandes(transport)
                        publier_mobile(transport)
                        time.sleep(0.1)
                except OSError as erreur:
                    transport.fermer()
                    transport.messages.clear()
                    Prise.objects.update(connectee=False, programme_cible=None)
                    self.stderr.write(f"MQTT : {erreur}. Nouvelle tentative dans 5 secondes.")
                    time.sleep(5)
        except KeyboardInterrupt:
            self.stdout.write("Arrêt du service MQTT.")
        finally:
            transport.fermer()
            Prise.objects.update(connectee=False)
