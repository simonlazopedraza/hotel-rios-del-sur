import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import User
from django.test import RequestFactory
from reservas.admin import LogAuditoriaAdmin
from reservas.models import LogAuditoria


@pytest.mark.django_db
def test_h04_log_auditoria_es_inmutable_en_django_admin():
    """
    H-04 (Ley 21.459 / OWASP A09 / ISO 27001 Anexo A 8.15):
    Verifica que los registros forenses de LogAuditoria no puedan ser creados
    manualmente, editados ni eliminados desde el panel de administración, incluso
    por una cuenta superusuario.
    """
    superuser = User.objects.create_superuser(
        username="root_h04", email="root@test.cl", password="Password123!"
    )
    evento = LogAuditoria.objects.create(
        accion="EVENTO_FORENSE_CRITICO",
        descripcion="Evidencia de intrusión registrada",
        nivel="SECURITY",
        ip_origen="198.51.100.77",
    )

    factory = RequestFactory()
    request = factory.post("/admin/reservas/logauditoria/")
    request.user = superuser

    log_admin = LogAuditoriaAdmin(LogAuditoria, AdminSite())

    assert log_admin.has_add_permission(request) is False
    assert log_admin.has_change_permission(request, obj=evento) is False
    assert log_admin.has_delete_permission(request, obj=evento) is False
