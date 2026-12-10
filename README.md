# Artículos Militares El John

Aplicación de escritorio para administrar el inventario y las ventas de una tienda de artículos militares. Se ejecuta en Windows, abre el sistema en el navegador local y guarda los datos en una base SQLite en el perfil del usuario.

## Funciones

- Catálogo de artículos con código de barras, nombre, existencias y precio.
- Registro y edición individual o masiva de productos y precios; alta rápida de variantes por talla.
- Punto de venta con búsqueda/escaneo de códigos, control de existencias y tickets.
- Registro de ventas facturadas y no facturadas, método de pago e IVA del 16 % para ventas marcadas para factura.
- Cancelación de una venta reciente, además de flujo e historial de cambios y devoluciones.
- Resumen semanal de ventas, facturación y métodos de pago.
- Generación de códigos de barras para impresión y soporte de impresora de tickets.
- Respaldo periódico de la base de datos.

## Requisitos

- Windows.
- Para ejecutar el instalador: no se requiere instalar Python.
- Para ejecutar o compilar desde el código: Python 3 para Windows y las dependencias descritas en el [manual de instalación](docs/manual-instalacion.md).
- Para generar el instalador de Windows: PyInstaller e Inno Setup 6.

## Inicio rápido

Si recibiste el instalador, ejecútalo y sigue las indicaciones. Para iniciar la aplicación desde el código fuente, abre PowerShell en la carpeta del proyecto y ejecuta:

```powershell
python -m pip install Flask pywin32
python app.py
```

La aplicación abre el navegador en `http://127.0.0.1:8080`. Para compilarla, consulta el [manual de instalación y compilación](docs/manual-instalacion.md).

## Manuales

- [Manual de usuario](docs/manual-usuario.md): inventario, ventas, cambios, reportes y resolución de problemas.
- [Instalación y compilación](docs/manual-instalacion.md): requisitos, ejecución, creación del ejecutable e instalador.
- [Mantenimiento y respaldo](docs/manual-mantenimiento.md): ubicación de datos, copias de seguridad y restauración.
- [Publicación en GitHub](docs/publicacion-github.md): preparación del repositorio y comandos para subir el proyecto.

## Datos y seguridad

Los datos de la aplicación se guardan en `%LOCALAPPDATA%\ArticulosMilitaresElJohn`; no se guardan en el repositorio. Antes de actualizar, reinstalar o cambiar de equipo, sigue el [manual de mantenimiento](docs/manual-mantenimiento.md).

La aplicación inicia un servidor Flask en el puerto `8080` y escucha en todas las interfaces de red. No incluye inicio de sesión ni autenticación: úsala solo en un equipo o red de confianza, no la expongas a Internet y limita el acceso mediante el Firewall de Windows.

## Estado del proyecto

El proyecto incluye los archivos fuente, recursos, especificación de PyInstaller y configuración de Inno Setup. Los directorios de compilación y el instalador generado se excluyen del control de versiones; publica el instalador como archivo adjunto de una versión de GitHub. No se incluye una licencia de código: define y agrega una antes de distribuir el proyecto si corresponde.
