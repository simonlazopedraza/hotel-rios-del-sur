from django.shortcuts import render, redirect, get_object_or_404
from django.conf import settings
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone
from django.utils.html import strip_tags
from datetime import date, datetime
import ipaddress

from .models import TipoHabitacion, Habitacion, Huesped, Reserva, RegistroEstadia, LogAuditoria
from .forms import (
    ConsultaDisponibilidadForm,
    ReservaClienteForm,
    HabitacionForm,
    CancelarReservaForm,
    CancelarReservaClienteForm,
    validar_documento_identidad,
)
from .services import (
    obtener_habitaciones_disponibles,
    crear_reserva_transaccional,
    realizar_checkin,
    realizar_checkout,
    cancelar_reserva,
    registrar_auditoria
)


def obtener_ip_cliente(request):
    """
    Obtiene y valida criptográficamente el formato de la IP del cliente (Mitigación IP Spoofing - OWASP A07/A09).
    Solo acepta X-Forwarded-For cuando REMOTE_ADDR pertenece explícitamente a TRUSTED_PROXY_IPS.
    """
    remote_addr = (request.META.get('REMOTE_ADDR') or '127.0.0.1').strip()
    trusted_proxies = set(getattr(settings, 'TRUSTED_PROXY_IPS', []))
    candidato = remote_addr

    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for and remote_addr in trusted_proxies:
        candidato = x_forwarded_for.split(',')[0].strip()

    try:
        ipaddress.ip_address(candidato)
        return candidato
    except ValueError:
        return '127.0.0.1'


def tiene_permiso_admin(user):
    """
    Verifica de forma segura si un usuario autenticado posee rol de Administrador o Superusuario.
    """
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or (hasattr(user, 'perfil') and user.perfil.es_administrador())


def inicio_view(request):
    """
    Página principal pública y motor de búsqueda de disponibilidad en tiempo real.
    """
    tipos = TipoHabitacion.objects.all()
    habitaciones_disponibles = None
    form = ConsultaDisponibilidadForm(request.GET or None)
    busqueda_realizada = False
    fecha_in = None
    fecha_out = None
    huespedes_cant = 2

    if request.GET and form.is_valid():
        busqueda_realizada = True
        fecha_in = form.cleaned_data['fecha_inicio']
        fecha_out = form.cleaned_data['fecha_fin']
        tipo_hab = form.cleaned_data.get('tipo_habitacion')
        cantidad_personas_filtro = form.cleaned_data.get('huespedes')
        huespedes_cant = cantidad_personas_filtro or 1

        habitaciones_disponibles = obtener_habitaciones_disponibles(
            fecha_inicio=fecha_in,
            fecha_fin=fecha_out,
            tipo_id=tipo_hab.id if tipo_hab else None,
            cantidad_personas=cantidad_personas_filtro
        )

    context = {
        'form': form,
        'tipos': tipos,
        'habitaciones_disponibles': habitaciones_disponibles,
        'busqueda_realizada': busqueda_realizada,
        'fecha_in': fecha_in.isoformat() if fecha_in else '',
        'fecha_out': fecha_out.isoformat() if fecha_out else '',
        'huespedes_cant': huespedes_cant,
    }
    return render(request, 'reservas/inicio.html', context)


def crear_reserva_view(request, habitacion_id):
    """
    Formulario de reserva con validación transaccional anti-overbooking.
    Preserva el estado del formulario ante errores de validación.
    """
    habitacion = get_object_or_404(Habitacion.objects.select_related('tipo'), id=habitacion_id)
    ip_cliente = obtener_ip_cliente(request)

    fecha_inicio_str = request.POST.get('fecha_inicio') or request.GET.get('fecha_inicio')
    fecha_fin_str = request.POST.get('fecha_fin') or request.GET.get('fecha_fin')
    cant_str = request.POST.get('cantidad_huespedes') or request.GET.get('huespedes') or 1

    try:
        fecha_in = datetime.strptime(str(fecha_inicio_str), '%Y-%m-%d').date() if fecha_inicio_str else date.today()
    except (ValueError, TypeError):
        fecha_in = date.today()

    try:
        fecha_out = datetime.strptime(str(fecha_fin_str), '%Y-%m-%d').date() if fecha_fin_str else (fecha_in + timezone.timedelta(days=1))
    except (ValueError, TypeError):
        fecha_out = fecha_in + timezone.timedelta(days=1)

    try:
        cant_huespedes = int(cant_str)
    except (ValueError, TypeError):
        cant_huespedes = 1

    noches = max((fecha_out - fecha_in).days, 1)
    monto_estimado = habitacion.tipo.tarifa_base_noche * noches

    if request.method == 'POST':
        form = ReservaClienteForm(request.POST)
        if form.is_valid():
            datos_huesped = {
                'rut_pasaporte': form.cleaned_data['rut_pasaporte'],
                'nombre_completo': form.cleaned_data['nombre_completo'],
                'email': form.cleaned_data['email'],
                'telefono': form.cleaned_data['telefono'],
                'nacionalidad': form.cleaned_data['nacionalidad'],
            }
            origen = 'RECEPCION' if request.user.is_authenticated else 'WEB'

            try:
                reserva = crear_reserva_transaccional(
                    datos_huesped=datos_huesped,
                    habitacion_id=habitacion.id,
                    fecha_inicio=form.cleaned_data['fecha_inicio'],
                    fecha_fin=form.cleaned_data['fecha_fin'],
                    cantidad_huespedes=form.cleaned_data['cantidad_huespedes'],
                    origen=origen,
                    usuario=request.user if request.user.is_authenticated else None,
                    observaciones=form.cleaned_data.get('observaciones', ''),
                    ip_origen=ip_cliente
                )
                # Autorizar en sesión la visualización íntegra del comprobante recién emitido (Ley 19.628)
                autorizadas = request.session.get('reservas_autorizadas', [])
                if reserva.codigo_seguimiento not in autorizadas:
                    autorizadas.append(reserva.codigo_seguimiento)
                    request.session['reservas_autorizadas'] = autorizadas

                messages.success(request, f"¡Reserva confirmada con éxito! Su código de seguimiento es {reserva.codigo_seguimiento}")
                return redirect('comprobante', codigo=reserva.codigo_seguimiento)

            except ValidationError as e:
                msg = e.message if hasattr(e, 'message') else (e.messages[0] if hasattr(e, 'messages') else str(e))
                form.add_error(None, msg)
                messages.error(request, msg)
        else:
            messages.error(request, "Por favor revise los campos marcados en el formulario.")
    else:
        initial_data = {
            'habitacion_id': habitacion.id,
            'fecha_inicio': fecha_in.isoformat(),
            'fecha_fin': fecha_out.isoformat(),
            'cantidad_huespedes': min(cant_huespedes, habitacion.tipo.capacidad_maxima),
        }
        form = ReservaClienteForm(initial=initial_data)

    context = {
        'form': form,
        'habitacion': habitacion,
        'fecha_in': fecha_in,
        'fecha_out': fecha_out,
        'noches': noches,
        'monto_estimado': monto_estimado,
    }
    return render(request, 'reservas/crear_reserva.html', context)


def comprobante_view(request, codigo):
    """
    Despliega el comprobante formal con código único de reserva.
    Protege datos sensibles (PII) según Ley 19.628 si el visitante no está autorizado en sesión ni es personal.
    """
    reserva = get_object_or_404(Reserva.objects.select_related('huesped', 'habitacion', 'habitacion__tipo'), codigo_seguimiento=codigo)
    autorizadas = request.session.get('reservas_autorizadas', [])
    es_autorizado = request.user.is_authenticated or (reserva.codigo_seguimiento in autorizadas)

    return render(request, 'reservas/comprobante.html', {
        'reserva': reserva,
        'es_autorizado': es_autorizado,
    })


def buscar_reserva_view(request):
    """
    Permite a huéspedes consultar el estado de su reserva mediante código o RUT/Pasaporte.
    """
    query = strip_tags(request.GET.get('q', '')).strip()
    reservas = None
    buscado = False

    if query:
        buscado = True
        # Intentar normalizar si parece un RUT sin puntos
        query_normalizado = query
        try:
            query_normalizado = validar_documento_identidad(query)
        except ValidationError:
            pass

        reservas = Reserva.objects.select_related('huesped', 'habitacion', 'habitacion__tipo').filter(
            Q(codigo_seguimiento__iexact=query) |
            Q(huesped__rut_pasaporte__iexact=query) |
            Q(huesped__rut_pasaporte__iexact=query_normalizado)
        )

    return render(request, 'reservas/buscar_reserva.html', {
        'query': query,
        'reservas': reservas,
        'buscado': buscado,
        'cancelar_form': CancelarReservaClienteForm(),
        'reservas_autorizadas': request.session.get('reservas_autorizadas', []),
    })


def cancelar_reserva_cliente_view(request, codigo):
    """
    Permite al huésped titular anular su propia reserva CONFIRMADA verificando su documento de identidad.
    """
    if request.method == 'POST':
        reserva = get_object_or_404(Reserva.objects.select_related('huesped', 'habitacion'), codigo_seguimiento=codigo)
        rut_ingresado = strip_tags(request.POST.get('rut_pasaporte') or request.POST.get('rut_verificacion') or '').strip().upper()
        motivo = strip_tags(request.POST.get('motivo') or 'Cancelación por autoservicio web del huésped.').strip()
        ip_cliente = obtener_ip_cliente(request)

        # Normalizar ambos para comparar sin importar puntos
        rut_limpio_ingresado = rut_ingresado.replace(".", "")
        rut_limpio_titular = (reserva.huesped.rut_pasaporte or "").upper().replace(".", "")

        if not rut_limpio_ingresado or rut_limpio_ingresado != rut_limpio_titular:
            registrar_auditoria(
                accion="INTENTO_CANCELACION_NO_AUTORIZADO",
                descripcion=f"Intento fallido de anular reserva {reserva.codigo_seguimiento}: documento ingresado no coincide con el titular.",
                nivel='SECURITY',
                ip_origen=ip_cliente
            )
            messages.error(request, "El RUT o Pasaporte ingresado no coincide con el titular de la reserva.")
            return redirect(f"/consultar-reserva/?q={reserva.codigo_seguimiento}")

        if reserva.estado != 'CONFIRMADA':
            messages.error(request, f"Solo se pueden anular reservas en estado Confirmada (estado actual: {reserva.get_estado_display()}).")
            return redirect(f"/consultar-reserva/?q={reserva.codigo_seguimiento}")

        try:
            cancelar_reserva(
                reserva_id=reserva.id,
                usuario=request.user if request.user.is_authenticated else None,
                motivo=f"[Autoservicio Huésped] {motivo}",
                ip_origen=ip_cliente
            )
            messages.success(request, f"Su reserva {reserva.codigo_seguimiento} ha sido anulada correctamente.")
        except ValidationError as e:
            messages.error(request, str(e.message if hasattr(e, 'message') else e))

        return redirect(f"/consultar-reserva/?q={reserva.codigo_seguimiento}")

    return redirect('buscar_reserva')


@login_required
def dashboard_view(request):
    """
    Panel de Control operativo para Recepcionistas y Administradores.
    Muestra estadísticas, mapa de ocupación por pisos y gestión de reservas.
    """
    hoy = date.today()

    # Métricas del Hotel
    total_habitaciones = Habitacion.objects.count()
    disponibles = Habitacion.objects.filter(estado_fisico='DISPONIBLE').count()
    ocupadas = Habitacion.objects.filter(estado_fisico='OCUPADA').count()
    en_limpieza = Habitacion.objects.filter(estado_fisico='EN_LIMPIEZA').count()
    mantenimiento = Habitacion.objects.filter(estado_fisico='MANTENIMIENTO').count()

    # Reservas para gestión
    estado_filtro = request.GET.get('estado', '')
    reservas_qs = Reserva.objects.select_related('huesped', 'habitacion', 'habitacion__tipo').all()

    if estado_filtro:
        reservas_qs = reservas_qs.filter(estado=estado_filtro)

    # Habitaciones agrupadas por piso para el mapa de ocupación
    habitaciones_por_piso = {}
    for hab in Habitacion.objects.select_related('tipo').order_by('piso', 'numero'):
        if hab.piso not in habitaciones_por_piso:
            habitaciones_por_piso[hab.piso] = []
        habitaciones_por_piso[hab.piso].append(hab)

    context = {
        'hoy': hoy,
        'total_habitaciones': total_habitaciones,
        'disponibles': disponibles,
        'ocupadas': ocupadas,
        'en_limpieza': en_limpieza,
        'mantenimiento': mantenimiento,
        'reservas': reservas_qs[:30],
        'estado_filtro': estado_filtro,
        'habitaciones_por_piso': habitaciones_por_piso,
    }
    return render(request, 'reservas/dashboard.html', context)


@login_required
def checkin_view(request, reserva_id):
    if request.method == 'POST':
        ip_cliente = obtener_ip_cliente(request)
        try:
            reserva = realizar_checkin(reserva_id, request.user, ip_origen=ip_cliente)
            messages.success(request, f"Check-In completado con éxito para la Reserva {reserva.codigo_seguimiento}. Habitación {reserva.habitacion.numero} marcada como OCUPADA.")
        except ValidationError as e:
            messages.error(request, str(e.message if hasattr(e, 'message') else e))
    return redirect('dashboard')


@login_required
def checkout_view(request, reserva_id):
    if request.method == 'POST':
        ip_cliente = obtener_ip_cliente(request)
        try:
            reserva = realizar_checkout(reserva_id, request.user, ip_origen=ip_cliente)
            messages.success(request, f"Check-Out finalizado para la Reserva {reserva.codigo_seguimiento}. Habitación {reserva.habitacion.numero} enviada a EN LIMPIEZA.")
        except ValidationError as e:
            messages.error(request, str(e.message if hasattr(e, 'message') else e))
    return redirect('dashboard')


@login_required
def cancelar_reserva_admin_view(request, reserva_id):
    if request.method == 'POST':
        ip_cliente = obtener_ip_cliente(request)
        motivo = strip_tags(request.POST.get('motivo', 'Cancelación solicitada en recepción.')).strip()
        try:
            reserva = cancelar_reserva(reserva_id, usuario=request.user, motivo=motivo, ip_origen=ip_cliente)
            messages.warning(request, f"Reserva {reserva.codigo_seguimiento} ha sido cancelada y la habitación liberada.")
        except ValidationError as e:
            messages.error(request, str(e.message if hasattr(e, 'message') else e))
    return redirect('dashboard')


@login_required
def habitaciones_admin_view(request):
    """
    Administración de habitaciones físicas y actualización de estado de aseo / mantención.
    La creación de nuevas habitaciones físicas está restringida al rol ADMINISTRADOR (OWASP A01).
    """
    habitaciones = Habitacion.objects.select_related('tipo').order_by('piso', 'numero')
    tipos = TipoHabitacion.objects.all()
    es_admin = tiene_permiso_admin(request.user)

    if request.method == 'POST':
        if not es_admin:
            registrar_auditoria(
                accion="ACCESO_ILICITO_DENEGADO",
                descripcion=f"Usuario {request.user.username} (Recepcionista) intentó crear una nueva habitación física sin privilegios de Administrador.",
                nivel='SECURITY',
                usuario=request.user,
                ip_origen=obtener_ip_cliente(request)
            )
            messages.error(request, "Acción denegada: Solo los usuarios con rol Administrador pueden dar de alta nuevas habitaciones en el inventario.")
            return redirect('habitaciones_admin')

        form = HabitacionForm(request.POST)
        if form.is_valid():
            nueva_hab = form.save()
            registrar_auditoria(
                accion="HABITACION_CREADA",
                descripcion=f"Se creó la habitación {nueva_hab.numero} (Piso {nueva_hab.piso}, {nueva_hab.tipo.nombre}).",
                nivel='INFO',
                usuario=request.user,
                ip_origen=obtener_ip_cliente(request)
            )
            messages.success(request, f"Habitación {nueva_hab.numero} creada exitosamente.")
            return redirect('habitaciones_admin')
        else:
            messages.error(request, "No se pudo registrar la habitación. Verifique los errores en el formulario.")
    else:
        form = HabitacionForm()

    context = {
        'habitaciones': habitaciones,
        'tipos': tipos,
        'form': form,
        'es_admin': es_admin,
    }
    return render(request, 'reservas/habitaciones.html', context)


@login_required
def cambiar_estado_habitacion_view(request, habitacion_id):
    """
    Permite al personal cambiar rápidamente el estado físico (ej. mucama finalizó aseo -> DISPONIBLE).
    Valida que no exista una reserva EN_CURSO antes de liberar o enviar a mantenimiento la habitación.
    """
    if request.method == 'POST':
        habitacion = get_object_or_404(Habitacion, id=habitacion_id)
        nuevo_estado = request.POST.get('estado_fisico')
        if nuevo_estado in dict(Habitacion.ESTADOS_FISICOS):
            tiene_estadia_activa = habitacion.reservas.filter(estado='EN_CURSO').exists()
            if tiene_estadia_activa and nuevo_estado != 'OCUPADA':
                messages.error(
                    request,
                    f"Operación bloqueada: La Habitación {habitacion.numero} tiene un huésped alojado actualmente (Reserva En Curso). Debe procesar el Check-Out antes de cambiar su estado físico."
                )
                return redirect('habitaciones_admin')

            estado_anterior = habitacion.get_estado_fisico_display()
            habitacion.estado_fisico = nuevo_estado
            habitacion.save()

            registrar_auditoria(
                accion="CAMBIO_ESTADO_HABITACION",
                descripcion=f"Habitación {habitacion.numero} cambió de '{estado_anterior}' a '{habitacion.get_estado_fisico_display()}'.",
                nivel='INFO',
                usuario=request.user,
                ip_origen=obtener_ip_cliente(request)
            )
            messages.success(request, f"Estado de Habitación {habitacion.numero} actualizado a '{habitacion.get_estado_fisico_display()}'.")
        else:
            messages.error(request, "Estado inválido.")
    return redirect('habitaciones_admin')


@login_required
def auditoria_view(request):
    """
    Módulo de Auditoría y Trazabilidad de Seguridad (Ley 21.459 y OWASP A09).
    Restringido a usuarios con perfil de Administrador o Superusuario.
    """
    if not tiene_permiso_admin(request.user):
        messages.error(request, "Acceso no autorizado: Solo los administradores pueden auditar los registros de seguridad.")
        registrar_auditoria(
            accion="ACCESO_ILICITO_DENEGADO",
            descripcion=f"Usuario {request.user.username} intentó acceder al módulo de auditoría de seguridad sin privilegios.",
            nivel='SECURITY',
            usuario=request.user,
            ip_origen=obtener_ip_cliente(request)
        )
        return redirect('dashboard')

    nivel_filtro = request.GET.get('nivel', '')
    logs = LogAuditoria.objects.select_related('usuario').all()

    if nivel_filtro:
        logs = logs.filter(nivel=nivel_filtro)

    context = {
        'logs': logs[:50],
        'nivel_filtro': nivel_filtro,
    }
    return render(request, 'reservas/auditoria.html', context)


def login_view(request):
    """
    Inicio de sesión seguro para el personal con protección contra Fuerza Bruta (OWASP A07).
    """
    if request.user.is_authenticated:
        return redirect('dashboard')

    ip_cliente = obtener_ip_cliente(request)
    cache_key = f"login_attempts_{ip_cliente}"
    intentos_fallidos = cache.get(cache_key, 0)

    if request.method == 'POST':
        if intentos_fallidos >= 5:
            registrar_auditoria(
                accion="BLOQUEO_FUERZA_BRUTA_LOGIN",
                descripcion=f"Dirección IP {ip_cliente} bloqueada temporalmente tras superar 5 intentos fallidos de autenticación.",
                nivel='SECURITY',
                ip_origen=ip_cliente
            )
            messages.error(request, "Demasiados intentos fallidos. Por seguridad (OWASP A07), el acceso desde su IP ha sido bloqueado por 5 minutos.")
            return render(request, 'registration/login.html', {'form': AuthenticationForm(), 'bloqueado': True})

        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            cache.delete(cache_key)
            usuario = form.get_user()
            login(request, usuario)
            registrar_auditoria(
                accion="LOGIN_EXITOSO",
                descripcion=f"Inicio de sesión exitoso del usuario {usuario.username}.",
                nivel='INFO',
                usuario=usuario,
                ip_origen=ip_cliente
            )
            messages.success(request, f"Bienvenido/a {usuario.get_full_name() or usuario.username}")
            return redirect('dashboard')
        else:
            nuevos_intentos = intentos_fallidos + 1
            cache.set(cache_key, nuevos_intentos, timeout=300)
            username_intento = strip_tags(request.POST.get('username', ''))[:50]
            registrar_auditoria(
                accion="LOGIN_FALLIDO",
                descripcion=f"Intento fallido #{nuevos_intentos} de autenticación para el usuario '{username_intento}'.",
                nivel='WARNING' if nuevos_intentos < 5 else 'SECURITY',
                ip_origen=ip_cliente
            )
            messages.error(request, "Credenciales incorrectas. Verifique usuario y contraseña.")
    else:
        form = AuthenticationForm()

    return render(request, 'registration/login.html', {'form': form})


def logout_view(request):
    if request.user.is_authenticated:
        registrar_auditoria(
            accion="LOGOUT",
            descripcion=f"Cierre de sesión del usuario {request.user.username}.",
            nivel='INFO',
            usuario=request.user,
            ip_origen=obtener_ip_cliente(request)
        )
    logout(request)
    messages.info(request, "Ha cerrado sesión de forma segura.")
    return redirect('inicio')
