; The installer. build.py runs it and gives it Name, Version, Source, Icon, Symbols and Compression.

; Windows knows the program by this, and it never changes. Only check.py gives another one.
#ifndef Identity
  #define Identity "7C0B2C4E-5C0B-4B86-9B57-5D0F6E1B7A31"
#endif

[Setup]
AppId={{{#Identity}}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
VersionInfoVersion={#Version}
VersionInfoProductName={#Name}
VersionInfoProductVersion={#Version}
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
; Light or dark, as Windows is.
WizardStyle=modern dynamic
WizardSmallImageFile={#Symbols}\light-*.png
WizardSmallImageFileDynamicDark={#Symbols}\dark-*.png
WizardImageFile={#Symbols}\last\light-*.png
WizardImageFileDynamicDark={#Symbols}\last\dark-*.png
Compression={#Compression}
SolidCompression=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
; Inno Setup speaks of "usted". These are the sentences that a person sees, as the program speaks.
es.WizardReady=Listo para instalar
es.ReadyLabel1=[name] se va a instalar en tu PC.
es.ReadyLabel2b=Presioná Instalar para seguir.
es.WizardPreparing=Preparando la instalación
es.PreparingDesc=Esperá mientras se prepara la instalación de [name].
es.CannotContinue=No se puede seguir. Presioná Cancelar para salir.
es.InstallingLabel=Esperá mientras se instala [name].
es.FinishedHeadingLabel=[name] ya está instalado
es.FinishedLabel=Lo encontrás en el menú Inicio.
es.FinishedLabelNoIcons=Lo encontrás en el menú Inicio.
es.ClickFinish=Presioná Finalizar para cerrar esta ventana.
es.SetupAppRunningError=%1 está abierto.%n%nCerralo y presioná Aceptar para seguir, o Cancelar para salir.
es.UninstallAppRunningError=%1 está abierto.%n%nCerralo y presioná Aceptar para seguir, o Cancelar para salir.
es.ExitSetupTitle=Salir de la instalación
es.ExitSetupMessage=La instalación no terminó. Si salís ahora, el programa no queda instalado.%n%nPodés volver a abrir el instalador cuando quieras.%n%n¿Querés salir?
es.SetupAborted=La instalación no terminó.%n%nSolucioná el problema y volvé a abrir el instalador.
es.ConfirmUninstall=¿Querés desinstalar %1?
es.WizardUninstalling=Desinstalación
es.UninstallStatusLabel=Esperá mientras se desinstala %1.
es.UninstalledAll=%1 se desinstaló de tu PC.
es.UninstalledMost=%1 se desinstaló, pero quedaron algunos archivos. Podés borrarlos a mano.

[CustomMessages]
es.LaunchProgram=Abrir %1
en.Burning=A CD is still being burned. Wait until the burner opens its tray, then try again.
es.Burning=Todavía se está grabando un CD. Esperá a que la grabadora abra la bandeja y probá de nuevo.
en.Records=Do you also want to delete the records of your burns? They only help to find out why a burn went wrong. Your music is not touched.
es.Records=¿Querés borrar también los registros de tus grabaciones? Solo sirven para saber por qué falló una grabación. Tu música no se toca.

[InstallDelete]
; What an older version had and this one does not.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\licences"
Type: filesandordirs; Name: "{app}\symbols"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; For the window of the uninstaller, which has no images of its own.
Source: "{#Symbols}\*.png"; DestDir: "{app}\symbols"; Flags: ignoreversion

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

{ The path of each file that is copied says nothing to a person. }
procedure InitializeWizard();
begin
  WizardForm.FilenameLabel.Hide();
end;

{ The same symbol as in Setup, in the same place. Without it the window keeps the icon of the program. }
procedure InitializeUninstallProgressForm();
var
  Image: TBitmapImage;
  Side: Integer;
  Symbol: String;
begin
  Image := UninstallProgressForm.WizardSmallBitmapImage;
  Side := UninstallProgressForm.MainPanel.Height;
  if IsDarkInstallMode() then
    Symbol := 'dark-'
  else
    Symbol := 'light-';
  Symbol := ExpandConstant('{app}\symbols\') + Symbol;
  if FileExists(Symbol + IntToStr(Side) + '.png') then
    Symbol := Symbol + IntToStr(Side) + '.png'
  else
    Symbol := Symbol + '{#Largest}.png';
  try
    Image.PngImage.LoadFromFile(Symbol);
    Image.Stretch := True;
    Image.SetBounds(UninstallProgressForm.MainPanel.ClientWidth - Side, 0, Side, Side);
  except
    Log('no symbol: ' + GetExceptionMessage());
  end;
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
