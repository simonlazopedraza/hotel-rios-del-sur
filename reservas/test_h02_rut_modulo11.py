import pytest
from django.core.exceptions import ValidationError
from reservas.forms import validar_documento_identidad


def test_h02_rechaza_rut_con_digito_verificador_falso_modulo11():
    """
    H-02 (OWASP A03 / ISO 27001 Anexo A 8.28):
    Verifica que validar_documento_identidad() valide matemáticamente el dígito
    verificador chileno mediante el algoritmo Módulo 11 (para 12.345.678 el DV real es 5).
    """
    # RUT válido debe normalizarse correctamente
    assert validar_documento_identidad("12345678-5") == "12.345.678-5"

    # RUT con formato aparente válido pero dígito verificador falso debe ser rechazado
    with pytest.raises(ValidationError):
        validar_documento_identidad("12.345.678-0")

    with pytest.raises(ValidationError):
        validar_documento_identidad("12.345.678-K")
