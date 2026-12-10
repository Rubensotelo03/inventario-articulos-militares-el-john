# Publicación en GitHub

Esta guía sube el código fuente y los manuales a un repositorio GitHub. Los ejecutables compilados y las bases de datos no deben formar parte del repositorio: publica los instaladores como adjuntos de una **Release**.

## 1. Preparar GitHub

1. En GitHub, crea un repositorio nuevo con el nombre que prefieras.
2. Si el proyecto ya existe en esta carpeta, crea el repositorio **vacío**: no agregues README, licencia ni `.gitignore` desde GitHub, para evitar conflictos al enviar el primer commit.
3. Revisa la visibilidad del repositorio. Un repositorio público permite que cualquiera vea el código y los archivos que publiques.
4. Antes de distribuirlo, define la licencia apropiada. No agregues una licencia si no tienes autorización para hacerlo.

## 2. Comprobar qué se va a publicar

Abre PowerShell en la carpeta del proyecto y ejecuta:

```powershell
git status --short
```

Confirma que aparezcan el código fuente, los recursos y los manuales, y que no aparezcan `build`, `dist`, `Output`, archivos `.db`, entornos virtuales ni datos de clientes. El archivo `.gitignore` del proyecto excluye las compilaciones, la carpeta del instalador y las bases de datos locales.

## 3. Crear y subir el repositorio

Si esta carpeta todavía no es un repositorio Git, ejecuta:

```powershell
git init
git add .
git status --short
git commit -m "chore: publicar proyecto inicial"
git branch -M main
git remote add origin https://github.com/USUARIO/REPOSITORIO.git
git push -u origin main
```

Reemplaza `USUARIO` y `REPOSITORIO` por los valores reales de GitHub. Si ya configuraste un remoto, no repitas `git remote add origin`; revisa el remoto con `git remote -v` y continúa desde la etapa correspondiente. Git puede pedir autenticación mediante el navegador o un administrador de credenciales.

Para subir futuras modificaciones:

```powershell
git add .
git status --short
git commit -m "describir el cambio"
git push
```

No ejecutes `git add .` sin revisar antes `git status --short`.

## 4. Publicar el instalador como Release

1. Compila el ejecutable y el instalador siguiendo el [manual de instalación](manual-instalacion.md).
2. En GitHub, abre **Releases** y crea una nueva versión, por ejemplo `v4.0.0`.
3. Adjunta `Output\ArticulosMilitaresElJohn_Setup.exe` y escribe notas breves sobre la versión.
4. Verifica desde la página de la Release que el archivo se pueda descargar.

Los archivos de instalación se excluyen del repositorio deliberadamente para mantenerlo liviano y separar el código fuente de los binarios.
