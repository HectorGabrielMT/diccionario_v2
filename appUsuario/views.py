import logging

from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import redirect, render
logger = logging.getLogger(__name__)
# ─── Autenticación ────────────────────────────────────────────────────────────


from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.contrib import messages

@require_http_methods(["GET", "POST"])
def iniciar_sesion(request):
    # 1. Si el usuario ya está autenticado, enviarlo directamente a los diccionarios
    if request.user.is_authenticated:
        return redirect('diccionarios:lista_diccionarios')

    error_autenticacion = None

    if request.method == "POST":
        # Obtención segura de datos (evitando errores de KeyError)
        usuario = request.POST.get('username', '').strip()
        clave = request.POST.get('password', '').strip()

        # 2. Validación básica de campos vacíos
        if not usuario or not clave:
            error_autenticacion = "Por favor, complete todos los campos."
        else:
            # 3. Autenticación (Django maneja el hashing de la contraseña)
            user = authenticate(request, username=usuario, password=clave)

            if user is not None:
                if user.is_active:
                    login(request, user)
                    # 4. Soporte para el parámetro 'next' (redirección tras login forzado)
                    next_url = request.GET.get('next', 'diccionarios:lista_diccionarios')
                    return redirect(next_url)
                else:
                    error_autenticacion = "Esta cuenta ha sido desactivada."
            else:
                # 5. Seguridad: No especificar si falló el usuario o la clave (Anti-Enumeración)
                error_autenticacion = "Usuario o contraseña incorrectos."

    return render(request, "autenticacion.html", {
        "error_autenticacion": error_autenticacion
    })

@login_required
@require_http_methods(["POST", "GET"])
def cerrar_sesion(request):
    """
    Cierra la sesión de forma segura. 
    Nota: En producción, es preferible cerrar sesión mediante POST para evitar CSRF.
    """
    logout(request)
    messages.info(request, "Has cerrado sesión correctamente.")
    return redirect('iniciar_sesion')





# ─── Usuario ──────────────────────────────────────────────────────────────────

@login_required
def usuario(request):
    """Permite cambiar nombre de usuario o contraseña, verificando la clave actual."""
    if request.method == "POST":
        contrasena_actual = request.POST.get("contrasena_actual", "")
        nuevo_usuario_nombre = request.POST.get("nuevo_usuario", "").strip()
        nueva_contrasena = request.POST.get("nueva_contrasena", "")
        confirmar_contrasena = request.POST.get("confirmar_contrasena", "")

        usuario_obj = authenticate(request, username=request.user.username, password=contrasena_actual)
        if usuario_obj is None:
            messages.error(request, "La contraseña actual es incorrecta.")
            return redirect("usuario")

        cambios = False

        if nuevo_usuario_nombre and nuevo_usuario_nombre != request.user.username:
            if User.objects.filter(username=nuevo_usuario_nombre).exclude(pk=request.user.pk).exists():
                messages.error(request, "Ese nombre de usuario ya está en uso.")
                return redirect("usuario")
            request.user.username = nuevo_usuario_nombre
            cambios = True

        if nueva_contrasena:
            if len(nueva_contrasena) < 8:
                messages.error(request, "La nueva contraseña debe tener al menos 8 caracteres.")
                return redirect("usuario")
            if nueva_contrasena != confirmar_contrasena:
                messages.error(request, "Las contraseñas nuevas no coinciden.")
                return redirect("usuario")
            request.user.set_password(nueva_contrasena)
            cambios = True

        if cambios:
            request.user.save()
            update_session_auth_hash(request, request.user)
            messages.success(request, "Credenciales actualizadas correctamente.")
        else:
            messages.info(request, "No se realizaron cambios.")

        return redirect("usuario")

    return render(request, "usuario.html")






