import pytest
from datetime import date, timedelta
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from reservas.models import Habitacion, PerfilUsuario, TipoHabitacion
from reservas.services import crear_reserva_transaccional, realizar_checkin


@pytest.mark.django_db
def test_h03_bloquea_checkin_sin_rol_autorizado_o_en_fecha_futura():
    """
    H-03 (OWASP A01 / ISO 27001 Anexo A 5.15 y 8.26):
    Verifica que realizar_checkin() rechace usuarios sin PerfilUsuario operativo
    autorizado y bloquee la ejecución anticipada de Check-In sobre reservas cuya
    fecha_inicio aún no ha llegado.
    """
    operador = User.objects.create_user(username="rec_h03", password="Password123!")
    PerfilUsuario.objects.create(user=operador, rol="RECEPCIONISTA", codigo_empleado="REC-H03")

    externo_sin_rol = User.objects.create_user(username="externo_h03", password="Password123!")

    tipo = TipoHabitacion.objects.create(
        nombre="Suite Test H03",
        descripcion="Prueba control checkin",
        capacidad_maxima=2,
        tarifa_base_noche=80000,
        comodidades="Wi-Fi",
    )
    hab = Habitacion.objects.create(numero="309", piso=3, tipo=tipo, estado_fisico="DISPONIBLE")

    huesped = {
        "rut_pasaporte": "12.345.678-5",
        "nombre_completo": "Pasajero Prueba H03",
        "email": "h03@test.cl",
        "telefono": "+56911223344",
        "nacionalidad": "Chilena",
    }

    # Caso A: Reserva futura (inicia en 10 días) no debe permitir Check-In hoy
    res_futura = crear_reserva_transaccional(
        datos_huesped=huesped,
        habitacion_id=hab.id,
        fecha_inicio=date.today() + timedelta(days=10),
        fecha_fin=date.today() + timedelta(days=12),
        cantidad_huespedes=2,
    )
    with pytest.raises(ValidationError):
        realizar_checkin(res_futura.id, operador)

    hab.refresh_from_db()
    assert hab.estado_fisico == "DISPONIBLE"

    # Caso B: Reserva vigente hoy, pero invocada por un usuario sin rol institucional
    res_hoy = crear_reserva_transaccional(
        datos_huesped=huesped,
        habitacion_id=hab.id,
        fecha_inicio=date.today(),
        fecha_fin=date.today() + timedelta(days=2),
        cantidad_huespedes=2,
    )
    with pytest.raises(ValidationError):
        realizar_checkin(res_hoy.id, externo_sin_rol)
