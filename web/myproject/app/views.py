from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from app.models import Evenement, Prise
from app.services.mobile import prises_detectees
from app.services.prises import commander


@login_required
@permission_required("app.view_prise", raise_exception=True)
@never_cache
@require_GET
def etats_prises(request: HttpRequest) -> JsonResponse:
    """Actualise les indicateurs sans remplacer les formulaires en cours de saisie."""
    return JsonResponse({"detectees": prises_detectees(), "prises": [
        {
            "id": prise.pk,
            "nom": prise.nom,
            "identifiant_mqtt": prise.identifiant_mqtt,
            "en_ligne": prise.en_ligne,
            "relais": prise.relais,
            "programme": prise.programme,
            "seuil_temperature": prise.seuil_temperature,
            "temperature": prise.temperature,
            "alerte_temperature": prise.alerte_temperature,
            "derniere_vue": prise.derniere_vue.isoformat() if prise.derniere_vue else None,
        }
        for prise in Prise.objects.filter(active=True)
    ]})


def etat_global(prises: list[Prise]) -> str:
    """État du bouton « toutes les prises » (CdC3.1) : il suit les actions individuelles."""
    if not prises or any(not prise.en_ligne for prise in prises):
        return "inconnu"
    if all(prise.relais for prise in prises):
        return "toutes ON"
    if any(prise.relais for prise in prises):
        return "mixtes"
    return "toutes OFF"


@login_required
@permission_required("app.view_prise", raise_exception=True)
@never_cache
@require_http_methods(["GET", "POST"])
def home(request: HttpRequest) -> HttpResponse:
    """Affiche les prises et traite les formulaires de commande."""
    if request.method == "POST":
        if not request.user.has_perm("app.change_prise"):
            raise PermissionDenied
        donnees = request.POST.dict()
        if "valeur" in donnees:
            donnees["valeur"] = donnees["valeur"] == "true"
        try:
            commander(donnees)
            messages.success(request, "Modification confirmée.")
        except ValueError as exc:
            messages.error(request, str(exc))
        return redirect("home")
    prises = list(Prise.objects.filter(active=True).prefetch_related("plages"))
    for prise in prises:
        prise.plage1 = None
        prise.plage2 = None
        for plage in prise.plages.all():
            if plage.numero == 1:
                prise.plage1 = plage
            else:
                prise.plage2 = plage
    return render(request, "app/home.html", {
        "prises": prises,
        "etat_global": etat_global(prises),
        "detectees": prises_detectees(),
        "evenements": Evenement.objects.select_related("prise")[:10],
    })
