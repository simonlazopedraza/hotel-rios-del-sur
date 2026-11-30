import pytest
from datetime import date, timedelta
from django.core.exceptions import ValidationError
from reservas.forms import ConsultaDisponibilidadForm, ReservaClienteForm
from reservas.models import Habitacion, TipoHabitacion
from reservas.services import crear_reserva_transaccional


@pytest.mark.django_db
def test_h05_aplica_cotas_limite_anticipacion_90_dias_y_estadia_30_noches():
    """
    H-05 (OWASP A04 Insecure Design / ISO 27001 Anexo A 8.26):
    Análisis de Valores Límite sobre horizonte de reserva y acaparamiento de inventario:
    1. Anticipación máxima permitida: 90 días desde hoy (día 90 pasa, día 91 rechaza).
    2. Estadía máxima sin convenio: 30 noches consecutivas (30 noches pasa, 31 noches rechaza).
    """
    tipo = TipoHabitacion.objects.create(
        nombre="Doble Cota H05",
        descripcion="Prueba de valores límite de negocio",
        capacidad_maxima=2,
        tarifa_base_noche=65000,
        comodidades="Wi-Fi",
    )
    hab_a = Habitacion.objects.create(numero="401", piso=4, tipo=tipo, estado_fisico="DISPONIBLE")
    hab_b = Habitacion.objects.create(numero="402", piso=4, tipo=tipo, estado_fisico="DISPONIBLE")

    huesped = {
        "rut_pasaporte": "12.345.678-5",
        "nombre_completo": "Cliente Caso Límite",
        "email": "limite@test.cl",
        "telefono": "+56988776655",
        "nacionalidad": "Chilena",
    }

    hoy = date.today()

    # Borde 1A (Válido): Exactamente 90 días de anticipación -> DEBE PERMITIRSE
    inicio_90 = hoy + timedelta(days=90)
    res_90 = crear_reserva_transaccional(
        datos_huesped=huesped,
        habitacion_id=hab_a.id,
        fecha_inicio=inicio_90,
        fecha_fin=inicio_90 + timedelta(days=2),
        cantidad_huespedes=2,
    )
    assert res_90.estado == "CONFIRMADA"

    # Borde 1B (Inválido): 91 días de anticipación -> DEBE RECHAZARSE
    inicio_91 = hoy + timedelta(days=91)
    with pytest.raises(ValidationError):
        crear_reserva_transaccional(
            datos_huesped=huesped,
            habitacion_id=hab_b.id,
            fecha_inicio=inicio_91,
            fecha_fin=inicio_91 + timedelta(days=2),
            cantidad_huespedes=2,
        )

    # Borde 2A (Válido): Exactamente 30 noches consecutivas -> DEBE PERMITIRSE
    res_30n = crear_reserva_transaccional(
        datos_huesped=huesped,
        habitacion_id=hab_b.id,
        fecha_inicio=hoy + timedelta(days=1),
        fecha_fin=hoy + timedelta(days=31),
        cantidad_huespedes=2,
    )
    assert res_30n.total_noches == 30

    # Borde 2B (Inválido): 31 noches consecutivas (acaparamiento de inventario) -> DEBE RECHAZARSE
    hab_c = Habitacion.objects.create(numero="403", piso=4, tipo=tipo, estado_fisico="DISPONIBLE")
    with pytest.raises(ValidationError):
        crear_reserva_transaccional(
            datos_huesped=huesped,
            habitacion_id=hab_c.id,
            fecha_inicio=hoy + timedelta(days=1),
            fecha_fin=hoy + timedelta(days=32),
            cantidad_huespedes=2,
        )

    # Validación coherente en formularios públicos de búsqueda y reserva
    form_invalido = ConsultaDisponibilidadForm(
        data={
            "fecha_inicio": (hoy + timedelta(days=120)).isoformat(),
            "fecha_fin": (hoy + timedelta(days=122)).isoformat(),
        }
    )
    assert not form_invalido.is_valid()
    assert "fecha_inicio" in form_invalido.errors
