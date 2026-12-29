from django.urls import path

from apps.games.consumers import GuestHostConsumer, HostConsumer, PlayerConsumer

websocket_urlpatterns = [
    path("ws/jeu/<uuid:game_id>/", PlayerConsumer.as_asgi()),  # type: ignore[arg-type]
    path("ws/pilotage/<uuid:game_id>/", HostConsumer.as_asgi()),  # type: ignore[arg-type]
    path("ws/partie/<uuid:game_id>/", GuestHostConsumer.as_asgi()),  # type: ignore[arg-type]
]
