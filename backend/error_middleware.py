"""Erreur imprévue d'une route : réponse 500 lisible par le site.

Sans ce middleware, une exception non gérée remonte jusqu'au gestionnaire
d'erreurs de Starlette, placé au-dessus de CORSMiddleware : sa réponse 500
part sans en-tête Access-Control-Allow-Origin. Le navigateur refuse alors de
la lire et le site n'affiche que « Failed to fetch », comme si le serveur
était injoignable. Installé sous CORSMiddleware (ajouté avant lui dans
server.py), il transforme l'exception en réponse JSON, que CORS complète.

L'erreur est journalisée avec sa trace, pour la retrouver dans les logs.
"""
import json
import logging

logger = logging.getLogger("nengoo.errors")

MESSAGE = "Erreur interne du serveur. Réessayez dans un instant ; si le problème continue, contactez l'équipe Nengoo."


class UnhandledErrorMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            logger.exception("Erreur non gérée sur %s %s", scope.get("method"), scope.get("path"))
            if started:
                # Réponse déjà commencée : impossible d'en envoyer une autre
                raise
            body = json.dumps({"detail": MESSAGE}).encode("utf-8")
            await send({"type": "http.response.start", "status": 500,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})
