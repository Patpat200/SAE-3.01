"""Calcul des deux plages quotidiennes, y compris celles qui traversent minuit."""

from datetime import datetime, time

from django.utils import timezone

from app.models import Prise
from .prises import creer_commandes

def dans_plage(heure: time, debut: time, fin: time) -> bool:
    """Début inclus, fin exclue ; les plages nocturnes traversent minuit."""
    if debut < fin:
        return debut <= heure < fin
    return debut != fin and (heure >= debut or heure < fin)


def appliquer_horaires(maintenant: datetime | None = None) -> None:
    """Commande les relais lors des changements de plage horaire."""
    if maintenant is None:
        maintenant = timezone.now()
    heure = timezone.localtime(maintenant).time()

    for prise in Prise.objects.filter(active=True, programme=True).prefetch_related("plages"):
        plages = list(prise.plages.all())
        if not prise.en_ligne or len(plages) != 2:
            continue

        cible = False
        for plage in plages:
            if dans_plage(heure, plage.debut, plage.fin):
                cible = True

        # Pas de nouvelle consigne tant que la plage ne change pas.
        if prise.programme_cible == cible:
            continue
        if prise.relais != cible:
            try:
                creer_commandes([prise], "relais", cible, origine="horaires")
            except ValueError:
                continue
        Prise.objects.filter(pk=prise.pk).update(programme_cible=cible)
