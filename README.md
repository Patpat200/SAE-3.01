# SAE-3.01

## Django development

The web app requires `DJANGO_SECRET_KEY`. From PowerShell in `web\myproject`, create a local key in the current terminal before starting Django:

```powershell
$python = '..\..\.venv\Scripts\python.exe'
$env:DJANGO_SECRET_KEY = & $python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Keep the key private; do not commit it.