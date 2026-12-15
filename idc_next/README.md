# IDC Next — laboratorio independiente (DMS)

Nuevo proyecto dentro de LectorCedulas, creado desde main. No importa los
módulos anteriores de IDC, ni modifica el runtime físico, el dashboard,
las configuraciones, el instalador o Lenel.

## Enfoque nuevo

Separar la aplicación Windows y el contrato de datos de la implementación
del proveedor de identidad. Prioridad: utilizar una interfaz oficialmente
autorizada o un SDK interoperable probado, en vez de adivinar namespaces
y atributos. La prueba anterior recibió un error de atributo aun con
Internet; no repetir la misma solicitud. El control oficial sí mostró los
datos con Internet, pero falló offline en el entorno probado.

Esta primera entrega es un laboratorio funcional, NO un lector IDC real
completo. La interfaz muestra exclusivamente datos ficticios. El diagnóstico
de hardware reconoce la forma de DeviceEngagement y observa anuncios BLE;
puede examinar metadatos GATT sin leer ni escribir características,
pero no solicita atributos al teléfono. El diagnóstico de sesión local puede validar el punto de curva y derivar
claves efímeras; no verifica firmas ni autenticidad de la identidad. No guarda QR, identificadores, nombres,
fotografías ni credenciales. No escribe a formularios. No tiene API online.

## Arranque en Windows

Desde la raíz del repositorio:

```cmd
cd idc_next
START_IDC_NEXT.bat
```

Python 3.10+ con Tkinter; ninguna dependencia externa para la demo.
También se puede ejecutar:

```cmd
py app.py --demo
py app.py --readiness
py -m unittest -v test_lab
```

La ventana permite iniciar, autorizar o denegar una solicitud ficticia,
ver seis campos, limpiar y expirar la sesión a los 30 segundos. Los
identificadores ficticios no son números de cédula válidos.

## Hardware opcional

```cmd
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-hardware.txt
.venv\Scripts\python.exe app.py --ports
.venv\Scripts\python.exe -m unittest -v test_lab
```

Cerrar el lector principal y el verificador oficial antes de abrir COM5.
Con titular presente y su permiso, solo para inspeccionar el QR:

```cmd
.venv\Scripts\python.exe app.py --port COM5 --consent
```

Si se requiere comprobar publicidad BLE, usar un QR nuevo:

```cmd
.venv\Scripts\python.exe app.py --port COM5 --consent --observe-ble
```

Activar Bluetooth. La opción BLE observa exclusivamente el UUID anunciado
para el rol periférico del titular; no conecta ni transmite solicitudes.
Un resultado negativo no implica que el teléfono sea incompatible: puede
estar usando otro rol, no anunciarse todavía o tener problemas de permisos.
El informe no expone UUID ni datos del titular. No compartir el QR.

## Camino a una lectura real

1. Confirmar el control oficial Windows instalado y activado; el TSE
   anuncia operación offline, pero el operador reportó un fallo local.
   Alternar conectividad del titular y del verificador por separado, con
   Bluetooth activo, registrar éxito, autorización y duración sin datos.
2. Obtener del TSE la interfaz de integración permitida, perfil (docType,
   namespaces, elementos), requisitos de ReaderAuth y condiciones de uso.
   No asumir que existe API local ni que licencia del verificador equivale
   a permiso de integración.
3. Implementar adaptador de proveedor en esta carpeta. Mantener captura de
   consentimientos, timeouts y error de divulgación; no simular autorización.
4. Integrar atributos autorizados en un contrato normalizado: nombre,
   apellidos, identificación, nacimiento, vencimiento, mayoría de edad.
   No inferir edad si el proveedor devuelve solo el indicador.
5. Completar validación criptográfica de emisor y dispositivo, integridad,
   sesión, vigencia y confianza antes de habilitar escritura en producción.

## Referencias técnicas

- TSE, comunicado 2 diciembre 2026: https://tse.go.cr/comunicado1234.html
- TSE, IDC: https://www.tse.go.cr/idc/
- Multipaz: https://github.com/openwallet-foundation/multipaz
- Proximity Identity Reader: https://github.com/openwallet-foundation/multipaz-identity-reader

Multipaz es una alternativa de referencia, pero su app de proximidad
documenta Android/iOS, no un lector Windows ya soportado. No se ha
integrado Multipaz ni SDK propietario en esta entrega. No exportar claves
de aplicaciones oficiales ni reutilizar credenciales no destinadas a DMS.

## Pruebas

50 casos: 7 de demo, 7 de forma QR, 6 de GATT simulado, 10 de sesión cifrada 10 de transporte simulado y 4 de referencia independiente y 6 del lector de pruebas externo. Si faltan cbor2 o cryptography, las pruebas dependientes se omiten, no se cuentan como aprobadas. BLE/COM e interfaz
gráfica requieren prueba física Windows. No fusionar automáticamente.


## Segunda etapa — descubrimiento GATT

Resultado del operador: 14 pruebas aprobadas y anuncio BLE dirigido observado
con COM5. Nueva prueba opcional con un QR nuevo y consentimiento del titular:

```cmd
python app.py --port COM5 --consent --inspect-gatt
```

Comprueba servicio y propiedades obligatorias de State, Client2Server y
Server2Client para el rol periférico del titular. Cierra la conexión al
terminar; no lee ni escribe valores, no inicia intercambio de documentos.
No revela identificadores del teléfono ni del servicio. No es autenticación
de identidad. El perfil de divulgación y la autorización oficial siguen
pendientes. Si falla, no reintentar automáticamente.

Se añaden 6 pruebas simuladas (20 en total). El operador confirmó 20 pruebas aprobadas (0.101 s), GATT completo y desconexión correcta.


## Tercera etapa — núcleo de sesión

Implementación independiente de ECDH P-256, HKDF-SHA-256 y AES-256-GCM
con claves y nonces separados por dirección. Conserva los bytes de engagement
y construye el transcript QR. Cada objeto de laboratorio permite un solo
mensaje por dirección; ante un intento de descifrado inválido se consume
la recepción y se debe crear una sesión nueva.

Referencia conceptual: ISO/IEC 18013-5:2021, cláusula 9.1.1 y 9.1.5.
La simulación prueba dos extremos locales, no constituye certificación
de conformidad ni un vector independiente de interoperabilidad ISO.

Instalar la nueva dependencia y ejecutar:

```cmd
python -m pip install -r requirements-hardware.txt
python -m unittest -v test_lab
python app.py --crypto-demo
python app.py --crypto-denied-demo
```

El operador confirmó 30 pruebas aprobadas (0.089 s), intercambio sintético y preflight de QR real. El simulador
no usa BLE, no solicita información real y no almacena datos. La negativa
simulada autentica el transporte pero no divulga campos.

Opcional, con titular presente y consentimiento: escanear un QR nuevo para
validar su clave pública efímera y derivar claves locales.

```cmd
python app.py --port COM5 --consent --session-preflight
```

No conecta al teléfono ni transmite solicitudes. No reutilizar la misma
sesión para una nueva lectura. La divulgación real, ReaderAuth, el perfil
oficial y la verificación de identidad siguen pendientes.


## Cuarta etapa — transporte fragmentado

Se añade fragment_transport.py con el indicador de continuación/final
de ISO 18013-5, límites de longitud, ensamblado de una sola vez y plazo
global de recepción. El intercambio cifrado utiliza colas en memoria,
sin radio BLE ni solicitudes a credenciales reales. El tamaño de prueba
es 20 bytes por fragmento, no una medición de MTU del dispositivo.

```cmd
python -m unittest -v test_lab
python app.py --transport-demo
python app.py --transport-denied-demo
```

El operador confirmó 40 pruebas aprobadas (0.093 s), intercambio fragmentado y denegación simulada.
No es una prueba de intercambio BLE físico ni de consentimiento real.
La integración de la transmisión física y el perfil autorizado del TSE
siguen pendientes. No se repite la solicitud real previamente no divulgada.
Referencia de fragmentación: ISO/IEC 18013-5:2021, sección 8.3.3.1.1.


## Quinta etapa — comparación independiente

El anexo D.5.1 de ISO/IEC 18013-5:2021 (pp. 127 y 129 impresas)
publica un ejemplo criptográfico. El fixture local contiene solo valores
de prueba públicos. Se comparan el secreto ECDH y SKReader/SKDevice
con sus valores esperados publicados, en ambos roles. El transcript
de ese ejemplo corresponde a NFC, no QR; se valida la derivación común.
La prueba QR adicional valida únicamente la forma CBOR con bytes ficticios.

```cmd
python -m unittest -v test_lab
python app.py --reference-check
```

44 casos esperados. El vector publicado se comprobó también con un cálculo
independiente HMAC-SHA-256, pero las 4 nuevas pruebas integradas requieren
ejecución. Este resultado no prueba interoperabilidad física ni autorización
del titular. No se envían nuevas solicitudes reales sin conocer el perfil
y las condiciones de divulgación. Próximo hito significativo: un segundo
proveedor de pruebas con credenciales ficticias y consentimiento real,
o la interfaz oficialmente autorizada para IDC.


## Sexta etapa — interoperabilidad con Multipaz TestApp

El operador confirmó 44 pruebas aprobadas (0.095 s), y todos los indicadores
del vector ISO D.5.1 fueron verdaderos.

Este módulo independiente, multipaz_probe.py, permite un intercambio BLE
físico con una credencial mDL ficticia de Multipaz TestApp. No se utiliza
con IDC real. Solicita únicamente issuing_country, sin retención; no
muestra su valor ni ninguna otra información del documento, y no acredita
identidad. El operador debe confirmar que la credencial es de prueba y
autorizar la divulgación en el teléfono; la confirmación CLI no demuestra
consentimiento del titular. Si no aparece o se rechaza, cancelar y no
repetir automáticamente. El informe distingue sesión cifrada de recepción
del atributo. No se suplantan lectores ni certificados.

Preparación en Android:
- Descargar Multipaz TestApp (no Wallet) desde https://apps.multipaz.org/.
- Permitir Bluetooth/dispositivos cercanos. En Document Store, crear
  documentos de prueba en Platform Secure Area; usar la mDL de prueba.
- En Settings, ISO mdoc Transports (QR and NFC Static Handover), seleccionar
  Peripheral server mode y desactivar Central client mode y L2CAP si aparece.
- Abrir ISO mdoc Proximity Sharing y generar el QR de presentación.
  Los nombres de opciones pueden variar por versión.

Referencias: https://developer.multipaz.org/contributing/testing/ y
https://github.com/openwallet-foundation/multipaz/issues/1819.

Cerrar la app IDC oficial y el lector principal. Desde idc_next:
```cmd
python -m unittest -v test_lab
python multipaz_probe.py --port COM5 --test-wallet --consent
```

Usar solo el QR de Multipaz y autorizar únicamente el país emisor. El
resultado esperado es test_attribute_observed_not_verified. Si devuelve
test_attribute_not_disclosed, holder_ended o probe_timeout, registrar
el resultado; no inferir el motivo ni insistir. No usar una IDC real con
este módulo. El límite de mensaje es 64 KiB fragmentado, 32 KiB para CBOR;
se usa capacidad conservadora de 20 bytes y espera de 45 s de respuesta.
No hay pruebas físicas con Multipaz todavía: se añaden 6 casos, incluido
un GATT simulado completo, y se esperan 50 pruebas aprobadas.
La compatibilidad con la IDC y el perfil/autorización del TSE siguen
pendientes. No fusionar a producción.
