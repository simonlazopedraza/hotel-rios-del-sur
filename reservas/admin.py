from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from .models import PerfilUsuario, TipoHabitacion, Habitacion, Huesped, Reserva, RegistroEstadia, LogAuditoria

class PerfilUsuarioInline(admin.StackedInline):
    model = PerfilUsuario
    can_delete = False
    verbose_name_plural = 'Perfil Institucional Hotel'

class UserAdmin(BaseUserAdmin):
    inlines = (PerfilUsuarioInline,)

# Re-registrar User
admin.site.unregister(User)
admin.site.register(User, UserAdmin)

@admin.register(TipoHabitacion)
class TipoHabitacionAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'capacidad_maxima', 'tarifa_base_noche')
    search_fields = ('nombre',)

@admin.register(Habitacion)
class HabitacionAdmin(admin.ModelAdmin):
    list_display = ('numero', 'piso', 'tipo', 'estado_fisico')
    list_filter = ('estado_fisico', 'tipo', 'piso')
    search_fields = ('numero',)
    list_editable = ('estado_fisico',)

@admin.register(Huesped)
class HuespedAdmin(admin.ModelAdmin):
    list_display = ('rut_pasaporte', 'nombre_completo', 'email', 'telefono', 'fecha_registro')
    search_fields = ('rut_pasaporte', 'nombre_completo', 'email')

class RegistroEstadiaInline(admin.StackedInline):
    model = RegistroEstadia
    extra = 0

@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = ('codigo_seguimiento', 'huesped', 'habitacion', 'fecha_inicio', 'fecha_fin', 'estado', 'monto_total')
    list_filter = ('estado', 'origen', 'fecha_inicio')
    search_fields = ('codigo_seguimiento', 'huesped__nombre_completo', 'huesped__rut_pasaporte', 'habitacion__numero')
    readonly_fields = ('codigo_seguimiento', 'fecha_creacion', 'fecha_actualizacion')
    inlines = [RegistroEstadiaInline]

@admin.register(LogAuditoria)
class LogAuditoriaAdmin(admin.ModelAdmin):
    list_display = ('fecha_hora', 'nivel', 'accion', 'usuario', 'ip_origen')
    list_filter = ('nivel', 'accion', 'fecha_hora')
    search_fields = ('accion', 'descripcion', 'usuario__username', 'ip_origen')
    readonly_fields = ('fecha_hora', 'nivel', 'accion', 'usuario', 'ip_origen', 'descripcion')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
