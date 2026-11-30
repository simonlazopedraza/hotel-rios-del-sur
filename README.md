# Sistema de Gestión Hotelera — Hotel Ríos del Sur (Valdivia)
### Prototipo Funcional Auditado &bull; Evaluación Sumativa 4
**Asignatura:** Ingeniería de Software (TI3043)  
**Institución:** INACAP &bull; Carrera de Ingeniería en Informática  
**Estudiante:** Simón Lazo Pedraza  
**Docente:** Cristian Carrasco Venegas  

---

## 1. Descripción del Proyecto
El **Sistema Web de Gestión Hotel Ríos del Sur** es una aplicación transaccional desarrollada en **Python / Django (MVT)** diseñada para erradicar las brechas operativas y de seguridad del establecimiento:
- **Control Anti-Overbooking ACID:** Transacciones atómicas (`transaction.atomic`) con bloqueo pesimista de fila (`select_for_update`) sobre el inventario físico.
- **Cotas de Negocio contra Acaparamiento (`H-05`):** Horizonte máximo de anticipación de `90` días y tope de `30` noches consecutivas por reserva en línea.
- **Seguridad OWASP Top 10, Ley N° 21.459, Ley N° 19.628 e ISO/IEC 27001:2022:** Control de acceso por roles (RBAC), bloqueo contra fuerza bruta inmune a spoofing `X-Forwarded-For` (`H-01`), validación algorítmica Módulo 11 de RUT (`H-02`), validación de rol y vigencia temporal en Check-In (`H-03`), enmascaramiento dinámico de PII en vistas públicas y bitácora forense `LogAuditoria` inmutable (`H-04`).

---

## 2. Instalación y Puesta en Marcha Reproducible

### Paso 1: Clonar el repositorio (o descomprimir el archivo `.zip`)
```bash
git clone https://github.com/simonlazopedraza/hotel-rios-del-sur.git
cd hotel-rios-del-sur
```

### Paso 2: Crear entorno virtual e instalar dependencias
```bash
python -m venv venv
# En Windows:
.\venv\Scripts\activate
# En Linux / macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### Paso 3: Aplicar migraciones y cargar semilla demostrativa
```bash
python manage.py migrate
python manage.py poblar_hotel
```

### Paso 4: Ejecutar la suite de pruebas automatizadas (`pytest`)
```bash
python -m pytest
```
Ejecuta **17 pruebas automatizadas** (`12` funcionales/transaccionales base + `5` pruebas de regresión `H-01` a `H-05` configuradas en `pytest.ini`).

### Paso 5: Iniciar el servidor local
```bash
python manage.py runserver
```
Disponible en: **[http://127.0.0.1:8000/](http://127.0.0.1:8000/)**

---

## 3. Credenciales de Demostración Académica

| Rol | Usuario | Contraseña | Alcance |
| :--- | :--- | :--- | :--- |
| **Recepcionista** | `recepcion` | `Recepcion2026!` | Panel operativo (`/dashboard/`), Check-In, Check-Out, anulación asistida y actualización de estado de limpieza. |
| **Administrador** | `admin` | `AdminHotel2026!` | Acceso completo: recepción, alta de habitaciones (`/habitaciones/`), auditoría forense (`/auditoria/`) y Django Admin (`/admin/`). |
| **Huésped** | *Público* | *Sin login* | Búsqueda de disponibilidad, reserva en línea, comprobante imprimible con PII protegida y anulación validando RUT titular. |

---

## 4. Estructura Modular del Proyecto (SoC)

```text
Hotel_Rios_del_Sur/
├── config/                                        # Configuración global y endurecimiento HTTP
├── reservas/                                      # Dominio hotelero, modelos 3FN, servicios ACID y vistas
│   ├── models.py                                  # 7 modelos relacionales en 3FN
│   ├── services.py                                # Transacciones ACID, cotas H-05 y auditoría
│   ├── forms.py                                   # Validación Módulo 11 (H-02) y sanitización XSS
│   ├── views.py                                   # Controladores RBAC y anti-spoofing IP (H-01)
│   ├── admin.py                                   # LogAuditoria append-only inmutable (H-04)
│   ├── tests.py                                   # 12 pruebas integrales base
│   └── test_h01_*.py .. test_h05_*.py             # 5 módulos pytest de regresión de hallazgos
├── static/                                        # CSS y JS estrictamente desacoplados
├── templates/                                     # Plantillas HTML5 semánticas
├── pytest.ini                                     # Configuración declarativa de pytest
├── requirements.txt                               # Dependencias del entorno
└── manage.py                                      # CLI administrativo de Django
```
