# Don Sirup — Estudio de cobros
Aplicación web progresiva (PWA) responsive y sin dependencias de navegador. Marca **Don Sirup**, Cali, Colombia. La identidad legal y los datos comerciales se configuran en la propia app, sin presumir datos de Infiltrado. Las ideas del catálogo son referencias históricas, no productos disponibles ni precios oficiales.

## Instalar
Desde una URL HTTPS de GitHub Pages, abre en Chrome (Android) o Chrome/Edge (PC): menú → **Instalar aplicación** / Agregar a pantalla de inicio. También se puede utilizar en la web. El modo local funciona sin conexión después de la primera carga. No requiere APK ni instalador EXE.
- Crear clientes y productos, incluyendo precio real en COP.
- Configurar emisor, documento, correo, condiciones de pago, prefijo y consecutivo.
- Guardar borradores, emitir cuentas con instantáneas de emisor/cliente, descargar PDF, anular o registrar pago.
- Buscar/filtrar cartera, exportar CSV y respaldos JSON. Las cuentas anuladas conservan su número.
- El modo GitHub Pages es una demostración pública **solo con datos ficticios**. Los proyectos GitHub Pages de la misma cuenta comparten origen web: no registrar información real. El navegador guarda el estado de prueba localmente. **No hay sincronización automática, inicio de sesión ni envío automático en el alojamiento estático.** El botón Preparar correo descarga el PDF y abre el cliente de correo del dispositivo; es necesario adjuntarlo y enviarlo manualmente. El usuario es responsable de resguardar el equipo y las copias.

## Servidor privado (sincronización + correo real)
GitHub Pages no ejecuta servidores ni debe contener credenciales. El repositorio contiene un backend de referencia probado localmente (Python 3.12+ y Node.js 20+); **no está desplegado ni conectado al correo real de Alejandro**. Debe desplegarse con alojamiento privado, un proxy HTTPS y almacenamiento persistente bajo control del titular. Puede servir la misma PWA en una URL HTTPS distinta; los dos dispositivos acceden ahí.
1. Crear contraseña única mediante `python3 server.py --make-password-hash` (introducción oculta). Configurar `APP_PASSWORD_HASH`, `PUBLIC_ORIGIN`, `DATABASE_PATH` con permisos restringidos. No subir claves o datos a GitHub.
2. Configurar TLS/proxy inverso y firewall, mantener el backend en localhost detrás del proxy, respaldo diario cifrado de la base SQLite, controlar registros y actualizaciones del entorno. Restringir el acceso al dueño. El inicio utiliza cookie HttpOnly SameSite Strict, CSRF, expiración 12h, hash scrypt y limitación básica de intentos. El servidor es de una sola empresa/usuario: no ofrece roles, MFA ni recuperación de clave por correo. Para múltiples usuarios reales, implementar identidad administrada y permisos antes de lanzar.
3. En el gestor de secretos del alojamiento, configurar `SMTP_HOST`, `SMTP_PORT`, `SMTP_MODE` (starttls o ssl), `SMTP_USER`, `SMTP_PASSWORD` y `SMTP_FROM` con una cuenta **propia de Don Sirup** y autorización explícita de su dueño; nunca Ghost. No introducir credenciales en la aplicación ni en el repositorio.
4. Iniciar `python3 server.py`; en el navegador se activa el modo servidor si detecta /api/health. Las cuentas se guardan con revisión optimista de SQLite y el servidor reconstruye el PDF de datos emitidos. Cada envío exige confirmación del destinatario y marca el estado según aceptación del SMTP; eso no garantiza entrega/lectura. Ante error ambiguo, el envío se bloquea hasta conciliación del administrador. No reintenta automáticamente.
5. Probar con destinatario autorizado y datos ficticios primero; validar SPF/DKIM/DMARC, entrega y rebotes antes de usar producción. En el servidor, una restauración no puede sobrescribir/eliminar cuentas emitidas; exportaciones contienen datos privados.
6. No habilitar la producción real hasta tener el RUT actualizado, los datos comerciales, remitente, autorización de acceso, responsable de datos y plan de copias de seguridad.
Para desarrollo estático: `python3 -m http.server 8080`. Para probar el backend local: generar hash, exportar APP_PASSWORD_HASH (sin comitearlo), ejecutar `python3 server.py` y visitar localhost:8787. 

## Alcance fiscal
Una cuenta de cobro comercial no sustituye una factura electrónica de venta DIAN si existe obligación de facturar. No se emite CUFE ni se integra DIAN. Verificar RUT y responsabilidades del emisor antes de usarla para gestión real. Para facturación electrónica se necesita habilitación y software/proveedor autorizado:
- [Concepto DIAN sobre cuenta de cobro](https://normograma.dian.gov.co/dian/compilacion/docs/oficio_dian_7217_2026.htm)
- [Cómo convertirse en facturador electrónico DIAN](https://www.dian.gov.co/impuestos/factura-electronica/como-hacerlo/Paginas/ser-facturador-electronico.aspx)

## Pruebas
`npm test` y `python3 -m unittest discover -s tests -p 'test_*.py'`. Las pruebas SMTP usan un doble local; ningún correo real se envía. Los datos del test no se almacenan en el sitio.

## Base documental y pedidos
El panel Base documental registra fuentes privadas, vínculo de producto, fecha, estado de verificación, tipo, valor histórico opcional y estado de pago desconocido por defecto. No se importan documentos como cuentas emitidas ni se presume deuda. Los campos fuente, ingredientes, uso y notas son privados; solo nombre, categoría, unidad, precio y descripción pública se exponen si se marca explícitamente activo y publicado. El portal pedidos.html de Pages es una demostración sin envío y con productos ficticios. En servidor privado, las rutas /api/public/products y /api/public/orders reciben únicamente pedidos (no pagos), calculan los precios en servidor y el panel autenticado puede aceptar/rechazar o convertir en borrador. Completa el NIT/datos del cliente antes de emitir. Recarga el panel para ver nuevas solicitudes. No hay correo automático ni factura fiscal por un pedido. Para producción añade protección anti-abuso y política de tratamiento de datos del titular. Los documentos reales se importan a servidor privado; nunca subir un respaldo a GitHub.
