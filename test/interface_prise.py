"""Interface locale de la prise, servie par le même processus que le client MQTT."""

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets


class InterfacePrise(HTTPServer):
    def __init__(self, simulateur, port: int) -> None:
        self.simulateur = simulateur
        self.token = secrets.token_urlsafe(32)
        self.page = (Path(__file__).parent / "prise_virtuelle.html").read_text(encoding="utf-8")
        self.page = self.page.replace("__SIMULATEUR_TOKEN__", self.token)
        super().__init__(("127.0.0.1", port), RequetePrise)
        self.timeout = 0.02
        self.url = f"http://127.0.0.1:{self.server_port}/"


class RequetePrise(BaseHTTPRequestHandler):
    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(2)

    def log_message(self, format, *args) -> None:
        pass

    def repondre(self, code: int, contenu, mime: str = "application/json") -> None:
        if mime == "application/json":
            contenu = json.dumps(contenu, ensure_ascii=False, allow_nan=False)
        octets = contenu.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(octets)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        try:
            self.wfile.write(octets)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def hote_valide(self) -> bool:
        attendu = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != attendu:
            self.repondre(403, {"erreur": "Adresse locale incorrecte."})
            return False
        return True

    def do_GET(self) -> None:
        if not self.hote_valide():
            return
        if self.path == "/":
            self.repondre(200, self.server.page, "text/html")
        elif self.path == "/api/etat":
            self.repondre(200, self.server.simulateur.etat_interface())
        else:
            self.repondre(404, {"erreur": "Page introuvable."})

    def do_POST(self) -> None:
        if not self.hote_valide():
            return
        origin = self.headers.get("Origin")
        if origin is not None and origin != self.server.url.rstrip("/"):
            self.repondre(403, {"erreur": "Origine incorrecte."})
            return
        if self.path != "/api/commande":
            self.repondre(404, {"erreur": "Page introuvable."})
            return
        if not secrets.compare_digest(self.headers.get("X-Simulateur-Token", ""), self.server.token):
            self.repondre(403, {"erreur": "Jeton local incorrect."})
            return
        try:
            taille = int(self.headers.get("Content-Length", "0"))
            if not 0 < taille <= 1024:
                raise ValueError("Taille de requête invalide.")
            donnees = json.loads(self.rfile.read(taille))
            if not isinstance(donnees, dict):
                raise ValueError("Un objet JSON est attendu.")
            self.server.simulateur.commande_locale(donnees.get("action"), donnees.get("valeur"))
        except (ValueError, UnicodeError, argparse.ArgumentTypeError) as erreur:
            self.repondre(400, {"erreur": str(erreur)})
            return
        self.repondre(200, self.server.simulateur.etat_interface())
