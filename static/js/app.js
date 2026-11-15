/**
 * Hotel Ríos del Sur — Lógica JavaScript del Cliente
 * Estricta Separación de Responsabilidades (SoC) — Regla 30
 * Sin scripts embebidos, sin atributos onclick inline.
 */

document.addEventListener('DOMContentLoaded', function () {
    'use strict';

    // 1. Configuración de Fechas Locales (Prevención de desfase UTC nocturno en Chile)
    // Usamos 'en-CA' para obtener formato ISO 'YYYY-MM-DD' en la hora local del navegador
    const today = new Date().toLocaleDateString('en-CA');
    const fechaInicioInput = document.getElementById('id_fecha_inicio');
    const fechaFinInput = document.getElementById('id_fecha_fin');

    if (fechaInicioInput) {
        fechaInicioInput.min = today;
        if (!fechaInicioInput.value) {
            fechaInicioInput.value = today;
        }
    }

    if (fechaFinInput) {
        fechaFinInput.min = today;
        if (!fechaFinInput.value) {
            const tomorrowDate = new Date();
            tomorrowDate.setDate(tomorrowDate.getDate() + 1);
            fechaFinInput.value = tomorrowDate.toLocaleDateString('en-CA');
        }
    }

    // Asegurar que fecha_fin sea siempre posterior a fecha_inicio sin saltos de zona horaria
    if (fechaInicioInput && fechaFinInput) {
        fechaInicioInput.addEventListener('change', function () {
            const valInicio = fechaInicioInput.value;
            if (!valInicio) return;

            fechaFinInput.min = valInicio;

            if (fechaFinInput.value <= valInicio) {
                const parts = valInicio.split('-');
                if (parts.length === 3) {
                    const nextDay = new Date(parseInt(parts[0], 10), parseInt(parts[1], 10) - 1, parseInt(parts[2], 10));
                    nextDay.setDate(nextDay.getDate() + 1);
                    fechaFinInput.value = nextDay.toLocaleDateString('en-CA');
                }
            }
        });
    }

    // 2. Auto-desvanecimiento elegante de alertas flash de Django (7 segundos)
    const alerts = document.querySelectorAll('.alert-dismissible');
    alerts.forEach(function (alertElem) {
        setTimeout(function () {
            if (window.bootstrap && bootstrap.Alert) {
                const bsAlert = bootstrap.Alert.getOrCreateInstance(alertElem);
                if (bsAlert) {
                    bsAlert.close();
                }
            }
        }, 7000);
    });

    // 3. Confirmación previa para acciones operativas (Check-In, Check-Out, Anulación)
    const confirmForms = document.querySelectorAll('.form-confirmar-accion');
    confirmForms.forEach(function (formElem) {
        formElem.addEventListener('submit', function (event) {
            const confirmMsg = formElem.getAttribute('data-confirm') || '¿Está seguro de procesar esta operación en el sistema?';
            if (!window.confirm(confirmMsg)) {
                event.preventDefault();
            }
        });
    });

    // 4. Botón de Impresión Oficial del Comprobante / Voucher
    const btnImprimir = document.getElementById('btn-imprimir-voucher');
    if (btnImprimir) {
        btnImprimir.addEventListener('click', function () {
            window.print();
        });
    }

    // 5. Botones "Consultar" en el catálogo: preseleccionan el tipo de habitación y consultan disponibilidad real
    const btnConsultarTipos = document.querySelectorAll('.btn-consultar-tipo');
    const searchForm = document.getElementById('form-disponibilidad');
    const tipoSelect = document.getElementById('id_tipo_habitacion');

    if (btnConsultarTipos.length > 0 && searchForm && tipoSelect) {
        btnConsultarTipos.forEach(function (btn) {
            btn.addEventListener('click', function () {
                const tipoId = btn.getAttribute('data-tipo-id');
                if (tipoId) {
                    tipoSelect.value = tipoId;
                }
                searchForm.submit();
            });
        });
    }

    // 6. Soporte para botones interactivos sin onclick inline (Data-action triggers)
    const toggleButtons = document.querySelectorAll('[data-toggle-target]');
    toggleButtons.forEach(function (btn) {
        btn.addEventListener('click', function () {
            const targetId = btn.getAttribute('data-toggle-target');
            const targetElem = document.getElementById(targetId);
            if (targetElem) {
                targetElem.classList.toggle('d-none');
            }
        });
    });
});
