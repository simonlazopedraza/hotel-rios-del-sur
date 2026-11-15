from django.urls import path
from . import views

urlpatterns = [
    # Portal Público (Huésped)
    path('', views.inicio_view, name='inicio'),
    path('reservar/<int:habitacion_id>/', views.crear_reserva_view, name='crear_reserva'),
    path('comprobante/<str:codigo>/', views.comprobante_view, name='comprobante'),
    path('consultar-reserva/', views.buscar_reserva_view, name='buscar_reserva'),
    path('cancelar-mi-reserva/<str:codigo>/', views.cancelar_reserva_cliente_view, name='cancelar_reserva_cliente'),

    # Autenticación Personal
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Panel Interno (Recepción / Administración)
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('checkin/<int:reserva_id>/', views.checkin_view, name='checkin'),
    path('checkout/<int:reserva_id>/', views.checkout_view, name='checkout'),
    path('cancelar-reserva/<int:reserva_id>/', views.cancelar_reserva_admin_view, name='cancelar_reserva_admin'),
    path('habitaciones/', views.habitaciones_admin_view, name='habitaciones_admin'),
    path('habitaciones/cambiar-estado/<int:habitacion_id>/', views.cambiar_estado_habitacion_view, name='cambiar_estado_habitacion'),

    # Seguridad y Auditoría (Solo Admin)
    path('auditoria/', views.auditoria_view, name='auditoria'),
]
