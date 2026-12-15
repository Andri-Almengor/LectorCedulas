# QA27 — diagnóstico del punto de finalización de la presentación

Base: QA26.1, rama experimental que incluye el laboratorio sintético y los
vectores de referencia. No modifica el lector físico, su versión, instalador,
escritor ni el sistema de producción.

El candidato mDL ya podía establecer BLE y recibir una respuesta cifrada.
En las pruebas de campo anteriores no hubo divulgación del atributo solicitado
y no se observó diálogo de autorización. El informe anterior descartaba las
banderas de transporte en la rama de respuesta no autenticada. Ahora conserva
solo booleanos de transporte conocidos y una categoría fija de etapa.
No supone que el cierre automático significa consentimiento o rechazo.

## Validación local (no necesita teléfono ni internet después de instalar)

```cmd
py -m pytest tests/unit/test_idc_presentation_diagnostics.py tests/unit/test_idc_photoid_candidate.py tests/unit/test_idc_ble_session_lab.py tests/unit/test_idc_synthetic_e2e.py -q
```

QA27 añade 16 casos. El laboratorio integral QA26.1 requiere confirmar la
corrección de su fixture wrong_root.

## Control de campo

Antes de otra presentación real, comprobar que la aplicación oficial del TSE
permite completar el flujo de autorización con el titular presente. Si el
control oficial no funciona, no repetir solicitudes ni probar identificadores
de atributos no confirmados. Solicitar aclaración del perfil y ReaderAuth.
Cuando el flujo esté aclarado, y con consentimiento explícito, se puede
realizar UNA prueba mDL de país emisor, no nombres ni identificación:

```cmd
py -m tools.idc_diagnostic.photoid_candidate --port COM5 --consent --allow-mdl-candidate --ble-scan-seconds 30
```

Compartir únicamente el JSON de diagnóstico. No compartir QR, capturas,
certificados capturados, nombres, números, fotos ni claves. Si el titular
deniega, no aparece el diálogo, se exige autenticación de lector no disponible
o se recibe data_not_returned, detener las pruebas de campo y aclarar el
protocolo con el proveedor. No hay reintento automático.

`presentation_stage` distingue entre fallo de conexión, perfil GATT
incompleto, transmisión, cierre del titular, timeout, respuesta no autenticada
y respuesta autenticada sin divulgación. AES-GCM autentica el canal, no la
identidad. La validación de credencial se pospone para una etapa posterior,
pero no se habilitará escritura de identidades no verificadas a Lenel.


## QA27.1 — resultado de campo 2026-12-15

El operador confirmó 58 pruebas aprobadas (0.63 s). El enlace, GATT,
envío y AES-GCM funcionaron. La respuesta incluyó un documento mDL y
un error por atributo (issuing_country, data_not_returned), sin namespaces
de issuerSigned. No confundir status general 0 con divulgación.
Se corrige la clasificación del error por atributo. Dos regresiones nuevas.
No se conoce la causa ni se acredita autorización o identidad.

Se añade una vista previa offline de CBOR con valores ficticios fijos,
sin entrada de archivos, BLE ni escritura a formularios. Diez pruebas
nuevas, independientes de la presentación real.

```cmd
py -m pytest tests/unit/test_idc_presentation_diagnostics.py tests/unit/test_idc_photoid_candidate.py tests/unit/test_idc_ble_session_lab.py tests/unit/test_idc_synthetic_e2e.py tests/unit/test_idc_synthetic_attribute_preview.py -q
py -m tools.idc_diagnostic.synthetic_attribute_preview
```

70 pruebas esperadas (58 anteriores + 12). Pendiente ejecución.
No repetir la presentación real sin aclarar autorización/perfil.
