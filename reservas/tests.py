from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.cache import cache
from django.urls import reverse
from datetime import date, timedelta
from .models import PerfilUsuario, TipoHabitacion, Habitacion, Huesped, Reserva, RegistroEstadia, LogAuditoria
from .forms import ReservaClienteForm, validar_documento_identidad
from .services import (
    crear_reserva_transaccional,
    realizar_checkin,
    realizar_checkout,
    cancelar_reserva,
    verificar_disponibilidad_habitacion
)


class SistemaHoteleroTests(TestCase):
    def setUp(self):
        cache.clear()
        # 1. Configuración de Usuarios y Roles
        self.admin_user = User.objects.create_user(username='admin_test', password='Password123!', is_superuser=True)
        PerfilUsuario.objects.create(user=self.admin_user, rol='ADMINISTRADOR', codigo_empleado='ADM-TEST')

        self.rec_user = User.objects.create_user(username='recepcion_test', password='Password123!')
        PerfilUsuario.objects.create(user=self.rec_user, rol='RECEPCIONISTA', codigo_empleado='REC-TEST')

        # 2. Configuración de Habitación
        self.tipo_doble = TipoHabitacion.objects.create(
            nombre='Doble Test',
            descripcion='Habitación doble para pruebas',
            capacidad_maxima=2,
            tarifa_base_noche=50000,
            comodidades='Wi-Fi, TV'
        )

        self.habitacion = Habitacion.objects.create(
            numero='101',
            piso=1,
            tipo=self.tipo_doble,
            estado_fisico='DISPONIBLE'
        )

        # 3. Datos de Huésped
        self.huesped_data = {
            'rut_pasaporte': '19.458.231-5',
            'nombre_completo': 'Simón Lazo',
            'email': 'simon@test.cl',
            'telefono': '+56912345678',
            'nacionalidad': 'Chilena'
        }

        self.client = Client()

    def test_01_creacion_reserva_exitosa(self):
        """Prueba la creación transaccional de una reserva y el cálculo automático del monto total."""
        hoy = date.today() + timedelta(days=1)
        fin = hoy + timedelta(days=3)  # 3 noches

        reserva = crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=hoy,
            fecha_fin=fin,
            cantidad_huespedes=2,
            origen='WEB'
        )

        self.assertIsNotNone(reserva.codigo_seguimiento)
        self.assertTrue(reserva.codigo_seguimiento.startswith('HRS-'))
        self.assertEqual(reserva.total_noches, 3)
        self.assertEqual(reserva.monto_total, 150000)
        self.assertEqual(reserva.estado, 'CONFIRMADA')

    def test_02_bloqueo_estricto_overbooking(self):
        """Prueba crítica: Verifica que el sistema rechace traslapes de fechas en la misma habitación."""
        inicio_1 = date.today() + timedelta(days=5)
        fin_1 = inicio_1 + timedelta(days=4)  # Días 5 al 9

        # Primera reserva exitosa
        crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=inicio_1,
            fecha_fin=fin_1,
            cantidad_huespedes=2
        )

        # Intento de segunda reserva solapada (Días 7 al 10)
        inicio_2 = date.today() + timedelta(days=7)
        fin_2 = inicio_1 + timedelta(days=5)

        huesped_2 = {
            'rut_pasaporte': '15.222.333-4',
            'nombre_completo': 'Otro Cliente',
            'email': 'otro@test.cl',
            'telefono': '+56987654321',
            'nacionalidad': 'Chilena'
        }

        with self.assertRaises(ValidationError):
            crear_reserva_transaccional(
                datos_huesped=huesped_2,
                habitacion_id=self.habitacion.id,
                fecha_inicio=inicio_2,
                fecha_fin=fin_2,
                cantidad_huespedes=1
            )

        # Verificar que se registró la alerta de colisión en LogAuditoria
        log_colision = LogAuditoria.objects.filter(accion='COLISION_OVERBOOKING_PREVENIDA').exists()
        self.assertTrue(log_colision)

    def test_03_permite_reservas_consecutivas_mismo_dia_checkout_checkin(self):
        """Verifica que si un huésped hace Check-Out el día X, otro pueda hacer Check-In ese mismo día X."""
        dia_1 = date.today() + timedelta(days=10)
        dia_2 = dia_1 + timedelta(days=2)
        dia_3 = dia_2 + timedelta(days=2)

        res1 = crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=dia_1,
            fecha_fin=dia_2,
            cantidad_huespedes=2
        )
        self.assertEqual(res1.estado, 'CONFIRMADA')

        # Segunda reserva inicia exactamente cuando termina la primera (dia_2)
        res2 = crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=dia_2,
            fecha_fin=dia_3,
            cantidad_huespedes=2
        )
        self.assertEqual(res2.estado, 'CONFIRMADA')

    def test_04_ciclo_vida_checkin_y_checkout_sincroniza_habitacion(self):
        """Prueba la máquina de estados acoplada: Check-In ocupa habitación y Check-Out la envía a Limpieza."""
        hoy = date.today()
        fin = hoy + timedelta(days=2)

        res = crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=hoy,
            fecha_fin=fin,
            cantidad_huespedes=2
        )

        # Ejecutar Check-In
        realizar_checkin(res.id, self.rec_user)
        res.refresh_from_db()
        self.habitacion.refresh_from_db()

        self.assertEqual(res.estado, 'EN_CURSO')
        self.assertEqual(self.habitacion.estado_fisico, 'OCUPADA')
        self.assertIsNotNone(res.registro_estadia.fecha_checkin_real)

        # Ejecutar Check-Out
        realizar_checkout(res.id, self.rec_user)
        res.refresh_from_db()
        self.habitacion.refresh_from_db()

        self.assertEqual(res.estado, 'FINALIZADA')
        self.assertEqual(self.habitacion.estado_fisico, 'EN_LIMPIEZA')
        self.assertIsNotNone(res.registro_estadia.fecha_checkout_real)

    def test_05_cancelacion_libera_disponibilidad(self):
        """Verifica que al cancelar una reserva confirmada, el rango de fechas vuelva a estar disponible."""
        hoy = date.today() + timedelta(days=15)
        fin = hoy + timedelta(days=3)

        res = crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=hoy,
            fecha_fin=fin,
            cantidad_huespedes=2
        )

        # Cancelar
        cancelar_reserva(res.id, usuario=self.rec_user, motivo="Cliente no puede viajar")
        res.refresh_from_db()
        self.assertEqual(res.estado, 'CANCELADA')

        # Ahora el rango debe estar disponible nuevamente
        disp = verificar_disponibilidad_habitacion(self.habitacion.id, hoy, fin)
        self.assertTrue(disp)

    def test_06_seguridad_rbac_auditoria(self):
        """Prueba que solo Administradores puedan ver los logs de seguridad y que recepcionistas sean denegados."""
        # Intento de Recepcionista
        self.client.login(username='recepcion_test', password='Password123!')
        response_rec = self.client.get(reverse('auditoria'))
        # Debe redirigir al dashboard por falta de permisos
        self.assertEqual(response_rec.status_code, 302)

        # Intento de Administrador
        self.client.logout()
        self.client.login(username='admin_test', password='Password123!')
        response_admin = self.client.get(reverse('auditoria'))
        self.assertEqual(response_admin.status_code, 200)
        self.assertTemplateUsed(response_admin, 'reservas/auditoria.html')

    def test_07_validacion_fechas_invalidas(self):
        """Prueba que fechas invertidas o iguales disparen error."""
        hoy = date.today() + timedelta(days=2)
        with self.assertRaises(ValidationError):
            crear_reserva_transaccional(
                datos_huesped=self.huesped_data,
                habitacion_id=self.habitacion.id,
                fecha_inicio=hoy,
                fecha_fin=hoy,  # 0 noches
                cantidad_huespedes=1
            )

    def test_08_buscar_reserva_view_sin_error_500(self):
        """Verifica que la vista pública de búsqueda opere sin NameError por código o RUT."""
        hoy = date.today() + timedelta(days=1)
        fin = hoy + timedelta(days=2)
        res = crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=hoy,
            fecha_fin=fin,
            cantidad_huespedes=2
        )
        resp_codigo = self.client.get(reverse('buscar_reserva'), {'q': res.codigo_seguimiento})
        self.assertEqual(resp_codigo.status_code, 200)
        self.assertContains(resp_codigo, res.codigo_seguimiento)

        resp_rut = self.client.get(reverse('buscar_reserva'), {'q': '19458231-5'})
        self.assertEqual(resp_rut.status_code, 200)
        self.assertContains(resp_rut, res.codigo_seguimiento)

    def test_09_bloqueo_checkin_habitacion_en_limpieza_o_mantenimiento(self):
        """Verifica que realizar_checkin rechace habitaciones que aún están EN_LIMPIEZA."""
        hoy = date.today()
        fin = hoy + timedelta(days=2)
        res = crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=hoy,
            fecha_fin=fin,
            cantidad_huespedes=2
        )
        self.habitacion.estado_fisico = 'EN_LIMPIEZA'
        self.habitacion.save()

        with self.assertRaises(ValidationError):
            realizar_checkin(res.id, self.rec_user)

    def test_10_bloqueo_cambio_estado_habitacion_con_reserva_en_curso(self):
        """Verifica que no se pueda pasar a DISPONIBLE o MANTENIMIENTO una habitación con reserva EN_CURSO."""
        hoy = date.today()
        fin = hoy + timedelta(days=2)
        res = crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=hoy,
            fecha_fin=fin,
            cantidad_huespedes=2
        )
        realizar_checkin(res.id, self.rec_user)

        self.client.login(username='recepcion_test', password='Password123!')
        self.client.post(
            reverse('cambiar_estado_habitacion', args=[self.habitacion.id]),
            {'estado_fisico': 'DISPONIBLE'}
        )
        self.habitacion.refresh_from_db()
        self.assertEqual(self.habitacion.estado_fisico, 'OCUPADA')

    def test_11_seguridad_rbac_creacion_habitacion_solo_admin(self):
        """Verifica que un recepcionista no pueda crear habitaciones vía POST (OWASP A01)."""
        self.client.login(username='recepcion_test', password='Password123!')
        self.client.post(reverse('habitaciones_admin'), {
            'numero': '999',
            'piso': 9,
            'tipo': self.tipo_doble.id,
            'estado_fisico': 'DISPONIBLE',
            'detalles': 'Intento no autorizado'
        })
        self.assertFalse(Habitacion.objects.filter(numero='999').exists())

    def test_12_validacion_documento_y_cancelacion_cliente(self):
        """Verifica rechazo de documentos inválidos ('ABCD') y anulación por autoservicio verificando RUT."""
        with self.assertRaises(ValidationError):
            validar_documento_identidad("ABCD")

        hoy = date.today() + timedelta(days=4)
        fin = hoy + timedelta(days=2)
        res = crear_reserva_transaccional(
            datos_huesped=self.huesped_data,
            habitacion_id=self.habitacion.id,
            fecha_inicio=hoy,
            fecha_fin=fin,
            cantidad_huespedes=2
        )

        # Intento con RUT erróneo no debe cancelar
        self.client.post(reverse('cancelar_reserva_cliente', args=[res.codigo_seguimiento]), {
            'rut_verificacion': '11.111.111-1',
            'motivo': 'Intento impostor'
        })
        res.refresh_from_db()
        self.assertEqual(res.estado, 'CONFIRMADA')

        # Intento con RUT correcto del titular sí cancela
        self.client.post(reverse('cancelar_reserva_cliente', args=[res.codigo_seguimiento]), {
            'rut_verificacion': '19.458.231-5',
            'motivo': 'Cambio de fecha de viaje'
        })
        res.refresh_from_db()
        self.assertEqual(res.estado, 'CANCELADA')
