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
no conecta GATT ni solicita atributos al teléfono. No valida el punto de
curva, firmas o autenticidad. No guarda QR, identificadores, nombres,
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

14 casos: 7 sin dependencias y 7 de forma QR con cbor2. Si falta cbor2,
los de QR se omiten, no se cuentan como aprobados. BLE/COM e interfaz
gráfica requieren prueba física Windows. No fusionar automáticamente.
