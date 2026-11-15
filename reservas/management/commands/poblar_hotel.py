from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import date, timedelta
from reservas.models import PerfilUsuario, TipoHabitacion, Habitacion, Huesped, Reserva, RegistroEstadia, LogAuditoria

class Command(BaseCommand):
    help = 'Puebla la base de datos del Hotel Ríos del Sur con datos iniciales de prueba y roles de usuario.'

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Iniciando población de base de datos para Hotel Ríos del Sur..."))

        # 1. Usuarios del Sistema (Admin y Recepcionista)
        admin_user, created_admin = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@hotelriosdelsur.cl',
                'first_name': 'Administrador',
                'last_name': 'General',
                'is_staff': True,
                'is_superuser': True,
            }
        )
        if created_admin:
            admin_user.set_password('AdminHotel2026!')
            admin_user.save()
            PerfilUsuario.objects.create(
                user=admin_user,
                rol='ADMINISTRADOR',
                codigo_empleado='ADM-001',
                telefono='+56911223344'
            )
            self.stdout.write(self.style.SUCCESS("[OK] Superusuario 'admin' creado (Clave: AdminHotel2026!)"))
        else:
            self.stdout.write("  Superusuario 'admin' ya existia.")

        rec_user, created_rec = User.objects.get_or_create(
            username='recepcion',
            defaults={
                'email': 'recepcion@hotelriosdelsur.cl',
                'first_name': 'Valeria',
                'last_name': 'Torres',
                'is_staff': True,
                'is_superuser': False,
            }
        )
        if created_rec:
            rec_user.set_password('Recepcion2026!')
            rec_user.save()
            PerfilUsuario.objects.create(
                user=rec_user,
                rol='RECEPCIONISTA',
                codigo_empleado='REC-001',
                telefono='+56955667788'
            )
            self.stdout.write(self.style.SUCCESS("[OK] Recepcionista 'recepcion' creado (Clave: Recepcion2026!)"))
        else:
            self.stdout.write("  Usuario 'recepcion' ya existia.")

        # 2. Tipos de Habitación
        tipos_data = [
            {
                'nombre': 'Habitación Simple Estándar',
                'descripcion': 'Ideal para viajeros individuales o estadías por negocios. Espacio acogedor con escritorio de trabajo, vista interior y luz natural.',
                'capacidad_maxima': 1,
                'tarifa_base_noche': 45000,
                'comodidades': 'Cama 1.5 plazas, Baño privado, Wi-Fi 300 Mbps, Smart TV 43", Calefacción central, Escritorio',
                'icono': 'bi-person'
            },
            {
                'nombre': 'Habitación Doble Twin',
                'descripcion': 'Equipada con dos camas individuales confortables. Excelente opción para colegas de trabajo, amigos o acompañantes turísticos.',
                'capacidad_maxima': 2,
                'tarifa_base_noche': 65000,
                'comodidades': '2 Camas individuales, Baño privado, Wi-Fi alta velocidad, TV Cable HD, Frigobar, Climatización silenciosa',
                'icono': 'bi-people'
            },
            {
                'nombre': 'Matrimonial Superior Río',
                'descripcion': 'Nuestra habitación más solicitada. Cuenta con una amplia cama King Size, balcón privado con vista directa al río Calle-Calle y tina de hidromasaje.',
                'capacidad_maxima': 2,
                'tarifa_base_noche': 85000,
                'comodidades': 'Cama King Size, Balcón con vista al río, Baño en suite con hidromasaje, Smart TV 55", Cafetera Nespresso, Caja fuerte',
                'icono': 'bi-heart'
            },
            {
                'nombre': 'Suite Familiar Ejecutiva',
                'descripcion': 'Espacio premium de dos ambientes: dormitorio principal con cama King y sala de estar privada con sofás cama adicionales. Máximo confort para familias.',
                'capacidad_maxima': 4,
                'tarifa_base_noche': 120000,
                'comodidades': 'Cama King + 2 Camas 1 plaza, 2 Baños completos, Living integrado, Frigobar libre, Vista panorámica, Servicio a la habitación',
                'icono': 'bi-building'
            },
        ]

        tipos_dict = {}
        for t in tipos_data:
            obj, _ = TipoHabitacion.objects.get_or_create(
                nombre=t['nombre'],
                defaults=t
            )
            tipos_dict[t['nombre']] = obj
        self.stdout.write(self.style.SUCCESS(f"[OK] {len(tipos_dict)} Tipos de Habitacion verificados/creados."))

        # 3. Habitaciones Físicas
        habitaciones_data = [
            # Piso 1
            {'numero': '101', 'piso': 1, 'tipo': tipos_dict['Habitación Simple Estándar'], 'estado_fisico': 'DISPONIBLE', 'detalles': 'Piso 1, acceso adaptado para movilidad reducida'},
            {'numero': '102', 'piso': 1, 'tipo': tipos_dict['Habitación Doble Twin'], 'estado_fisico': 'DISPONIBLE', 'detalles': 'Piso 1, vista al jardín interior'},
            {'numero': '103', 'piso': 1, 'tipo': tipos_dict['Matrimonial Superior Río'], 'estado_fisico': 'OCUPADA', 'detalles': 'Piso 1, balcón con vista directa al muelle'},
            {'numero': '104', 'piso': 1, 'tipo': tipos_dict['Suite Familiar Ejecutiva'], 'estado_fisico': 'EN_LIMPIEZA', 'detalles': 'Piso 1, desocupada recientemente por huésped saliente'},
            # Piso 2
            {'numero': '201', 'piso': 2, 'tipo': tipos_dict['Habitación Simple Estándar'], 'estado_fisico': 'DISPONIBLE', 'detalles': 'Piso 2, muy silenciosa, ideal para descanso'},
            {'numero': '202', 'piso': 2, 'tipo': tipos_dict['Habitación Doble Twin'], 'estado_fisico': 'DISPONIBLE', 'detalles': 'Piso 2, orientación norte con luz de mañana'},
            {'numero': '203', 'piso': 2, 'tipo': tipos_dict['Matrimonial Superior Río'], 'estado_fisico': 'DISPONIBLE', 'detalles': 'Piso 2, terraza panorámica con vista al río'},
            {'numero': '204', 'piso': 2, 'tipo': tipos_dict['Suite Familiar Ejecutiva'], 'estado_fisico': 'MANTENIMIENTO', 'detalles': 'Piso 2, en mantención preventiva de aire acondicionado'},
            # Piso 3
            {'numero': '301', 'piso': 3, 'tipo': tipos_dict['Matrimonial Superior Río'], 'estado_fisico': 'DISPONIBLE', 'detalles': 'Piso 3, vista despejada de última planta'},
            {'numero': '302', 'piso': 3, 'tipo': tipos_dict['Suite Familiar Ejecutiva'], 'estado_fisico': 'DISPONIBLE', 'detalles': 'Piso 3, suite principal penthouse'},
        ]

        hab_dict = {}
        for h in habitaciones_data:
            hab_obj, _ = Habitacion.objects.get_or_create(
                numero=h['numero'],
                defaults=h
            )
            hab_dict[h['numero']] = hab_obj
        self.stdout.write(self.style.SUCCESS(f"[OK] {len(hab_dict)} Habitaciones fisicas registradas."))

        # 4. Huéspedes de Prueba
        huespedes_data = [
            {'rut_pasaporte': '19.458.231-K', 'nombre_completo': 'Simón Lazo Pedraza', 'email': 'simon.lazo@alumnos.inacap.cl', 'telefono': '+56977112233', 'nacionalidad': 'Chilena'},
            {'rut_pasaporte': '18.345.678-2', 'nombre_completo': 'Camila Sepúlveda Silva', 'email': 'camila.sepulveda@gmail.com', 'telefono': '+56988223344', 'nacionalidad': 'Chilena'},
            {'rut_pasaporte': 'PA-9928172', 'nombre_completo': 'Jean-Luc Dubois', 'email': 'jeanluc.dubois@tourisme.fr', 'telefono': '+33612345678', 'nacionalidad': 'Francesa'},
            {'rut_pasaporte': '15.789.123-4', 'nombre_completo': 'Rodrigo Valenzuela Pinto', 'email': 'rvalenzuela@australconsulting.cl', 'telefono': '+56999334455', 'nacionalidad': 'Chilena'},
        ]

        huesp_dict = {}
        for h in huespedes_data:
            obj, _ = Huesped.objects.get_or_create(
                rut_pasaporte=h['rut_pasaporte'],
                defaults=h
            )
            huesp_dict[h['rut_pasaporte']] = obj
        self.stdout.write(self.style.SUCCESS(f"[OK] {len(huesp_dict)} Huespedes cargados en el sistema."))

        # 5. Reservas de Prueba
        hoy = date.today()

        # Reserva A: En Curso (Hab 103, ocupada actualmente)
        res_a, cr_a = Reserva.objects.get_or_create(
            codigo_seguimiento='HRS-EN0103',
            defaults={
                'huesped': huesp_dict['18.345.678-2'],
                'habitacion': hab_dict['103'],
                'fecha_inicio': hoy - timedelta(days=1),
                'fecha_fin': hoy + timedelta(days=2),
                'cantidad_huespedes': 2,
                'monto_total': 85000 * 3,
                'estado': 'EN_CURSO',
                'origen': 'WEB',
                'observaciones': 'Check-In procesado al ingreso. Pasajeros solicitaron cama extra si fuera posible.'
            }
        )
        if cr_a:
            RegistroEstadia.objects.create(
                reserva=res_a,
                fecha_checkin_real=timezone.now() - timedelta(days=1, hours=4),
                recepcionista_checkin=rec_user,
                observaciones_recepcion='Pasajera presentó cédula de identidad física.'
            )

        # Reserva B: Confirmada Futura (Hab 201)
        res_b, _ = Reserva.objects.get_or_create(
            codigo_seguimiento='HRS-CF0201',
            defaults={
                'huesped': huesp_dict['19.458.231-K'],
                'habitacion': hab_dict['201'],
                'fecha_inicio': hoy + timedelta(days=3),
                'fecha_fin': hoy + timedelta(days=6),
                'cantidad_huespedes': 1,
                'monto_total': 45000 * 3,
                'estado': 'CONFIRMADA',
                'origen': 'WEB',
                'observaciones': 'Llegada estimada a las 15:00 hrs. Solicitó habitación silenciosa.'
            }
        )
        RegistroEstadia.objects.get_or_create(reserva=res_b)

        # Reserva C: Finalizada (Hab 104, recién salida)
        res_c, cr_c = Reserva.objects.get_or_create(
            codigo_seguimiento='HRS-FN0104',
            defaults={
                'huesped': huesp_dict['PA-9928172'],
                'habitacion': hab_dict['104'],
                'fecha_inicio': hoy - timedelta(days=4),
                'fecha_fin': hoy,
                'cantidad_huespedes': 4,
                'monto_total': 120000 * 4,
                'estado': 'FINALIZADA',
                'origen': 'RECEPCION',
                'creado_por': rec_user,
                'observaciones': 'Huésped internacional, estadía completada satisfactoriamente.'
            }
        )
        if cr_c:
            RegistroEstadia.objects.create(
                reserva=res_c,
                fecha_checkin_real=timezone.now() - timedelta(days=4),
                recepcionista_checkin=rec_user,
                fecha_checkout_real=timezone.now() - timedelta(hours=1),
                recepcionista_checkout=rec_user,
                observaciones_recepcion='Habitación entregada conforme y derivada a mucamas para aseo.'
            )

        # 6. Logs de Auditoría Iniciales (Cumplimiento Ley 21.459 y OWASP)
        LogAuditoria.objects.create(
            accion="SISTEMA_INICIALIZADO",
            descripcion="Población inicial de base de datos y verificación de integridad transaccional.",
            nivel='INFO',
            usuario=admin_user,
            ip_origen='127.0.0.1'
        )

        self.stdout.write(self.style.SUCCESS("[OK] Poblacion de datos completada exitosamente al 100%."))
