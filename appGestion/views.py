"""
views.py — Vistas del sistema de diccionarios.

Todas las vistas siguen las convenciones PEP 8 y están documentadas
en español para facilitar el mantenimiento del proyecto.
"""

import os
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
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from datetime import datetime
from django.core.exceptions import ValidationError
from .models import Diccionario, Documento
from django.conf import settings
logger = logging.getLogger(__name__)
import re
from django.http import HttpResponse
from django_ratelimit.decorators import ratelimit



REGISTROS_POR_PAGINA = 50
LIMITE_ARCHIVOS_SUBIDA = 30_000
EXTENSIONES_PERMITIDAS = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp"}

COLUMNAS_DICCIONARIOS = {"nombre", "autor", "fecha_creacion"}
COLUMNAS_DOCUMENTOS = {"nombre", "termino", "fecha_subida"}
COLUMNAS_TERMINOS = {"nombre", "termino", "diccionario__nombre"}


def _obtener_orden(request, columnas_validas, columna_default="nombre"):
    columna = request.GET.get("orden", columna_default)
    if columna not in columnas_validas:
        columna = columna_default
    direccion = request.GET.get("direccion", "asc")
    if direccion not in ("asc", "desc"):
        direccion = "asc"
    return columna, direccion


def _aplicar_orden(queryset, columna, direccion):
    prefijo = "-" if direccion == "desc" else ""
    return queryset.order_by(f"{prefijo}{columna}")


def _paginar(request, queryset, por_pagina=REGISTROS_POR_PAGINA):
    paginador = Paginator(queryset, por_pagina)
    numero_pagina = request.GET.get("pagina", 1)
    try:
        pagina = paginador.page(numero_pagina)
    except PageNotAnInteger:
        pagina = paginador.page(1)
    except EmptyPage:
        pagina = paginador.page(paginador.num_pages)
    return pagina


def _extension_permitida(nombre_archivo):
    ext = os.path.splitext(nombre_archivo)[1].lower()
    return ext in EXTENSIONES_PERMITIDAS


def _eliminar_archivo_del_servidor(ruta_relativa):
    from django.conf import settings
    ruta_absoluta = os.path.join(settings.MEDIA_ROOT, ruta_relativa)
    if not os.path.exists(ruta_absoluta):
        logger.warning("Archivo no encontrado en disco: %s", ruta_absoluta)
        return True
    try:
        os.remove(ruta_absoluta)
        return True
    except OSError as exc:
        logger.error("Error al eliminar el archivo %s: %s", ruta_absoluta, exc)
        return False


# ─── Inicio ───────────────────────────────────────────────────────────────────




# ─── Diccionarios ─────────────────────────────────────────────────────────────
@login_required
def lista_diccionarios(request):
    """Lista diccionarios con búsqueda, ordenamiento y paginación."""
    termino_busqueda = request.GET.get("q", "").strip()
    columna, direccion = _obtener_orden(request, COLUMNAS_DICCIONARIOS)

    qs = Diccionario.objects.all()
    if termino_busqueda:
        qs = qs.filter(Q(nombre__icontains=termino_busqueda) | Q(autor__icontains=termino_busqueda))

    qs = _aplicar_orden(qs, columna, direccion)

    columnas = [
        {"campo": "nombre", "etiqueta": "Nombre"},
        {"campo": "autor", "etiqueta": "Autor"},
        {"campo": "fecha_creacion", "etiqueta": "Fecha de creación"},
    ]
    contexto = {
        "diccionarios": _paginar(request, qs),
        "termino_busqueda": termino_busqueda,
        "orden_actual": columna,
        "direccion_actual": direccion,
        "columnas": columnas,
    }
    return render(request, "diccionarios.html", contexto)

@login_required
@require_POST
def guardar_diccionario(request):
    """Crea o actualiza un diccionario con validaciones robustas."""
    accion = request.POST.get("accion", "crear")
    nombre = request.POST.get("nombre", "").strip()
    autor = request.POST.get("autor", "").strip()
    fecha_creacion_str = request.POST.get("fecha_creacion", "").strip()
    descripcion = request.POST.get("descripcion", "").strip()

    if not all([nombre, autor, fecha_creacion_str, descripcion]):
        messages.error(request, "Todos los campos (nombre, autor, fecha y descripción) son obligatorios.")
        return redirect("diccionarios:lista_diccionarios")

    if len(nombre) > 200 or len(autor) > 200:
        messages.error(request, "El nombre y el autor no pueden exceder los 200 caracteres.")
        return redirect("diccionarios:lista_diccionarios")

    if len(descripcion) > 1000:
        messages.error(request, "La descripción no puede exceder los 1000 caracteres.")
        return redirect("diccionarios:lista_diccionarios")

    try:
        fecha_creacion = datetime.strptime(fecha_creacion_str, "%Y-%m-%d").date()
    except ValueError:
        messages.error(request, "La fecha proporcionada no tiene un formato válido.")
        return redirect("diccionarios:lista_diccionarios")

    if accion == "editar":
        diccionario_id = request.POST.get("id")
        diccionario = get_object_or_404(Diccionario, pk=diccionario_id)
        
        if Diccionario.objects.filter(nombre__iexact=nombre).exclude(pk=diccionario_id).exists():
            messages.error(request, f"Ya existe un diccionario con el nombre «{nombre}».")
            return redirect("diccionarios:lista_diccionarios")
            
        diccionario.nombre = nombre
        diccionario.autor = autor
        diccionario.fecha_creacion = fecha_creacion
        diccionario.descripcion = descripcion
        diccionario.save()
        messages.success(request, f"Diccionario «{nombre}» actualizado correctamente.")
        
    else:
        if Diccionario.objects.filter(nombre__iexact=nombre).exists():
            messages.error(request, f"Ya existe un diccionario con el nombre «{nombre}».")
            return redirect("diccionarios:lista_diccionarios")
            
        Diccionario.objects.create(
            nombre=nombre, 
            autor=autor, 
            fecha_creacion=fecha_creacion, 
            descripcion=descripcion
        )
        messages.success(request, f"Diccionario «{nombre}» creado correctamente.")

    return redirect("diccionarios:lista_diccionarios")

@login_required
@require_POST
def eliminar_diccionario(request, diccionario_id):
    """Elimina diccionario con todos sus archivos físicos. Devuelve JSON."""
    diccionario = get_object_or_404(Diccionario, pk=diccionario_id)
    nombre_diccionario = diccionario.nombre

    try:
        with transaction.atomic():
            documentos = Documento.objects.filter(diccionario=diccionario)
            errores = []
            for doc in documentos:
                if doc.archivo and not _eliminar_archivo_del_servidor(doc.archivo.name):
                    errores.append(doc.nombre)

            if errores:
                return JsonResponse({
                    "exito": False,
                    "error": f"No se pudieron eliminar {len(errores)} archivo(s). Operación cancelada.",
                })

            try:
                carpeta = os.path.join(settings.MEDIA_ROOT, "documentos", str(diccionario_id))
                if os.path.isdir(carpeta):
                    os.rmdir(carpeta)
            except OSError:
                pass

            diccionario.delete()

        logger.info("Diccionario eliminado: %s", nombre_diccionario)
        return JsonResponse({"exito": True, "mensaje": f"Diccionario «{nombre_diccionario}» eliminado."})

    except Exception as exc:
        logger.exception("Error al eliminar diccionario %s: %s", nombre_diccionario, exc)
        return JsonResponse({"exito": False, "error": "Error inesperado. Intente nuevamente."})

# ─── Colección ────────────────────────────────────────────────────────────────
@login_required
def coleccion(request, diccionario_id):
    """Documentos de un diccionario con búsqueda, orden y paginación."""
    diccionario = get_object_or_404(Diccionario, pk=diccionario_id)
    termino_busqueda = request.GET.get("q", "").strip()
    columna, direccion = _obtener_orden(request, COLUMNAS_DOCUMENTOS, "fecha_subida")

    qs = Documento.objects.filter(diccionario=diccionario)
    if termino_busqueda:
        qs = qs.filter(Q(nombre__icontains=termino_busqueda) | Q(termino__icontains=termino_busqueda))

    qs = _aplicar_orden(qs, columna, direccion)
    contexto = {
        "diccionario": diccionario,
        "documentos": _paginar(request, qs),
        "total_documentos": Documento.objects.filter(diccionario=diccionario).count(),
        "termino_busqueda": termino_busqueda,
        "orden_actual": columna,
        "direccion_actual": direccion,
    }
    return render(request, "coleccion.html", contexto)

@login_required
@require_POST
def subir_documentos(request):
    """Recibe archivos y los guarda asociados al diccionario indicado. Devuelve JSON."""
    diccionario_id = request.POST.get("diccionario_id")
    diccionario = get_object_or_404(Diccionario, pk=diccionario_id)
    archivos = request.FILES.getlist("archivos")

    if not archivos:
        return JsonResponse({"exito": False, "error": "No se recibieron archivos."})

    subidos = fallidos = 0
    for archivo in archivos:
        if not _extension_permitida(archivo.name):
            fallidos += 1
            continue
        try:
            nombre_sin_ext = os.path.splitext(archivo.name)[0]
            Documento.objects.create(
                diccionario=diccionario,
                archivo=archivo,
                nombre=nombre_sin_ext,
                termino=nombre_sin_ext,   
            )
            subidos += 1
        except Exception as exc:
            logger.error("Error al guardar %s: %s", archivo.name, exc)
            fallidos += 1

    return JsonResponse({"exito": True, "subidos": subidos, "fallidos": fallidos})

@login_required
@require_POST
def eliminar_documento(request, documento_id):
    """Elimina documento (archivo físico + registro en BD). Devuelve JSON."""
    documento = get_object_or_404(Documento, pk=documento_id)
    try:
        with transaction.atomic():
            if documento.archivo and not _eliminar_archivo_del_servidor(documento.archivo.name):
                return JsonResponse({"exito": False, "error": "No se pudo eliminar el archivo del servidor."})
            documento.delete()
        return JsonResponse({"exito": True, "mensaje": "Documento eliminado correctamente."})
    except Exception as exc:
        logger.exception("Error al eliminar documento %s: %s", documento_id, exc)
        return JsonResponse({"exito": False, "error": "Error inesperado."})

# ─── Términos ─────────────────────────────────────────────────────────────────

@login_required
def terminos(request):
    """Vista global de términos con filtro por diccionario y búsqueda textual."""
    termino_busqueda = request.GET.get("q", "").strip()
    diccionario_id = request.GET.get("diccionario_id", "").strip()
    columna, direccion = _obtener_orden(request, COLUMNAS_TERMINOS)

    qs = Documento.objects.select_related("diccionario").all()
    if diccionario_id:
        qs = qs.filter(diccionario_id=diccionario_id)
    if termino_busqueda:
        qs = qs.filter(Q(nombre__icontains=termino_busqueda) | Q(termino__icontains=termino_busqueda))

    qs = _aplicar_orden(qs, columna, direccion)
    contexto = {
        "documentos": _paginar(request, qs),
        "lista_diccionarios": Diccionario.objects.order_by("nombre"),
        "termino_busqueda": termino_busqueda,
        "diccionario_activo": diccionario_id,
        "orden_actual": columna,
        "direccion_actual": direccion,
    }
    return render(request, "terminos.html", contexto)


DELIMITADOR_VARIANTE = ':'


def _normalizar_variantes(termino_raw: str) -> str:
    """
    Limpia, normaliza y deduplica las variantes de un término separadas por ':'.

    Reglas de deduplicación:
    - Términos TEMA (empiezan con 'TEMA' en cualquier combinación de mayúsculas):
        deduplicación sensible a mayúsculas → 'TEMAcasa' y 'temacasa' son distintos.
    - Términos normales:
        deduplicación insensible a mayúsculas → 'casa' y 'CASA' se consideran iguales.
    """
    variantes_raw = [v.strip() for v in termino_raw.split(DELIMITADOR_VARIANTE) if v.strip()]

    vistas: dict[str, str] = {}
    for variante in variantes_raw:
        clave = variante if variante.upper().startswith('TEMA') else variante.lower()
        if clave not in vistas:
            vistas[clave] = variante

    return DELIMITADOR_VARIANTE.join(vistas.values())

@login_required
@require_POST
def guardar_termino(request):
    """Actualiza el término de un documento aplicando normalización y deduplicación de variantes."""
    documento_id   = request.POST.get("documento_id")
    termino_raw    = request.POST.get("termino", "").strip()

    if not termino_raw:
        messages.warning(request, "El término no puede estar vacío.")
        return redirect("diccionarios:terminos")

    termino_limpio = _normalizar_variantes(termino_raw)

    if not termino_limpio:
        messages.warning(request, "El término resultante de la limpieza está vacío.")
        return redirect("diccionarios:terminos")

    documento = get_object_or_404(Documento, pk=documento_id)

    try:
        documento.termino = termino_limpio
        documento.full_clean()
        documento.save(update_fields=["termino"])
        messages.success(request, f"Término «{termino_limpio}» asignado correctamente.")
    except ValidationError as ve:
        messages.error(request, f"Error de validación: {ve}")
    except Exception as exc:
        logger.error("Error al guardar término del documento %s: %s", documento_id, exc)
        messages.error(request, "Error inesperado al guardar el término.")

    return redirect("diccionarios:terminos")








# ── Constantes ────────────────────────────────────────────────────────────────
TIPOS_VALIDOS         = {'contiene', 'exacto', 'empieza', 'termina'}
COLUMNAS_BUSQUEDA     = {'nombre', 'diccionario__nombre'}

patron_numero_final = re.compile(r'(\d+)$')


# ── Helpers ───────────────────────────────────────────────────────────────────
def limpiar_termino_tema(variante: str) -> str:
    """Elimina el prefijo 'TEMA' de una variante si corresponde."""
    if variante.startswith('TEMA') and variante != 'TEMA' and not variante[4:].isdigit():
        return variante[4:].lstrip(' -').strip()
    return variante


def clave_ordenamiento(texto: str) -> tuple:
    """Clave de ordenamiento natural: (texto_base, numero_final)."""
    m = patron_numero_final.search(texto)
    if m and m.group(1).isdigit():
        return (texto[:m.start()].strip().lower(), int(m.group(1)))
    return (texto.strip().lower(), float('inf'))


def _obtener_orden(request, columnas_validas: set, columna_default: str = 'nombre') -> tuple:
    columna   = request.GET.get('orden', columna_default)
    if columna not in columnas_validas:
        columna = columna_default
    direccion = request.GET.get('direccion', 'asc')
    if direccion not in ('asc', 'desc'):
        direccion = 'asc'
    return columna, direccion


def _paginar(request, queryset, por_pagina: int = REGISTROS_POR_PAGINA):
    paginador = Paginator(queryset, por_pagina)
    numero    = request.GET.get('pagina', 1)
    try:
        return paginador.page(numero)
    except PageNotAnInteger:
        return paginador.page(1)
    except EmptyPage:
        return paginador.page(paginador.num_pages)


# ── Vista ─────────────────────────────────────────────────────────────────────

# ── Vista ─────────────────────────────────────────────────────────────────────
@ratelimit(key='ip', rate='50/m', block=True)
def busqueda(request):
    if getattr(request, 'limited', False):
        return HttpResponse('Demasiadas solicitudes. Por favor, intenta de nuevo más tarde.', status=429)

    lista_diccionarios = Diccionario.objects.order_by('nombre')

    # Parámetros
    texto_buscado      = request.GET.get('termino', '').strip()
    tipo_coincidencia  = request.GET.get('tipo', 'contiene')
    diccionario_id_raw = request.GET.get('diccionario_id', '').strip()
    tema_filtro        = 'tema' if 'temaOP' in request.GET else 'normal'
    columna, direccion = _obtener_orden(request, COLUMNAS_BUSQUEDA)

    if tipo_coincidencia not in TIPOS_VALIDOS:
        tipo_coincidencia = 'exacto'

    # Sin búsqueda activa → vista inicial
    if not texto_buscado and tema_filtro == 'normal':
        request.session.pop('busqueda_resultados', None)
        return render(request, 'inicio.html', {
            'diccionarios': lista_diccionarios,
            'termino':       texto_buscado,
            'tema_busqueda': tema_filtro,
        })

    # Filtro de diccionario
    try:
        diccionario_id = int(diccionario_id_raw)
    except (ValueError, TypeError):
        diccionario_id = None

    qs = Documento.objects.select_related('diccionario')
    if diccionario_id:
        qs = qs.filter(diccionario_id=diccionario_id)

    # ── Coincidencia variante a variante ──────────────────────────────────────
    texto_lower = texto_buscado.lower()
    documentos_para_mostrar = []

    for documento in qs.iterator():
        if not documento.termino:
            continue

        variantes = [v.strip() for v in documento.termino.split(DELIMITADOR_VARIANTE) if v.strip()]

        for variante in variantes:
            es_tema = variante.startswith('TEMA')

            # Filtro TEMA/normal por variante
            if tema_filtro == 'tema'   and not es_tema: continue
            if tema_filtro == 'normal' and es_tema:     continue

            # Coincidencia textual
            variante_lower = variante.lower()
            coincide = False

            if texto_buscado:
                if   tipo_coincidencia == 'contiene' and texto_lower in variante_lower:          coincide = True
                elif tipo_coincidencia == 'exacto'   and texto_lower == variante_lower:          coincide = True
                elif tipo_coincidencia == 'empieza'  and variante_lower.startswith(texto_lower): coincide = True
                elif tipo_coincidencia == 'termina'  and variante_lower.endswith(texto_lower):   coincide = True
            elif tema_filtro in ('tema', 'normal'):
                # ✅ FIX: sin texto pero con filtro activo, mostrar todo lo que pasó el filtro de variante
                coincide = True

            if not coincide:
                continue

            nombre_mostrado = limpiar_termino_tema(variante)
            m = patron_numero_final.search(nombre_mostrado)
            if m and m.group(1).isdigit():
                nombre_base     = nombre_mostrado[:m.start()]
                numero_extraido = int(m.group(1))
            else:
                nombre_base     = nombre_mostrado
                numero_extraido = None

            documentos_para_mostrar.append({
                'id':               documento.id,
                'nombre':           nombre_base,
                'numero':           numero_extraido,
                'diccionario':      documento.diccionario,
                'doc':              documento,
                'termino_mostrado': nombre_mostrado,
            })

    # ── Ordenamiento ──────────────────────────────────────────────────────────
    if columna == 'diccionario__nombre':
        documentos_para_mostrar.sort(
            key=lambda d: d['diccionario'].nombre.lower(),
            reverse=(direccion == 'desc'),
        )
    elif tipo_coincidencia != 'exacto' or columna == 'nombre':
        def _clave(d):
            txt = d['nombre']
            if d['numero'] is not None:
                txt += str(d['numero'])
            return clave_ordenamiento(txt)

        documentos_para_mostrar.sort(key=_clave, reverse=(direccion == 'desc'))

    # ── Sesión ────────────────────────────────────────────────────────────────
    request.session['busqueda_resultados'] = [
        (d['id'], d['termino_mostrado']) for d in documentos_para_mostrar
    ]
    request.session['busqueda_params'] = request.GET.urlencode()

    # ── Paginación ────────────────────────────────────────────────────────────
    paginador  = Paginator(documentos_para_mostrar, REGISTROS_POR_PAGINA)
    numero_pag = request.GET.get('pagina', 1)
    try:
        pagina = paginador.page(numero_pag)
    except PageNotAnInteger:
        pagina = paginador.page(1)
    except EmptyPage:
        pagina = paginador.page(paginador.num_pages)

    params_base_dict = request.GET.copy()
    for key in ('pagina', 'orden', 'direccion'):
        params_base_dict.pop(key, None)
    params_base = params_base_dict.urlencode()

    return render(request, 'inicio.html', {
        'documentos':       pagina,
        'diccionarios':     lista_diccionarios,
        'termino':          texto_buscado,
        'tipo_busqueda':    tipo_coincidencia,
        'diccionario_id':   diccionario_id,
        'tema_busqueda':    tema_filtro,
        'total':            len(documentos_para_mostrar),
        'orden_actual':     columna,
        'direccion_actual': direccion,
        'params_base':      params_base,
    })



#@login_required
def inicio(request):
    """Vista de inicio con estadísticas generales."""
    diccionarios = Diccionario.objects.all()

    contexto = {
        "total_diccionarios": Diccionario.objects.count(),
        "total_documentos": Documento.objects.count(),
        "ultimos_diccionarios": Diccionario.objects.order_by("-fecha_modificacion")[:5],
        'diccionarios': diccionarios
    }
    return render(request, "inicio.html", contexto)


