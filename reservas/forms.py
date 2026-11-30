from django import forms
from django.core.exceptions import ValidationError
from django.utils.html import strip_tags
from datetime import date
import re
from .models import TipoHabitacion, Habitacion, Huesped, Reserva
from .services import MAX_DIAS_ANTICIPACION, MAX_NOCHES_ESTADIA


def _validar_rango_fechas_form(form_instance, inicio, fin):
    """Validador reutilizable (DRY) de cotas temporales en formularios públicos."""
    hoy = date.today()
    if inicio < hoy:
        form_instance.add_error('fecha_inicio', "La fecha de llegada (Check-In) no puede estar en el pasado.")
    elif (inicio - hoy).days > MAX_DIAS_ANTICIPACION:
        form_instance.add_error(
            'fecha_inicio',
            f"Solo se admiten reservas con hasta {MAX_DIAS_ANTICIPACION} días de anticipación."
        )
    if fin <= inicio:
        form_instance.add_error('fecha_fin', "La fecha de salida (Check-Out) debe ser posterior a la llegada.")
    elif (fin - inicio).days > MAX_NOCHES_ESTADIA:
        form_instance.add_error(
            'fecha_fin',
            f"La duración máxima por reserva en línea es de {MAX_NOCHES_ESTADIA} noches."
        )


def calcular_dv_modulo11(cuerpo_rut: str) -> str:
    """
    Calcula el dígito verificador de un RUT chileno según algoritmo Módulo 11.
    """
    Factores = [2, 3, 4, 5, 6, 7]
    suma = 0
    for i, digito in enumerate(reversed(cuerpo_rut)):
        suma += int(digito) * Factores[i % len(Factores)]
    resto = 11 - (suma % 11)
    if resto == 11:
        return '0'
    elif resto == 10:
        return 'K'
    return str(resto)


def validar_documento_identidad(valor: str) -> str:
    """
    Valida y normaliza un RUT chileno o Pasaporte internacional (Protección OWASP A03 / Ley 19.628).
    Rechaza cadenas arbitrarias como 'ABCD', '1234', '0-0' o inyecciones XSS.
    """
    limpio = strip_tags(valor or "").strip().upper()
    if not limpio or len(limpio) < 6 or len(limpio) > 20:
        raise ValidationError("Ingrese un RUT chileno válido (ej. 12.345.678-5) o Pasaporte (6 a 20 caracteres).")

    # Verificar si tiene estructura de RUT chileno (con o sin puntos, con guión)
    sin_puntos = limpio.replace(".", "")
    patron_rut = re.compile(r"^(\d{7,8})-([\dK])$")
    match_rut = patron_rut.match(sin_puntos)
    if match_rut:
        cuerpo, dv = match_rut.groups()
        if int(cuerpo) < 1000000:
            raise ValidationError("El número de RUT ingresado no corresponde a un rango válido.")
        dv_esperado = calcular_dv_modulo11(cuerpo)
        if dv != dv_esperado:
            raise ValidationError("El dígito verificador del RUT ingresado no es válido (algoritmo Módulo 11).")
        # Formatear canónicamente XX.XXX.XXX-Y
        cuerpo_int = f"{int(cuerpo):,}".replace(",", ".")
        return f"{cuerpo_int}-{dv}"

    # Si no es RUT con guión, validar como Pasaporte Internacional (debe contener letras y números)
    patron_pasaporte = re.compile(r"^[A-Z0-9-]{6,20}$")
    tiene_letra = any(c.isalpha() for c in limpio)
    tiene_numero = any(c.isdigit() for c in limpio)
    if patron_pasaporte.match(limpio) and tiene_letra and tiene_numero:
        return limpio

    raise ValidationError(
        "Formato de documento inválido. Ingrese un RUT chileno con guión (ej. 18.345.678-2) o un Pasaporte alfanumérico (ej. PA-9928172)."
    )


class ConsultaDisponibilidadForm(forms.Form):
    fecha_inicio = forms.DateField(
        label="Fecha de Llegada (Check-In)",
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control', 'id': 'id_fecha_inicio'})
    )
    fecha_fin = forms.DateField(
        label="Fecha de Salida (Check-Out)",
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control', 'id': 'id_fecha_fin'})
    )
    tipo_habitacion = forms.ModelChoiceField(
        queryset=TipoHabitacion.objects.all(),
        required=False,
        empty_label="Todas las categorías",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    huespedes = forms.IntegerField(
        label="Cantidad de Personas",
        required=False,
        min_value=1,
        max_value=6,
        initial=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'max': '6'})
    )

    def clean(self):
        cleaned_data = super().clean()
        inicio = cleaned_data.get('fecha_inicio')
        fin = cleaned_data.get('fecha_fin')

        if inicio and fin:
            _validar_rango_fechas_form(self, inicio, fin)
        return cleaned_data


class ReservaClienteForm(forms.Form):
    # Datos de la Reserva
    habitacion_id = forms.IntegerField(widget=forms.HiddenInput())
    fecha_inicio = forms.DateField(widget=forms.HiddenInput())
    fecha_fin = forms.DateField(widget=forms.HiddenInput())
    cantidad_huespedes = forms.IntegerField(
        label="Cantidad de Huéspedes",
        min_value=1,
        max_value=6,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'id': 'id_cant_huespedes', 'min': '1', 'max': '6'})
    )

    # Datos Personales del Huésped (Protección Ley 19.628)
    rut_pasaporte = forms.CharField(
        label="RUT o Pasaporte",
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. 18.345.678-2 o PA-9928172'})
    )
    nombre_completo = forms.CharField(
        label="Nombre Completo",
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Camila Sepúlveda Silva'})
    )
    email = forms.EmailField(
        label="Correo Electrónico",
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'camila.sepulveda@correo.cl'})
    )
    telefono = forms.CharField(
        label="Teléfono de Contacto",
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+56 9 8822 3344'})
    )
    nacionalidad = forms.CharField(
        label="Nacionalidad",
        max_length=50,
        initial="Chilena",
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    observaciones = forms.CharField(
        label="Peticiones Especiales (Opcional)",
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Ej. Hora estimada de llegada, cuna adicional, etc.'})
    )

    def clean_rut_pasaporte(self):
        return validar_documento_identidad(self.cleaned_data.get('rut_pasaporte', ''))

    def clean_nombre_completo(self):
        nombre = strip_tags(self.cleaned_data.get('nombre_completo', '')).strip()
        if len(nombre) < 3:
            raise ValidationError("Ingrese el nombre y apellido completo del huésped titular.")
        return nombre

    def clean_telefono(self):
        telefono = strip_tags(self.cleaned_data.get('telefono', '')).strip()
        if len(telefono) < 7:
            raise ValidationError("Ingrese un número telefónico de contacto válido.")
        return telefono

    def clean_nacionalidad(self):
        return strip_tags(self.cleaned_data.get('nacionalidad', 'Chilena')).strip() or "Chilena"

    def clean_observaciones(self):
        return strip_tags(self.cleaned_data.get('observaciones', '')).strip()

    def clean(self):
        cleaned_data = super().clean()
        inicio = cleaned_data.get('fecha_inicio')
        fin = cleaned_data.get('fecha_fin')
        hab_id = cleaned_data.get('habitacion_id')
        cant = cleaned_data.get('cantidad_huespedes')

        if inicio and fin:
            _validar_rango_fechas_form(self, inicio, fin)

        if hab_id and cant:
            hab = Habitacion.objects.select_related('tipo').filter(id=hab_id).first()
            if hab and cant > hab.tipo.capacidad_maxima:
                self.add_error(
                    'cantidad_huespedes',
                    f"La cantidad de personas ({cant}) supera la capacidad máxima de la {hab.tipo.nombre} ({hab.tipo.capacidad_maxima} huéspedes)."
                )
        return cleaned_data


class HabitacionForm(forms.ModelForm):
    class Meta:
        model = Habitacion
        fields = ['numero', 'piso', 'tipo', 'estado_fisico', 'detalles']
        widgets = {
            'numero': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. 105'}),
            'piso': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'max': '10'}),
            'tipo': forms.Select(attrs={'class': 'form-select'}),
            'estado_fisico': forms.Select(attrs={'class': 'form-select'}),
            'detalles': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Vista al río, balcón amplio'}),
        }

    def clean_numero(self):
        return strip_tags(self.cleaned_data.get('numero', '')).strip()

    def clean_detalles(self):
        return strip_tags(self.cleaned_data.get('detalles', '')).strip()


class CambiarEstadoHabitacionForm(forms.ModelForm):
    class Meta:
        model = Habitacion
        fields = ['estado_fisico']
        widgets = {
            'estado_fisico': forms.Select(attrs={'class': 'form-select form-select-sm'})
        }


class CancelarReservaForm(forms.Form):
    motivo = forms.CharField(
        label="Motivo de Cancelación",
        required=True,
        max_length=300,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Especifique la causa de la anulación...'})
    )

    def clean_motivo(self):
        return strip_tags(self.cleaned_data.get('motivo', '')).strip()


class CancelarReservaClienteForm(forms.Form):
    rut_verificacion = forms.CharField(
        label="Confirme su RUT o Pasaporte Titular",
        required=True,
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control form-control-sm', 'placeholder': 'RUT o Pasaporte del titular'})
    )
    motivo = forms.CharField(
        label="Motivo de Anulación",
        required=False,
        max_length=250,
        widget=forms.TextInput(attrs={'class': 'form-control form-control-sm', 'placeholder': 'Ej. Cambio de itinerario de viaje'})
    )

    def clean_rut_verificacion(self):
        return strip_tags(self.cleaned_data.get('rut_verificacion', '')).strip().upper()

    def clean_motivo(self):
        return strip_tags(self.cleaned_data.get('motivo', '')).strip()
