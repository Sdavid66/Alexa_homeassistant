"""Proxy AWS Lambda pour la Smart Home Skill Alexa <-> Home Assistant.

Cette fonction ne fait que relayer les directives Alexa vers l'endpoint
intégré de Home Assistant (/api/alexa/smart_home). Elle n'a aucun secret :
le jeton d'accès est celui obtenu par l'utilisateur lors du « account
linking » (OAuth natif de Home Assistant), transmis par Alexa dans chaque
requête.

Variable d'environnement requise :
    BASE_URL  -> URL HTTPS publique de ton Home Assistant
                 ex: https://maison.duckdns.org   (sans / final)

Variable d'environnement optionnelle :
    DEBUG     -> "True" pour activer les logs détaillés (CloudWatch)
    LONG_LIVED_ACCESS_TOKEN -> jeton longue durée, UNIQUEMENT pour tester
                 la Lambda à la main (mode DEBUG). Ne pas utiliser en prod.
"""

import json
import logging
import os

import urllib3

_debug = bool(os.environ.get("DEBUG"))

_logger = logging.getLogger("HomeAssistant-SmartHome")
_logger.setLevel(logging.DEBUG if _debug else logging.INFO)

base_url = os.environ.get("BASE_URL")
assert base_url is not None, "Définis la variable d'environnement BASE_URL"
base_url = base_url.strip("/")

# Vérifie le certificat TLS : Home Assistant doit être en HTTPS valide
# (Let's Encrypt / DuckDNS). Les certificats auto-signés ne sont PAS
# acceptés par Amazon ni par cette Lambda.
http = urllib3.PoolManager(
    cert_reqs="CERT_REQUIRED",
    timeout=urllib3.Timeout(connect=2.0, read=10.0),
)


def lambda_handler(event, context):
    """Point d'entrée appelé par Alexa."""
    if _debug:
        _logger.debug("Event reçu : %s", event)

    directive = event.get("directive")
    assert directive is not None, "Requête invalide : 'directive' manquante"
    assert (
        directive.get("header", {}).get("payloadVersion") == "3"
    ), "Seul payloadVersion 3 est supporté"

    scope = directive.get("endpoint", {}).get("scope")
    if scope is None:
        # Cas Discovery / AcceptGrant : le scope est dans le payload
        scope = directive.get("payload", {}).get("grantee")
    if scope is None:
        scope = directive.get("payload", {}).get("scope")

    assert scope is not None, "Requête invalide : 'scope' manquant"
    assert scope.get("type") == "BearerToken", "Seul BearerToken est supporté"

    token = scope.get("token")
    if token is None and _debug:
        token = os.environ.get("LONG_LIVED_ACCESS_TOKEN")  # debug uniquement

    response = http.request(
        "POST",
        f"{base_url}/api/alexa/smart_home",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        body=json.dumps(event).encode("utf-8"),
    )

    if response.status >= 400:
        _logger.error(
            "Home Assistant a répondu %s : %s",
            response.status,
            response.data.decode("utf-8"),
        )
        return {
            "event": {
                "payload": {
                    "type": "INVALID_AUTHORIZATION_CREDENTIAL"
                    if response.status in (401, 403)
                    else "INTERNAL_ERROR",
                    "message": response.data.decode("utf-8"),
                }
            }
        }

    return json.loads(response.data.decode("utf-8"))
