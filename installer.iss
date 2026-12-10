;--------------------------------------------------------
; Artículos Militares El John
; Instalador
;--------------------------------------------------------

#define MyAppName "Artículos Militares El John"
#define MyAppVersion "4.0.0"
#define MyAppPublisher "Rubén Sotelo de León"
#define MyAppExeName "Articulos Militares El John.exe"

[Setup]
AppId={{A84E2D85-4A78-4D6B-9F88-4F4F61E5B7A1}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppVerName={#MyAppName} {#MyAppVersion}

DefaultDirName={localappdata}\Programs\Articulos Militares El John
DefaultGroupName={#MyAppName}

PrivilegesRequired=lowest

OutputDir=Output
OutputBaseFilename=ArticulosMilitaresElJohn_Setup

Compression=lzma2
SolidCompression=yes

WizardStyle=modern

DisableProgramGroupPage=yes
DisableDirPage=yes

CloseApplications=yes
RestartApplications=no

UninstallDisplayIcon={app}\{#MyAppExeName}

SetupIconFile=helmet_pro.ico

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Accesos directos:"
Name: "startup"; Description: "Iniciar automáticamente con Windows"; GroupDescription: "Opciones:"

[Files]
Source: "dist\Articulos Militares El John\Articulos Militares El John.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\Articulos Militares El John\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
[Icons]
Name: "{group}\{#MyAppName}"; \
Filename: "{app}\{#MyAppExeName}"; \
WorkingDir: "{app}"; \
IconFilename: "{app}\{#MyAppExeName}"; \
IconIndex: 0

Name: "{autodesktop}\{#MyAppName}"; \
Filename: "{app}\{#MyAppExeName}"; \
WorkingDir: "{app}"; \
IconFilename: "{app}\{#MyAppExeName}"; \
IconIndex: 0; \
Tasks: desktopicon

Name: "{userstartup}\{#MyAppName}"; \
Filename: "{app}\{#MyAppExeName}"; \
WorkingDir: "{app}"; \
IconFilename: "{app}\{#MyAppExeName}"; \
IconIndex: 0; \
Tasks: startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Ejecutar {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Dirs]
Name: "{localappdata}\ArticulosMilitaresElJohn"
Name: "{localappdata}\ArticulosMilitaresElJohn\logs"
Name: "{localappdata}\ArticulosMilitaresElJohn\respaldos"