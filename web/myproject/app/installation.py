"""Attribution d'un identifiant à une prise lors de sa première connexion."""

import json
import re
import secrets
from uuid import UUID

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Prise, nouvel_identifiant


@csrf_exempt
@require_POST
@never_cache
def installer_prise(request):
    """Un même nonce de mise en service récupère toujours la même prise."""
    jeton = settings.PRISE_INSTALLATION_TOKEN
    if not jeton:
        return JsonResponse({"erreur": "Installation désactivée."}, status=503)
    if not request.is_secure() or not secrets.compare_digest(
        request.headers.get("Authorization", "").encode(), f"Bearer {jeton}".encode()
    ):
        return JsonResponse({"erreur": "Installation non autorisée."}, status=403)
    try:
        contenu = request.read(257)
        if len(contenu) > 256:
            raise ValueError
        donnees = json.loads(contenu)
        nonce = donnees["nonce"]
        if not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", nonce):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"erreur": "Nonce invalide."}, status=400)

    identifiant = nouvel_identifiant()
    prise, creee = Prise.objects.get_or_create(
        demande_installation=UUID(hex=nonce),
        defaults={"id": identifiant, "identifiant_mqtt": identifiant},
    )
    if not prise.active or not prise.identifiant_mqtt:
        return JsonResponse({"erreur": "Prise désactivée."}, status=409)
    return JsonResponse({"id": prise.identifiant_mqtt}, status=201 if creee else 200)
