from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils import timezone
import uuid

class PerfilUsuario(models.Model):
    """
    Extensión del modelo User de Django para roles institucionales del Hotel Ríos del Sur.
    Alineado a los actores de la Evaluación 2 (Administrador y Recepcionista).
    """
    ROLES = [
        ('ADMINISTRADOR', 'Administrador / Gerencia'),
        ('RECEPCIONISTA', 'Personal de Recepción'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='perfil')
    rol = models.CharField(max_length=20, choices=ROLES, default='RECEPCIONISTA')
    codigo_empleado = models.CharField(max_length=20, unique=True, help_text="Código interno (ej. REC-001)")
    telefono = models.CharField(max_length=20, blank=True)

    def es_administrador(self):
        return self.rol == 'ADMINISTRADOR' or self.user.is_superuser

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.get_rol_display()})"


class TipoHabitacion(models.Model):
    """
    Categoría y tarifario de habitaciones según catálogo dinámico del MVP.
    """
    nombre = models.CharField(max_length=50, unique=True)
    descripcion = models.TextField()
    capacidad_maxima = models.PositiveIntegerField(default=2)
    tarifa_base_noche = models.DecimalField(max_digits=10, decimal_places=0, help_text="Tarifa en Pesos Chilenos (CLP)")
    comodidades = models.TextField(help_text="Lista de comodidades separadas por comas (ej. Wi-Fi, TV Cable, Frigobar)")
    icono = models.CharField(max_length=40, default="bi-door-closed", help_text="Clase de ícono Bootstrap Icons")

    class Meta:
        verbose_name = "Tipo de Habitación"
        verbose_name_plural = "Tipos de Habitaciones"

    def lista_comodidades(self):
        return [c.strip() for c in self.comodidades.split(',') if c.strip()]

    def __str__(self):
        return f"{self.nombre} (Cap: {self.capacidad_maxima} pers. - ${self.tarifa_base_noche:,.0f} CLP)"


class Habitacion(models.Model):
    """
    Recurso físico del hotel con estado dinámico (Ciclo B de Evaluación 2).
    """
    ESTADOS_FISICOS = [
        ('DISPONIBLE', 'Disponible'),
        ('OCUPADA', 'Ocupada'),
        ('EN_LIMPIEZA', 'En Limpieza / Aseo'),
        ('MANTENIMIENTO', 'Bloqueada por Mantenimiento'),
    ]

    numero = models.CharField(max_length=10, unique=True, help_text="Número de habitación (ej. 101, 102, 201)")
    piso = models.PositiveIntegerField(default=1)
    tipo = models.ForeignKey(TipoHabitacion, on_delete=models.PROTECT, related_name='habitaciones')
    estado_fisico = models.CharField(max_length=20, choices=ESTADOS_FISICOS, default='DISPONIBLE')
    detalles = models.CharField(max_length=200, blank=True, help_text="Detalle particular (ej. Vista al río, balcón)")

    class Meta:
        verbose_name = "Habitación"
        verbose_name_plural = "Habitaciones"
        ordering = ['piso', 'numero']

    def __str__(self):
        return f"Hab. {self.numero} ({self.tipo.nombre}) - {self.get_estado_fisico_display()}"


class Huesped(models.Model):
    """
    Titular de la reserva y registro de pasajeros (Protegido por Ley 19.628).
    """
    rut_pasaporte = models.CharField(max_length=20, unique=True, help_text="RUT con formato o pasaporte internacional")
    nombre_completo = models.CharField(max_length=150)
    email = models.EmailField()
    telefono = models.CharField(max_length=20)
    nacionalidad = models.CharField(max_length=50, default="Chilena")
    fecha_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Huésped"
        verbose_name_plural = "Huéspedes"
        ordering = ['nombre_completo']

    @property
    def rut_enmascarado(self):
        """Enmascara el documento de identidad para proteger PII según Ley 19.628."""
        doc = self.rut_pasaporte or ""
        if len(doc) <= 5:
            return "***" + doc[-2:]
        return f"{doc[:3]}***{doc[-3:]}"

    @property
    def email_enmascarado(self):
        """Enmascara el correo electrónico para vistas públicas no autenticadas."""
        if not self.email or '@' not in self.email:
            return "***"
        local, dominio = self.email.split('@', 1)
        if len(local) <= 2:
            return f"{local[0]}***@{dominio}"
        return f"{local[:2]}***@{dominio}"

    @property
    def telefono_enmascarado(self):
        """Enmascara el teléfono dejando visibles solo los últimos 3 dígitos."""
        tel = self.telefono or ""
        if len(tel) <= 4:
            return "***"
        return f"******{tel[-3:]}"

    def __str__(self):
        return f"{self.nombre_completo} ({self.rut_pasaporte})"


class Reserva(models.Model):
    """
    Transacción central del sistema hotelero (Ciclo A de Evaluación 2).
    Controla el algoritmo anti-overbooking y transaccionalidad.
    """
    ESTADOS = [
        ('PENDIENTE', 'Pendiente'),
        ('CONFIRMADA', 'Confirmada'),
        ('EN_CURSO', 'En Curso (Check-In Realizado)'),
        ('FINALIZADA', 'Finalizada (Check-Out Realizado)'),
        ('CANCELADA', 'Cancelada'),
        ('NO_SHOW', 'No Show (No Asistió)'),
    ]

    ORIGENES = [
        ('WEB', 'Portal Web Cliente (Autoservicio)'),
        ('RECEPCION', 'Mostrador / Vía Telefónica'),
    ]

    codigo_seguimiento = models.CharField(max_length=12, unique=True, editable=False)
    huesped = models.ForeignKey(Huesped, on_delete=models.PROTECT, related_name='reservas')
    habitacion = models.ForeignKey(Habitacion, on_delete=models.PROTECT, related_name='reservas')
    fecha_inicio = models.DateField(help_text="Fecha de llegada (Check-In)")
    fecha_fin = models.DateField(help_text="Fecha de salida (Check-Out)")
    cantidad_huespedes = models.PositiveIntegerField(default=1)
    monto_total = models.DecimalField(max_digits=10, decimal_places=0, help_text="Total en Pesos Chilenos (CLP)")
    estado = models.CharField(max_length=20, choices=ESTADOS, default='CONFIRMADA')
    origen = models.CharField(max_length=20, choices=ORIGENES, default='WEB')
    observaciones = models.TextField(blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    creado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reservas_creadas')

    class Meta:
        verbose_name = "Reserva"
        verbose_name_plural = "Reservas"
        ordering = ['-fecha_creacion']

    def clean(self):
        super().clean()
        if self.fecha_inicio and self.fecha_fin:
            if self.fecha_fin <= self.fecha_inicio:
                raise ValidationError("La fecha de salida (Check-Out) debe ser estrictamente posterior a la fecha de llegada.")
            if self.cantidad_huespedes and self.habitacion and self.habitacion.tipo:
                if self.cantidad_huespedes > self.habitacion.tipo.capacidad_maxima:
                    raise ValidationError(f"La cantidad de personas ({self.cantidad_huespedes}) excede la capacidad máxima de esta habitación ({self.habitacion.tipo.capacidad_maxima}).")

    def save(self, *args, **kwargs):
        if not self.codigo_seguimiento:
            self.codigo_seguimiento = f"HRS-{uuid.uuid4().hex[:6].upper()}"
        if not self.monto_total and self.habitacion and self.fecha_inicio and self.fecha_fin:
            noches = (self.fecha_fin - self.fecha_inicio).days
            if noches > 0:
                self.monto_total = self.habitacion.tipo.tarifa_base_noche * noches
        super().save(*args, **kwargs)

    @property
    def total_noches(self):
        if self.fecha_inicio and self.fecha_fin:
            return (self.fecha_fin - self.fecha_inicio).days
        return 0

    def __str__(self):
        return f"[{self.codigo_seguimiento}] {self.huesped.nombre_completo} - Hab. {self.habitacion.numero} ({self.fecha_inicio} al {self.fecha_fin})"


class RegistroEstadia(models.Model):
    """
    Trazabilidad de recepción para Check-in y Check-out en terreno.
    """
    reserva = models.OneToOneField(Reserva, on_delete=models.CASCADE, related_name='registro_estadia')
    fecha_checkin_real = models.DateTimeField(null=True, blank=True)
    recepcionista_checkin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='checkins_gestionados')
    fecha_checkout_real = models.DateTimeField(null=True, blank=True)
    recepcionista_checkout = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='checkouts_gestionados')
    observaciones_recepcion = models.TextField(blank=True)

    class Meta:
        verbose_name = "Registro de Estadía"
        verbose_name_plural = "Registros de Estadía"

    def __str__(self):
        return f"Estadía de {self.reserva.codigo_seguimiento}"


class LogAuditoria(models.Model):
    """
    Módulo de Seguridad y Auditoría (OWASP A09 & Ley 21.459).
    Registra operaciones críticas, cambios de estado y potenciales accesos ilícitos.
    """
    NIVELES = [
        ('INFO', 'Información'),
        ('WARNING', 'Advertencia'),
        ('SECURITY', 'Evento de Seguridad'),
        ('ERROR', 'Error Crítico'),
    ]

    fecha_hora = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    ip_origen = models.GenericIPAddressField(null=True, blank=True)
    accion = models.CharField(max_length=100)
    descripcion = models.TextField()
    nivel = models.CharField(max_length=20, choices=NIVELES, default='INFO')

    class Meta:
        verbose_name = "Log de Auditoría"
        verbose_name_plural = "Logs de Auditoría"
        ordering = ['-fecha_hora']

    def __str__(self):
        return f"[{self.fecha_hora:%d/%m/%Y %H:%M:%S}] [{self.nivel}] {self.accion} - {self.descripcion[:60]}"
