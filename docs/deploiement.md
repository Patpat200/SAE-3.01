# Déploiement du site Django sur le Raspberry Pi

Nginx reçoit les requêtes HTTP pour `lerb.freeboxos.fr` sur le port 80. Il sert les
fichiers statiques et transmet les requêtes Django à Gunicorn sur
`127.0.0.1:8001`. Le service `sae301-gunicorn` est géré par systemd.

## Installation

Sur Debian, avec le dépôt dans `/opt/SAE-3.01` et Python 3.13 :

```sh
cd /opt/SAE-3.01
sudo apt install nginx python3-venv
sudo python3 -m venv web/venv
sudo web/venv/bin/python -m pip install -r web/requirements-deploy.txt
sudo useradd --system --user-group --home-dir /var/lib/sae301 --no-create-home --shell /usr/sbin/nologin sae301-web
sudo install -d -m 0750 -o sae301-web -g sae301-web /var/lib/sae301
sudo install -d -m 0755 /var/www/sae301-static
sudo install -d -m 0700 /etc/sae301
```

Sur un serveur déjà configuré, conserve le compte `sae301-web` et le fichier
`/etc/sae301/gunicorn.env` existants.

### Configuration de Django

Crée le fichier d’environnement une seule fois sur un nouveau serveur. Cette
commande génère la clé et garde le fichier accessible à root uniquement.

```sh
sudo sh -c '
set -euC
umask 077
sae_key=$(python3 -c "import secrets; print(secrets.token_urlsafe(64))")
{
    printf "%s\n" DJANGO_DEBUG=0 DJANGO_ALLOWED_HOSTS=lerb.freeboxos.fr
    printf "%s\n" DJANGO_DB_PATH=/var/lib/sae301/db.sqlite3
    printf "%s\n" DJANGO_STATIC_ROOT=/var/www/sae301-static
    printf "DJANGO_SECRET_KEY=%s\n" "$sae_key"
} > /etc/sae301/gunicorn.env
'
```

Pour un nouveau déploiement, `migrate` crée la base SQLite à l’emplacement
configuré si le fichier n’existe pas. Pour reprendre une base existante,
restaure sa sauvegarde à cet emplacement avant la migration et attribue le
fichier à `sae301-web`. Lance la migration et collecte les fichiers statiques
avec la configuration du service :

```sh
sudo sh -c '
set -a
. /etc/sae301/gunicorn.env
set +a
sudo -E -u sae301-web web/venv/bin/python web/myproject/manage.py migrate &&
web/venv/bin/python web/myproject/manage.py collectstatic --noinput
'
```

### Gunicorn et Nginx

Enregistre cette unité dans `/etc/systemd/system/sae301-gunicorn.service` :

```ini
[Unit]
Description=Gunicorn for SAE-3.01
After=network.target

[Service]
Type=exec
User=sae301-web
Group=sae301-web
WorkingDirectory=/opt/SAE-3.01/web/myproject
EnvironmentFile=/etc/sae301/gunicorn.env
ExecStart=/opt/SAE-3.01/web/venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8001 config.wsgi:application
Restart=on-failure
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/sae301

[Install]
WantedBy=multi-user.target
```

Enregistre ce bloc dans `/etc/nginx/sites-available/sae301` :

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name lerb.freeboxos.fr;

    location /static/ {
        alias /var/www/sae301-static/;
    }

    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Active l’unité et le site :

```sh
sudo ln -s /etc/nginx/sites-available/sae301 /etc/nginx/sites-enabled/sae301
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl enable --now sae301-gunicorn nginx
sudo systemctl reload nginx
```

La Freebox doit rediriger le port TCP 80 vers le port 80 de l’adresse locale
du Raspberry Pi. Vérifie ensuite la réponse depuis l’extérieur du réseau :

```sh
curl -i http://lerb.freeboxos.fr/
```

Après une mise à jour Git, réinstalle les dépendances si nécessaire, relance
`migrate` et `collectstatic`, puis exécute
`sudo systemctl restart sae301-gunicorn`. Consulte les journaux avec
`sudo journalctl -u sae301-gunicorn -n 50`.
