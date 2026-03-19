from django.urls import path
from . import views
urlpatterns = [

    # ── Autenticación ─────────────────────────────────────────────────────────
    path("login/",   views.iniciar_sesion, name="iniciar_sesion"),
    path("logout/",  views.cerrar_sesion,  name="cerrar_sesion"),

    # ── Usuario ───────────────────────────────────────────────────────────────
    path("usuario/", views.usuario, name="usuario"),
    
]