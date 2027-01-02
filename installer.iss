#include "version.iss"
[Setup]
; постоянный идентификатор: по нему новая версия ставится поверх старой. Не менять.
AppId=SMAZ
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
; если программа открыта, установщик предложит её закрыть
CloseApplications=yes
RestartApplications=no
; файлы пресетов .smazpreset открываются двойным щелчком
ChangesAssociations=yes

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Files]
Source: "dist\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userdesktop}\SMAZ"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\raw_sorter_app.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\smaz.ico"; AppUserModelID: "Svetlov.SMAZ"
Name: "{userprograms}\SMAZ"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\raw_sorter_app.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\smaz.ico"; AppUserModelID: "Svetlov.SMAZ"

[Run]
; компоненты Windows ставим только если их ещё нет (иначе каждый раз запрос прав администратора)
Filename: "{app}\vc_redist.x64.exe"; Parameters: "/install /quiet /norestart"; StatusMsg: "Устанавливаю компоненты Windows..."; Flags: shellexec waituntilterminated; Check: NeedsVCRedist
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\raw_sorter_app.pyw"""; Description: "Запустить программу"; Flags: postinstall nowait skipifsilent

[Registry]
Root: HKCU; Subkey: "Software\Classes\.smazpreset"; ValueType: string; ValueData: "SMAZ.Preset"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SMAZ.Preset"; ValueType: string; ValueData: "Пресет SMAZ"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SMAZ.Preset\DefaultIcon"; ValueType: string; ValueData: "{app}\smaz.ico"
Root: HKCU; Subkey: "Software\Classes\SMAZ.Preset\shell\open\command"; ValueType: string; ValueData: """{app}\python\pythonw.exe"" ""{app}\raw_sorter_app.pyw"" ""%1"""

[UninstallDelete]
; настройки, резервные копии обновлений, журнал ошибок и кеш создаёт сама программа
Type: filesandordirs; Name: "{app}"

[Code]
function NeedsVCRedist: Boolean;
var
  Installed: Cardinal;
begin
  Result := not (RegQueryDWordValue(HKLM, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Installed', Installed) and (Installed = 1));
end;
