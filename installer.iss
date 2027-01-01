#include "version.iss"
[Setup]
UninstallDisplayName=SMAZ
SetupIconFile=smaz.ico
UninstallDisplayIcon={app}\smaz.ico
AppName=SMAZ
AppVersion={#AppVersion}
AppPublisher=Alexei Svetlov
; папка без русских букв и с правом записи, чтобы работало обновление
DefaultDirName={sd}\SMAZ
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=SMAZSetup
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Files]
Source: "dist\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userdesktop}\SMAZ"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\raw_sorter_app.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\smaz.ico"; AppUserModelID: "Svetlov.SMAZ"
Name: "{userprograms}\SMAZ"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\raw_sorter_app.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\smaz.ico"; AppUserModelID: "Svetlov.SMAZ"

[Run]
Filename: "{app}\vc_redist.x64.exe"; Parameters: "/install /quiet /norestart"; StatusMsg: "Устанавливаю компоненты Windows..."; Flags: shellexec waituntilterminated
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\raw_sorter_app.pyw"""; Description: "Запустить программу"; Flags: postinstall nowait skipifsilent
