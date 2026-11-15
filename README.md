# Sistema de Gestión Hotelera — Hotel Ríos del Sur (Valdivia)
### Prototipo Funcional de Software &bull; Evaluación 3 (35%)
**Asignatura:** Ingeniería de Software (TI3043)  
**Institución:** INACAP &bull; Carrera de Ingeniería en Informática  
**Estudiante:** Simón Lazo Pedraza  

---

## 1. Descripción del Proyecto
El **Sistema de Gestión Hotel Ríos del Sur** es una plataforma web desarrollada en **Python/Django** orientada a erradicar de forma definitiva los problemas operativos diagnosticados en la Evaluación 2:
- **Overbooking Involuntario:** Erradicado mediante transacciones atómicas (ACID) y validación algorítmica de traslapes temporales.
- **Latencia de Disponibilidad:** Consulta en tiempo real de habitaciones y tarifas sin intermediación manual.
- **Control de Ocupación:** Mapa interactivo de habitaciones con estados operativos (*Disponible, Ocupada, En Limpieza, Mantenimiento*).
- **Trazabilidad y Seguridad:** Control de acceso basado en roles (RBAC) y módulo de auditoría según la **Ley 21.459** (Delitos Informáticos en Chile) y buenas prácticas **OWASP Top 10**.

---

## 2. Requisitos Previos e Instalación

El sistema utiliza la biblioteca estándar de Python y Django, permitiendo su despliegue inmediato en cualquier computador (Windows, Linux, macOS).

### Paso 1: Clonar o Descargar el Proyecto
```bash
git clone <URL_DEL_REPOSITORIO>
cd Hotel_Rios_del_Sur
```

### Paso 2: Crear y Activar Entorno Virtual (Opcional pero recomendado)
```bash
# Windows
python -m venv venv
.\venv\Scripts\activate

# Linux / macOS
python3 -m venv venv
source venv/bin/activate
```

### Paso 3: Instalar Dependencias
```bash
pip install -r requirements.txt
```

### Paso 4: Preparar Base de Datos y Cargar Datos Iniciales
El proyecto ya cuenta con las migraciones listas. Para construir la base de datos y cargar el catálogo de habitaciones, usuarios y reservas de prueba:
```bash
python manage.py migrate
python manage.py poblar_hotel
```

### Paso 5: Ejecutar el Servidor de Desarrollo
```bash
python manage.py runserver
```
Abra su navegador web en: **[http://127.0.0.1:8000/](http://127.0.0.1:8000/)**

---

## 3. Credenciales de Demostración del Sistema

| Rol | Usuario | Contraseña | Privilegios y Acceso |
| :--- | :--- | :--- | :--- |
| **Personal de Recepción** | `recepcion` | `Recepcion2026!` | Panel operativo, calendario de ocupación, check-in, check-out, cancelación y creación asistida de reservas. |
| **Administrador / Gerencia** | `admin` | `AdminHotel2026!` | Acceso total: gestión de catálogo, mantenedor de habitaciones, panel de administración Django (`/admin/`) y **Visor de Auditoría de Seguridad** (`/auditoria/`). |
| **Huésped / Público** | *Sin autenticación* | *Acceso abierto* | Consulta de disponibilidad en tiempo real, catálogo web, reserva en línea con comprobante digital y consulta de estado por RUT/código. |

---

## 4. Ejecución de Pruebas Automatizadas (Testing Suite)

Para comprobar el correcto funcionamiento de las reglas de negocio, transacciones anti-overbooking y control de acceso:
```bash
python manage.py test
```
El test suite ejecuta 7 casos de prueba formales:
1. `test_01_creacion_reserva_exitosa`: Verifica emisión de código `HRS-XXXXXX`, cálculo de monto y creación de registro de estadía.
2. `test_02_bloqueo_estricto_overbooking`: Verifica el rechazo de colisiones de reserva para una misma habitación física y el registro del log de seguridad.
3. `test_03_permite_reservas_contiguas`: Certifica que el checkout en la mañana de un pasajero permita el checkin en la tarde del siguiente.
4. `test_04_flujo_checkin_checkout_habitacion`: Valida el ciclo de estados (Confirmada &rarr; En Curso &rarr; Finalizada &rarr; En Limpieza).
5. `test_05_cancelacion_libera_habitacion`: Certifica la liberación instantánea del cupo tras una anulación.
6. `test_06_seguridad_rbac_auditoria`: Comprueba que usuarios de recepción sean bloqueados al intentar ver logs de auditoría (solo Admin).
7. `test_07_validacion_fechas_invalidas`: Valida la consistencia de fechas (fecha de salida posterior a llegada).

---

## 5. Estructura del Proyecto (Separación de Responsabilidades - SoC)

```text
Hotel_Rios_del_Sur/
│
├── config/                  # Configuración central del proyecto Django
│   ├── settings.py          # Ajustes globales, seguridad y base de datos
│   ├── urls.py              # Enrutador principal de URLs
│   └── wsgi.py              # Interfaz WSGI para servidores web
│
├── reservas/                # Aplicación modular de gestión hotelera
│   ├── models.py            # Modelos ORM (Habitacion, Huesped, Reserva, LogAuditoria)
│   ├── services.py          # Lógica de negocio pura (Transacciones ACID y Anti-Overbooking)
│   ├── forms.py             # Formularios Django con validación estricta
│   ├── views.py             # Controladores de vista (Públicas y de Recepción)
│   ├── urls.py              # Rutas internas de la app
│   ├── admin.py             # Registro en el panel Django Admin
│   ├── tests.py             # Batería de pruebas automatizadas
│   └── management/commands/
│       └── poblar_hotel.py  # Script de población de datos iniciales
│
├── static/                  # Archivos estáticos desacoplados (Regla 30 SoC)
│   ├── css/styles.css       # Hoja de estilos centralizada (Cero estilos inline)
│   └── js/app.js            # JavaScript no obstructivo del cliente (Cero scripts embebidos)
│
├── templates/               # Plantillas HTML semánticas y modulares
│   ├── base.html            # Layout maestro responsivo (Navbar, footer, alertas)
│   ├── reservas/            # Vistas funcionales (inicio, dashboard, habitaciones, etc.)
│   └── registration/        # Formulario de inicio de sesión seguro
│
├── manage.py                # CLI de administración de Django
├── requirements.txt         # Especificación de dependencias del proyecto
└── db.sqlite3               # Base de datos relacional (ACID)
```

---

## 6. Cumplimiento Normativo y Seguridad

- **Ley 21.459 (Delitos Informáticos en Chile):** Módulo de auditoría inmutable que registra intentos de acceso no autorizado, prevención de fraudes y modificaciones en registros críticos.
- **Ley 19.628 (Protección de Datos Personales):** Tratamiento confidencial de nombres, RUT y datos de contacto de pasajeros con cláusula informativa visible.
- **OWASP Top 10:** Prevención de Inyección SQL (vía Django ORM parametrizado), mitigación de Cross-Site Scripting (XSS mediante auto-escaping en plantillas), protección CSRF activa en todos los formularios POST y hashing de contraseñas con PBKDF2/SHA256.
