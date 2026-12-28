; PiliçBox Sipariş Uygulaması - Inno Setup 6 Kurulum Betiği
; Bu betik "PilicBox_Kurulum.exe" tek kurulum paketini üretir.
; Derlemeden önce "exe_olustur.bat" çalıştırılarak "PilicBox_Siparis.exe" oluşturulmalıdır.

#define MyAppName "PiliçBox Sipariş Yönetimi"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "PiliçBox"
#define MyAppExeName "PilicBox_Siparis.exe"

#if FileExists("dist\PilicBox_Siparis.exe")
  #define SourceExe "dist\PilicBox_Siparis.exe"
#elif FileExists("PilicBox_Siparis.exe")
  #define SourceExe "PilicBox_Siparis.exe"
#else
  #error "PilicBox_Siparis.exe bulunamadi! Once exe_olustur.bat calistirin."
#endif

[Setup]
AppId={{D6E92B4A-4C71-4A1E-9B6F-7B3A9210C5E4}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\PilicBox
DefaultGroupName=PiliçBox
OutputDir=installer
OutputBaseFilename=PilicBox_Kurulum
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "Masaüstüne kısayol oluştur"; GroupDescription: "Ek simgeler:"

[Dirs]
; Uygulamanın SQLite veritabanı, ayar JSON'u ve yedekler klasörüne standart kullanıcıların da yazabilmesi için
Name: "{app}"; Permissions: users-modify
Name: "{app}\yedekler"; Permissions: users-modify

[Files]
Source: "{#SourceExe}"; DestDir: "{app}"; DestName: "{#MyAppExeName}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{group}\PiliçBox Kaldır"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{tmp}\vc_redist.x64.exe"; Parameters: "/install /quiet /norestart"; StatusMsg: "Microsoft Visual C++ Redistributable x64 kuruluyor..."; Flags: waituntilterminated; Check: ShouldInstallVCRedist
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} uygulamasını başlat"; Flags: nowait postinstall skipifsilent

[Code]
var
  DownloadPage: TDownloadWizardPage;
  VCRedistDownloaded: Boolean;

function IsVCRedistX64Installed: Boolean;
var
  Installed: Cardinal;
begin
  Result := False;
  if RegQueryDWordValue(HKLM64, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Installed', Installed) then
    Result := (Installed = 1);
  if (not Result) and RegQueryDWordValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Installed', Installed) then
    Result := (Installed = 1);
end;

function ShouldInstallVCRedist: Boolean;
begin
  Result := VCRedistDownloaded and FileExists(ExpandConstant('{tmp}\vc_redist.x64.exe'));
end;

function OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  if Progress = ProgressMax then
    Log(Format('İndirme tamamlandı: %s', [FileName]));
  Result := True;
end;

procedure InitializeWizard;
begin
  VCRedistDownloaded := False;
  DownloadPage := CreateDownloadPage(
    'Eksik Sistem Bileşeni İndiriliyor',
    'Microsoft Visual C++ Redistributable x64 (2015-2022) indiriliyor, lütfen bekleyin...',
    @OnDownloadProgress
  );
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  UserChoice: Integer;
begin
  Result := True;
  if CurPageID = wpReady then
  begin
    if not IsVCRedistX64Installed then
    begin
      UserChoice := MsgBox(
        'Bu bilgisayarda Microsoft Visual C++ Redistributable x64 (2015-2022) eksik görünüyor.' + #13#10 + #13#10 +
        'Şimdi otomatik indirip sessizce kurulsun mu?' + #13#10 +
        '(Kurulum tamamlandıktan sonra PiliçBox tamamen internetsiz çalışacaktır.)',
        mbConfirmation, MB_YESNO
      );

      if UserChoice = IDYES then
      begin
        DownloadPage.Clear;
        DownloadPage.Add('https://aka.ms/vs/17/release/vc_redist.x64.exe', 'vc_redist.x64.exe', '');
        DownloadPage.Show;
        try
          try
            DownloadPage.Download;
            VCRedistDownloaded := True;
            Result := True;
          except
            VCRedistDownloaded := False;
            if MsgBox(
              'Microsoft Visual C++ Redistributable x64 indirilemedi.' + #13#10 +
              'İnternet bağlantınız yok veya indirme sunucusuna ulaşılamıyor olabilir.' + #13#10 + #13#10 +
              'Detay: ' + AddPeriod(GetExceptionMessage) + #13#10 + #13#10 +
              'Eksik bileşen olmadan kurulum yine de devam etsin mi?',
              mbError, MB_YESNO
            ) = IDYES then
              Result := True
            else
              Result := False;
          end;
        finally
          DownloadPage.Hide;
        end;
      end;
    end;
  end;
end;
