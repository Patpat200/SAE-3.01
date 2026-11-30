"""Serveur Django de développement avec son processus MQTT."""

import atexit
import os
import signal
import subprocess
import sys
from pathlib import Path

from django.contrib.staticfiles.management.commands.runserver import Command as DjangoRunserver
from django.core.management.base import CommandError


class Command(DjangoRunserver):
    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument(
            "--sans-iot",
            action="store_true",
            help="Utiliser un service run_iot déjà lancé séparément.",
        )

    def inner_run(self, *args, **options):
        self._sans_iot = options["sans_iot"]
        self._iot = None
        atexit.register(self._arreter_iot)
        try:
            return super().inner_run(*args, **options)
        finally:
            self._arreter_iot()
            atexit.unregister(self._arreter_iot)

    def on_bind(self, server_port):
        super().on_bind(server_port)
        if self._sans_iot:
            return
        manage = Path(__file__).resolve().parents[3] / "manage.py"
        try:
            self._iot = subprocess.Popen(
                [sys.executable, "-u", str(manage), "run_iot"],
                start_new_session=os.name == "posix",
            )
        except OSError as erreur:
            raise CommandError(f"Impossible de démarrer le service MQTT : {erreur}") from erreur

    def _arreter_iot(self):
        processus = self._iot
        self._iot = None
        if processus is None or processus.poll() is not None:
            return
        if os.name == "posix":
            processus.send_signal(signal.SIGINT)
        else:
            processus.terminate()
        try:
            processus.wait(timeout=5)
        except subprocess.TimeoutExpired:
            processus.kill()
            processus.wait()
