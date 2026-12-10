# Manual de mantenimiento y respaldo

## 1. Ubicación de datos

La aplicación guarda su información en:

```text
%LOCALAPPDATA%\ArticulosMilitaresElJohn\
```

En instalaciones normales, `%LOCALAPPDATA%` apunta a una carpeta como `C:\Users\<usuario>\AppData\Local`. Puedes pegar `%LOCALAPPDATA%\ArticulosMilitaresElJohn` en la barra de direcciones del Explorador de archivos.

| Archivo o carpeta | Uso |
| --- | --- |
| `inventario.db` | Base SQLite con productos, ventas, folios, configuración y cambios/devoluciones. |
| `backups\` | Copias automáticas de la base de datos. |
| `simulador_ticket.txt` | Salida de texto de tickets cuando no se usa la impresora. |
| `simulador_resumen.txt` | Salida de texto de resúmenes cuando no se usa la impresora. |

No borres ni edites estos archivos mientras la aplicación esté abierta.

## 2. Respaldos automáticos

Al iniciar, la aplicación intenta crear una copia de `inventario.db` en `backups\`, con fecha y hora en el nombre. Si ya hay una copia de las últimas 24 horas, no crea otra. Conserva como máximo las 30 copias más recientes. En el primer inicio no existe todavía una base de datos que respaldar; por eso el primer respaldo automático se generará después, al volver a iniciar la aplicación cuando la base ya exista.

Los respaldos locales no sustituyen una copia externa: si el disco falla, también podrían perderse. Copia regularmente la carpeta `backups` a un dispositivo seguro o ubicación autorizada.

## 3. Copia manual

1. Cierra la aplicación con **Cerrar Sistema** y espera a que termine.
2. En el Explorador de archivos abre `%LOCALAPPDATA%\ArticulosMilitaresElJohn`.
3. Copia `inventario.db` y la carpeta `backups` a una ubicación segura. Si necesitas conservar las salidas de impresión, copia también los archivos `simulador_*.txt`.
4. No guardes copias con datos reales en un repositorio público, correo no autorizado o carpeta compartida sin protección.

## 4. Restaurar una copia

1. Cierra completamente la aplicación.
2. Abre `%LOCALAPPDATA%\ArticulosMilitaresElJohn`.
3. Copia el `inventario.db` actual a otro nombre para conservarlo como precaución.
4. En `backups`, elige el archivo `inventario_YYYY-MM-DD_HH-MM-SS.db` que quieras restaurar.
5. Copia ese archivo a la carpeta principal y cámbiale el nombre a `inventario.db`.
6. Inicia la aplicación y comprueba el catálogo, las existencias y los reportes.

La restauración reemplaza el estado actual por el estado de la copia elegida; las operaciones posteriores a esa copia no estarán en la base restaurada. Mantén la aplicación cerrada durante todo el proceso.

## 5. Cambio de equipo o reinstalación

Antes de desinstalar o cambiar de computadora, realiza la copia manual de `inventario.db` y `backups`. Instala la aplicación en el nuevo equipo, ejecútala una vez y ciérrala; después reemplaza la base recién creada por la copia, manteniendo el nombre `inventario.db`. Vuelve a abrir la aplicación y verifica los datos antes de operar.

## 6. Mantenimiento del proyecto

- Al publicar cambios, conserva `app.py`, `templates`, `static`, el archivo `.spec`, `build.bat` e `installer.iss`.
- `build`, `dist` y `Output` contienen artefactos generados y están excluidos por `.gitignore`.
- Si modificas la versión, actualiza `MyAppVersion` en `installer.iss`.
- Prueba el programa y verifica la restauración de una copia antes de distribuir una actualización.
- La aplicación inicia un servidor sin autenticación en el puerto 8080. No la publiques en Internet; limita el acceso a redes de confianza mediante el Firewall de Windows.
