import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse
from reservas.models import LogAuditoria, PerfilUsuario


@pytest.mark.django_db
def test_h01_bloqueo_fuerza_bruta_resiste_spoofing_x_forwarded_for(client):
    """
    H-01 (OWASP A07 / ISO 27001 Anexo A 8.5):
    Verifica que un atacante no pueda evadir el bloqueo de 5 intentos fallidos
    en /login/ falsificando distintas IPs en la cabecera X-Forwarded-For, y que
    LogAuditoria registre la IP real de conexión (REMOTE_ADDR) cuando no proviene
    de un proxy inverso explícitamente confiable.
    """
    cache.clear()
    user = User.objects.create_user(username="operador_h01", password="ClaveSegura2026!")
    PerfilUsuario.objects.create(user=user, rol="RECEPCIONISTA", codigo_empleado="REC-H01")

    login_url = reverse("login")

    # 5 intentos fallidos desde la misma conexión real (198.51.100.25),
    # rotando cabeceras X-Forwarded-For falsificadas en cada petición.
    for i in range(1, 6):
        client.post(
            login_url,
            {"username": "operador_h01", "password": "ClaveIncorrecta"},
            REMOTE_ADDR="198.51.100.25",
            HTTP_X_FORWARDED_FOR=f"203.0.113.{i}",
        )

    # En el 6to intento, incluso enviando la contraseña correcta y otra IP falsa,
    # el acceso debe ser rechazado por bloqueo activo de fuerza bruta.
    resp = client.post(
        login_url,
        {"username": "operador_h01", "password": "ClaveSegura2026!"},
        REMOTE_ADDR="198.51.100.25",
        HTTP_X_FORWARDED_FOR="203.0.113.99",
    )

    # No debe redirigir al dashboard ni autenticar la sesión
    assert resp.status_code == 200
    assert "_auth_user_id" not in client.session

    # Debe haberse registrado el evento de bloqueo con la IP real sin contaminar por spoofing
    evento_bloqueo = LogAuditoria.objects.filter(accion="BLOQUEO_FUERZA_BRUTA_LOGIN").first()
    assert evento_bloqueo is not None
    assert evento_bloqueo.ip_origen == "198.51.100.25"
