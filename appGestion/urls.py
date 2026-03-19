"""
urls.py — Configuración de rutas URL del sistema de diccionarios.
"""

from django.urls import path
from . import views

app_name = "diccionarios"

urlpatterns = [
    # ── Inicio ────────────────────────────────────────────────────────────────
    path("", views.inicio, name="inicio"),
    path("busqueda/", views.busqueda, name="busqueda"),
    # ── Diccionarios ──────────────────────────────────────────────────────────
    path("diccionarios/",views.lista_diccionarios,  name="lista_diccionarios"),
    path("diccionarios/guardar/",views.guardar_diccionario, name="guardar_diccionario"),
    path("diccionarios/eliminar/<int:diccionario_id>/", views.eliminar_diccionario, name="eliminar_diccionario"),

    # ── Colección ─────────────────────────────────────────────────────────────
    path("diccionarios/<int:diccionario_id>/coleccion/", views.coleccion,          name="coleccion"),
    path("documentos/subir/",                            views.subir_documentos,   name="subir_documentos"),
    path("documentos/eliminar/<int:documento_id>/",      views.eliminar_documento, name="eliminar_documento"),

    # ── Términos ──────────────────────────────────────────────────────────────
    path("terminos/",          views.terminos,       name="terminos"),
    path("terminos/guardar/",  views.guardar_termino, name="guardar_termino"),
]