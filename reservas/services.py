from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import date, timedelta
from .models import Reserva, Habitacion, Huesped, RegistroEstadia, LogAuditoria

MAX_DIAS_ANTICIPACION = 90
MAX_NOCHES_ESTADIA = 30


def validar_ventana_temporal_reserva(fecha_inicio, fecha_fin):
    """
    Valida las cotas temporales e invariantes de negocio contra reservas en el pasado,
    rangos invertidos, horizonte especulativo (> 90 días) y acaparamiento (> 30 noches).
    """
    hoy = date.today()
    if fecha_inicio < hoy:
        raise ValidationError("La fecha de llegada no puede ser una fecha en el pasado.")
    if fecha_fin <= fecha_inicio:
        raise ValidationError("La fecha de salida debe ser estrictamente posterior a la fecha de llegada.")
    if (fecha_inicio - hoy).days > MAX_DIAS_ANTICIPACION:
        raise ValidationError(
            f"Solo se permiten reservas con un máximo de {MAX_DIAS_ANTICIPACION} días de anticipación."
        )
    if (fecha_fin - fecha_inicio).days > MAX_NOCHES_ESTADIA:
        raise ValidationError(
            f"La estadía máxima permitida por reserva es de {MAX_NOCHES_ESTADIA} noches consecutivas."
        )

def registrar_auditoria(accion, descripcion, nivel='INFO', usuario=None, ip_origen=None):
    """
    Función centralizada de auditoría para trazabilidad según Ley 21.459 y OWASP A09.
    """
    LogAuditoria.objects.create(
        accion=accion,
        descripcion=descripcion,
        nivel=nivel,
        usuario=usuario if (usuario and usuario.is_authenticated) else None,
        ip_origen=ip_origen
    )


def verificar_disponibilidad_habitacion(habitacion_id, fecha_inicio, fecha_fin, excluir_reserva_id=None):
    """
    Algoritmo de detección de colisiones de reserva (Control Anti-Overbooking).
    Existe colisión si para una reserva activa (CONFIRMADA o EN_CURSO):
    reserva.fecha_inicio < nueva_fecha_fin AND reserva.fecha_fin > nueva_fecha_inicio
    """
    if fecha_fin <= fecha_inicio:
        return False

    conflictos = Reserva.objects.filter(
        habitacion_id=habitacion_id,
        estado__in=['CONFIRMADA', 'EN_CURSO'],
        fecha_inicio__lt=fecha_fin,
        fecha_fin__gt=fecha_inicio
    )

    if excluir_reserva_id:
        conflictos = conflictos.exclude(id=excluir_reserva_id)

    return not conflictos.exists()


def obtener_habitaciones_disponibles(fecha_inicio, fecha_fin, tipo_id=None, cantidad_personas=None):
    """
    Busca todas las habitaciones que no presenten traslapes en el rango seleccionado
    y cuyo estado físico no sea MANTENIMIENTO.
    """
    habitaciones = Habitacion.objects.exclude(estado_fisico='MANTENIMIENTO')

    if tipo_id:
        habitaciones = habitaciones.filter(tipo_id=tipo_id)
    if cantidad_personas:
        habitaciones = habitaciones.filter(tipo__capacidad_maxima__gte=cantidad_personas)

    # Identificar IDs de habitaciones con reservas en conflicto
    habitaciones_ocupadas_ids = Reserva.objects.filter(
        estado__in=['CONFIRMADA', 'EN_CURSO'],
        fecha_inicio__lt=fecha_fin,
        fecha_fin__gt=fecha_inicio
    ).values_list('habitacion_id', flat=True)

    return habitaciones.exclude(id__in=habitaciones_ocupadas_ids)


def crear_reserva_transaccional(datos_huesped, habitacion_id, fecha_inicio, fecha_fin, cantidad_huespedes, origen='WEB', usuario=None, observaciones="", ip_origen=None):
    """
    Proceso crítico modelado en el Diagrama de Secuencia de la Evaluación 2.
    Ejecuta un bloqueo de fila a nivel de BD (SELECT FOR UPDATE) y transacción atómica (ACID).
    """
    # Validar fechas y cotas máximas de anticipación y duración (H-05)
    validar_ventana_temporal_reserva(fecha_inicio, fecha_fin)

    try:
        hab = Habitacion.objects.get(id=habitacion_id)
    except Habitacion.DoesNotExist:
        raise ValidationError("La habitación solicitada no existe.")

    if hab.estado_fisico == 'MANTENIMIENTO':
        raise ValidationError(f"La habitación {hab.numero} está actualmente bloqueada por mantenimiento técnico.")

    if cantidad_huespedes > hab.tipo.capacidad_maxima:
        raise ValidationError(f"El número de huéspedes ({cantidad_huespedes}) supera la capacidad máxima de la habitación ({hab.tipo.capacidad_maxima}).")

    conflicto_overbooking = False
    try:
        with transaction.atomic():
            # Bloqueo pesimista de concurrencia
            Habitacion.objects.select_for_update().get(id=habitacion_id)

            # Validar colisión temporal
            if not verificar_disponibilidad_habitacion(hab.id, fecha_inicio, fecha_fin):
                conflicto_overbooking = True
                raise ValidationError(f"Conflicto de concurrencia: La habitación {hab.numero} acaba de ser reservada por otro usuario para esas fechas. Por favor, seleccione otra opción.")

            # Registrar o actualizar Huésped
            rut = datos_huesped.get('rut_pasaporte', '').strip().upper()
            huesped, _ = Huesped.objects.update_or_create(
                rut_pasaporte=rut,
                defaults={
                    'nombre_completo': datos_huesped.get('nombre_completo', '').strip(),
                    'email': datos_huesped.get('email', '').strip().lower(),
                    'telefono': datos_huesped.get('telefono', '').strip(),
                    'nacionalidad': datos_huesped.get('nacionalidad', 'Chilena').strip(),
                }
            )

            # Cálculo exacto de noches y monto
            noches = (fecha_fin - fecha_inicio).days
            monto_total = hab.tipo.tarifa_base_noche * noches

            reserva = Reserva(
                huesped=huesped,
                habitacion=hab,
                fecha_inicio=fecha_inicio,
                fecha_fin=fecha_fin,
                cantidad_huespedes=cantidad_huespedes,
                monto_total=monto_total,
                estado='CONFIRMADA',
                origen=origen,
                observaciones=observaciones,
                creado_por=usuario if (usuario and usuario.is_authenticated) else None
            )
            reserva.save()

            # Inicializar registro de estadía para recepción
            RegistroEstadia.objects.create(reserva=reserva)

    except ValidationError as e:
        if conflicto_overbooking:
            registrar_auditoria(
                accion="COLISION_OVERBOOKING_PREVENIDA",
                descripcion=f"Intento de reserva bloqueado por traslape en Habitación {hab.numero} entre {fecha_inicio} y {fecha_fin}.",
                nivel='WARNING',
                usuario=usuario,
                ip_origen=ip_origen
            )
        raise e

    registrar_auditoria(
        accion="RESERVA_CREADA",
        descripcion=f"Reserva {reserva.codigo_seguimiento} creada para {huesped.nombre_completo} en Hab. {hab.numero} ({noches} noches, Total: ${monto_total:,.0f} CLP).",
        nivel='INFO',
        usuario=usuario,
        ip_origen=ip_origen
    )

    return reserva


@transaction.atomic
def realizar_checkin(reserva_id, usuario_recepcion, ip_origen=None):
    """
    Transición de estados:
    Reserva: CONFIRMADA -> EN_CURSO
    Habitación: DISPONIBLE -> OCUPADA (Valida rol operativo, fecha vigente y estado físico)
    """
    es_operador_autorizado = bool(
        usuario_recepcion
        and usuario_recepcion.is_authenticated
        and (
            usuario_recepcion.is_superuser
            or (
                hasattr(usuario_recepcion, 'perfil')
                and usuario_recepcion.perfil.rol in ('ADMINISTRADOR', 'RECEPCIONISTA')
            )
        )
    )
    if not es_operador_autorizado:
        raise ValidationError(
            "Acceso denegado: Solo personal con rol activo de Recepción o Administración puede ejecutar un Check-In."
        )

    reserva = Reserva.objects.select_for_update().get(id=reserva_id)

    if reserva.estado != 'CONFIRMADA':
        raise ValidationError(f"No se puede realizar Check-In en una reserva en estado '{reserva.get_estado_display()}'.")

    if date.today() < reserva.fecha_inicio:
        raise ValidationError(
            f"No se puede procesar un Check-In anticipado: la fecha de inicio de la reserva es {reserva.fecha_inicio}."
        )

    hab = Habitacion.objects.select_for_update().get(id=reserva.habitacion_id)
    if hab.estado_fisico != 'DISPONIBLE':
        raise ValidationError(
            f"No se puede realizar Check-In: la Habitación {hab.numero} se encuentra en estado '{hab.get_estado_fisico_display()}'. "
            f"Debe estar marcada como Disponible antes de entregar la llave al huésped."
        )

    reserva.estado = 'EN_CURSO'
    reserva.save()

    # Actualizar estado físico de la habitación
    hab.estado_fisico = 'OCUPADA'
    hab.save()

    # Registrar trazabilidad de recepción
    estadia, _ = RegistroEstadia.objects.get_or_create(reserva=reserva)
    estadia.fecha_checkin_real = timezone.now()
    estadia.recepcionista_checkin = usuario_recepcion
    estadia.save()

    registrar_auditoria(
        accion="CHECK_IN_REALIZADO",
        descripcion=f"Check-In procesado para Reserva {reserva.codigo_seguimiento} (Hab. {hab.numero}) por {usuario_recepcion.username}.",
        nivel='INFO',
        usuario=usuario_recepcion,
        ip_origen=ip_origen
    )
    return reserva


@transaction.atomic
def realizar_checkout(reserva_id, usuario_recepcion, ip_origen=None):
    """
    Transición de estados:
    Reserva: EN_CURSO -> FINALIZADA
    Habitación: OCUPADA -> EN_LIMPIEZA (Ciclo B: pasa a mucamas antes de volver a Disponible)
    """
    reserva = Reserva.objects.select_for_update().get(id=reserva_id)

    if reserva.estado != 'EN_CURSO':
        raise ValidationError(f"No se puede realizar Check-Out a una reserva que no está 'En Curso'. Estado actual: '{reserva.get_estado_display()}'.")

    reserva.estado = 'FINALIZADA'
    reserva.save()

    # Habitación pasa a limpieza inmediata bajo bloqueo pesimista
    hab = Habitacion.objects.select_for_update().get(id=reserva.habitacion_id)
    hab.estado_fisico = 'EN_LIMPIEZA'
    hab.save()

    estadia, _ = RegistroEstadia.objects.get_or_create(reserva=reserva)
    estadia.fecha_checkout_real = timezone.now()
    estadia.recepcionista_checkout = usuario_recepcion
    estadia.save()

    registrar_auditoria(
        accion="CHECK_OUT_REALIZADO",
        descripcion=f"Check-Out procesado para Reserva {reserva.codigo_seguimiento} (Hab. {hab.numero} enviada a Limpieza) por {usuario_recepcion.username}.",
        nivel='INFO',
        usuario=usuario_recepcion,
        ip_origen=ip_origen
    )
    return reserva


@transaction.atomic
def cancelar_reserva(reserva_id, usuario=None, motivo="", ip_origen=None):
    """
    Cancela una reserva y libera inmediatamente la habitación física.
    """
    reserva = Reserva.objects.select_for_update().get(id=reserva_id)

    if reserva.estado in ['FINALIZADA', 'CANCELADA']:
        raise ValidationError(f"La reserva ya se encuentra en estado '{reserva.get_estado_display()}'.")

    estado_anterior = reserva.estado
    reserva.estado = 'CANCELADA'
    if motivo:
        reserva.observaciones += f"\n[Cancelación {timezone.now():%d/%m/%Y %H:%M}]: {motivo}"
    reserva.save()

    # Si estaba en curso y la cancelan, la habitación pasa a limpieza
    if estado_anterior == 'EN_CURSO':
        hab = reserva.habitacion
        hab.estado_fisico = 'EN_LIMPIEZA'
        hab.save()

    registrar_auditoria(
        accion="RESERVA_CANCELADA",
        descripcion=f"Reserva {reserva.codigo_seguimiento} cancelada. Motivo: {motivo or 'No especificado'}.",
        nivel='WARNING',
        usuario=usuario,
        ip_origen=ip_origen
    )
    return reserva
