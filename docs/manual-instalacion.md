# Manual de instalación y compilación

## 1. Instalación para usuarios

El instalador para Windows se genera en `Output\ArticulosMilitaresElJohn_Setup.exe`.

1. Ejecuta el instalador y confirma el aviso de Windows si aparece.
2. Completa el asistente. Puedes solicitar un acceso directo en el escritorio o el inicio automático con Windows.
3. Al finalizar, inicia **Artículos Militares El John** desde el acceso directo.
4. Se abrirá el navegador en `http://127.0.0.1:8080`.

El instalador se ejecuta con permisos del usuario y coloca la aplicación en `%LOCALAPPDATA%\Programs\Articulos Militares El John`. La base de datos se conserva por separado en `%LOCALAPPDATA%\ArticulosMilitaresElJohn`; desinstalar o reinstalar la aplicación no debe confundirse con un respaldo de esos datos.

Si el instalador no está disponible en una descarga de GitHub, revisa los archivos adjuntos de **Releases**. Las carpetas de compilación y los instaladores no se guardan en el repositorio fuente.

## 2. Ejecutar desde el código fuente

Requisitos: Windows, Python 3 para Windows y conexión a Internet para instalar las dependencias. En PowerShell, desde la raíz del proyecto:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install Flask pywin32
python app.py
```

Si PowerShell impide activar el entorno virtual, puedes instalar los paquetes con el intérprete del entorno sin activarlo:

```powershell
.\.venv\Scripts\python.exe -m pip install Flask pywin32
.\.venv\Scripts\python.exe app.py
```

La aplicación abrirá el navegador automáticamente en `http://127.0.0.1:8080`. El puerto está definido en el código. Para detenerla, usa **Cerrar Sistema** en la interfaz.

## 3. Crear la aplicación ejecutable

Instala PyInstaller en el entorno virtual:

```powershell
python -m pip install PyInstaller
```

Desde la raíz del proyecto, ejecuta:

```powershell
.\build.bat
```

El script compila `app.py` con los recursos de `templates` y `static`. PyInstaller genera la aplicación en `dist\Articulos Militares El John\` y archivos intermedios en `build\`.

## 4. Crear el instalador de Windows

1. Instala **Inno Setup 6** en Windows.
2. Asegúrate de haber generado la carpeta `dist\Articulos Militares El John\` con `build.bat`.
3. Abre `installer.iss` con Inno Setup Compiler y compílalo, o ejecuta desde PowerShell:

   ```powershell
   & "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" installer.iss
   ```

4. El instalador resultante se escribe en `Output\ArticulosMilitaresElJohn_Setup.exe`.

Si `ISCC.exe` está instalado en otra ubicación, ajusta la ruta al compilador. `installer.iss` define actualmente la versión `4.0.0`; actualízala cuando prepares una nueva versión.

## 5. Revisión antes de distribuir

- Prueba el instalador en un equipo Windows distinto del equipo de compilación.
- Comprueba inicio, creación de datos, ventas, cambios, impresión y cierre.
- Verifica que la impresora esté instalada con el nombre esperado o que la alternativa de simulación sea adecuada.
- Conserva una copia de seguridad antes de reemplazar una instalación con datos reales.
- No publiques la base de datos de una tienda ni la expongas junto con el código.
- Adjunta el instalador compilado a una **Release** de GitHub; mantén los ejecutables generados fuera del repositorio.
