; The installer. build.py runs it and gives it Name, Version, Source, Icon, Logo and Compression.

[Setup]
AppId={{7C0B2C4E-5C0B-4B86-9B57-5D0F6E1B7A31}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
VersionInfoVersion={#Version}
DefaultDirName={autopf}\{#Name}
; For this person only. Windows never asks for an administrator.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
DisableDirPage=yes
DisableProgramGroupPage=yes
ShowLanguageDialog=auto
; The program holds this name while it is open. Setup and the uninstaller ask to close it, and
; never close it themselves: it could be burning.
AppMutex={#Name}
CloseApplications=no
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\{#Name}.exe
UninstallDisplayName={#Name}
WizardStyle=modern
WizardSmallImageFile={#Logo}\png\icono-512.png
Compression={#Compression}
SolidCompression=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
en.Burning=A CD is still being burned. Wait until the burner opens its tray, then try again.
es.Burning=Todavía se está grabando un CD. Esperá a que la grabadora abra la bandeja y probá de nuevo.
en.Records=Do you also want to delete the records of your burns? They only help to find out why a burn went wrong. Your music is not touched.
es.Records=¿Querés borrar también los registros de tus grabaciones? Solo sirven para saber por qué falló una grabación. Tu música no se toca.

[InstallDelete]
; What an older version had and this one does not.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\licences"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Name}"; Filename: "{app}\{#Name}.exe"; AppUserModelID: "{#Name}"

[Run]
Filename: "{app}\{#Name}.exe"; Description: "{cm:LaunchProgram,{#Name}}"; Flags: nowait postinstall skipifsilent

[Code]
{ cdrdao finishes a disc by itself even if the window is gone. Windows does not let anybody write
  in a program that is running. }
function Burning(): Boolean;
var
  Writer: String;
  Open: TFileStream;
begin
  Result := False;
  Writer := ExpandConstant('{app}\tools\cdrdao\cdrdao.exe');
  if FileExists(Writer) then
    try
      Open := TFileStream.Create(Writer, fmOpenReadWrite or fmShareDenyNone);
      Open.Free;
    except
      Result := True;
    end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if Burning() then
    Result := CustomMessage('Burning')
  else
    Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  Result := not Burning();
  if not Result then
    SuppressibleMsgBox(CustomMessage('Burning'), mbError, MB_OK, IDOK);
end;

{ The records are kept unless the person says otherwise. /RECORDS=delete says it without a question. }
procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Home: String;
  Remove: Boolean;
begin
  Home := GetEnv('LOCALAPPDATA') + '\{#Name}';
  if (Step <> usPostUninstall) or not DirExists(Home + '\records') then
    Exit;
  if ExpandConstant('{param:RECORDS|ask}') = 'delete' then
    Remove := True
  else
    Remove := SuppressibleMsgBox(CustomMessage('Records'), mbConfirmation,
      MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
  if Remove then
  begin
    DelTree(Home + '\records', True, True, True);
    RemoveDir(Home);
  end;
end;
