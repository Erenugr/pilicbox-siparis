@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion

cd /d "%~dp0"
title PilicBox - EXE Olusturucu ve Bilesen Kurucu

echo ============================================================
echo   PILICBOX SIPARIS UYGULAMASI - WINDOWS DERLEME ARACI
echo ============================================================
echo.

if not exist "pilicbox_siparis.py" (
    echo [HATA] Bu klasorde "pilicbox_siparis.py" bulunamadi!
    echo Lutfen exe_olustur.bat dosyasini pilicbox_siparis.py ile ayni klasore koyun.
    pause
    exit /b 1
)

rem ------------------------------------------------------------
rem 1) Microsoft Visual C++ Redistributable x64 (2015-2022) Kontrolu
rem ------------------------------------------------------------
set "VC_OK=0"
reg query "HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" /v Installed 2>nul | find "0x1" >nul && set "VC_OK=1"
if "!VC_OK!"=="0" (
    reg query "HKLM\SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" /v Installed 2>nul | find "0x1" >nul && set "VC_OK=1"
)

if "!VC_OK!"=="0" (
    echo [UYARI] Microsoft Visual C++ Redistributable x64 ^(2015-2022^) eksik gorunuyor.
    choice /C EH /N /M "Indirilip sessizce kurulsun mu? [E=Evet / H=Hayir]: "
    if errorlevel 2 (
        echo [BILGI] VC++ Redistributable kurulumu atlandi.
    ) else (
        call :CHECK_INTERNET
        if "!INET_OK!"=="0" (
            echo [HATA] Internet baglantisi bulunamadi.
            echo Eksik VC++ Redistributable x64 indirilemedi. Internete baglanip tekrar deneyin
            echo veya Microsoft sitesinden vc_redist.x64.exe indirip kurun.
        ) else (
            where winget >nul 2>nul
            if not errorlevel 1 (
                echo [BILGI] winget ile VC++ Redistributable x64 kuruluyor...
                winget install --id Microsoft.VCRedist.2015+.x64 --silent --accept-package-agreements --accept-source-agreements
            )
            set "VC_OK=0"
            reg query "HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" /v Installed 2>nul | find "0x1" >nul && set "VC_OK=1"
            if "!VC_OK!"=="0" (
                echo [BILGI] Resmi Microsoft indiricisi ile vc_redist.x64.exe indiriliyor...
                powershell -NoProfile -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile (Join-Path $env:TEMP 'vc_redist.x64.exe') -UseBasicParsing; exit 0 } catch { exit 1 }"
                if not errorlevel 1 (
                    echo [BILGI] vc_redist.x64.exe sessizce kuruluyor...
                    start /wait "" "%TEMP%\vc_redist.x64.exe" /install /quiet /norestart
                    del /q "%TEMP%\vc_redist.x64.exe" >nul 2>nul
                ) else (
                    echo [UYARI] VC++ Redistributable indirilemedi. Derleme devam ediyor...
                )
            )
        )
    )
    echo.
) else (
    echo [TAMAM] Microsoft Visual C++ Redistributable x64 zaten kurulu.
)

rem ------------------------------------------------------------
rem 2) Gercek Python 3 Kontrolu (WindowsApps sahte kisayolunu ayir)
rem ------------------------------------------------------------
set "PYTHON_EXE="
call :FIND_PYTHON

if not defined PYTHON_EXE (
    echo.
    echo [UYARI] Sistemde gecerli bir Python 3 ortami bulunamadi.
    choice /C EH /N /M "Python 3.12 otomatik indirilip PATH'e eklenerek kurulsun mu? [E=Evet / H=Hayir]: "
    if errorlevel 2 (
        echo [HATA] Python 3 olmadan .exe olusturulamaz. Islem iptal edildi.
        pause
        exit /b 1
    )

    call :CHECK_INTERNET
    if "!INET_OK!"=="0" (
        echo [HATA] Internet baglantisi bulunamadi!
        echo Python 3 indirilemiyor. Lutfen internete baglanin veya Python 3.12'yi
        echo cevrimdisi kurup "Add Python to PATH" secenegini isaretleyin.
        pause
        exit /b 1
    )

    where winget >nul 2>nul
    if not errorlevel 1 (
        echo [BILGI] winget ile Python 3.12 kuruluyor...
        winget install --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements --override "/quiet InstallAllUsers=0 PrependPath=1 Include_tcltk=1 Include_pip=1"
        call :FIND_PYTHON
    )

    if not defined PYTHON_EXE (
        echo [BILGI] Resmi python.org uzerinden Python 3.12.8 indiriliyor...
        powershell -NoProfile -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe' -OutFile (Join-Path $env:TEMP 'python-3.12.8-amd64.exe') -UseBasicParsing; exit 0 } catch { exit 1 }"
        if errorlevel 1 (
            echo [HATA] Python kurucusu indirilemedi. Internet baglantinizi kontrol edin.
            pause
            exit /b 1
        )
        echo [BILGI] Python 3.12.8 sessizce kuruluyor ^(PATH ve Tkinter dahil^)...
        start /wait "" "%TEMP%\python-3.12.8-amd64.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_tcltk=1 Include_pip=1
        del /q "%TEMP%\python-3.12.8-amd64.exe" >nul 2>nul
        call :FIND_PYTHON
    )

    if not defined PYTHON_EXE (
        echo [HATA] Python kurulumu tamamlandi ancak calistirilabilir python.exe bulunamadi.
        echo Lutfen yeni bir Komut Istemi acip exe_olustur.bat dosyasini tekrar calistirin.
        pause
        exit /b 1
    )
)

echo [TAMAM] Kullanilacak Python: !PYTHON_EXE!
"!PYTHON_EXE!" -c "import tkinter" >nul 2>nul
if errorlevel 1 (
    echo [HATA] Secilen Python kurulumunda Tkinter ^(arayuz kutuphanesi^) eksik!
    echo Lutfen Python kurucusunu calistirip "tcl/tk and IDLE" secenegini etkinlestirin.
    pause
    exit /b 1
)

rem ------------------------------------------------------------
rem 3) PyInstaller ve pywin32 (win32print) Kontrolu / Kurulumu
rem ------------------------------------------------------------
set "NEED_PIP=0"
"!PYTHON_EXE!" -c "import PyInstaller" >nul 2>nul || set "NEED_PIP=1"
"!PYTHON_EXE!" -c "import win32print" >nul 2>nul || set "NEED_PIP=1"

if "!NEED_PIP!"=="1" (
    echo.
    echo [BILGI] Eksik Python paketleri ^(pyinstaller / pywin32^) tespit edildi.
    choice /C EH /N /M "Eksik Python paketleri simdi internetten yuklensin mi? [E=Evet / H=Hayir]: "
    if errorlevel 2 (
        echo [HATA] PyInstaller ve pywin32 olmadan Windows .exe derlenemez.
        pause
        exit /b 1
    )
    call :CHECK_INTERNET
    if "!INET_OK!"=="0" (
        echo [HATA] Internet baglantisi bulunamadi!
        echo PyInstaller ve pywin32 paketleri indirilemedi. Internete baglanip tekrar deneyin.
        pause
        exit /b 1
    )
    echo [BILGI] pip, pyinstaller ve pywin32 yukleniyor...
    "!PYTHON_EXE!" -m pip install --upgrade pip pyinstaller pywin32
    if errorlevel 1 (
        echo [HATA] Paket yukleme sirasinda hata olustu.
        pause
        exit /b 1
    )
) else (
    echo [TAMAM] PyInstaller ve pywin32 ^(win32print^) zaten kurulu.
)

rem ------------------------------------------------------------
rem 4) PyInstaller ile Tek Dosya (.exe) Derleme
rem ------------------------------------------------------------
echo.
echo [BILGI] PilicBox_Siparis.exe derleniyor (--onefile --windowed)...
"!PYTHON_EXE!" -m PyInstaller --noconfirm --clean --onefile --windowed --name "PilicBox_Siparis" --hidden-import=win32print --hidden-import=pywintypes --hidden-import=win32api "pilicbox_siparis.py"
if errorlevel 1 (
    echo [HATA] PyInstaller derlemesi basarisiz oldu!
    pause
    exit /b 1
)

if exist "dist\PilicBox_Siparis.exe" (
    copy /Y "dist\PilicBox_Siparis.exe" "PilicBox_Siparis.exe" >nul
    echo.
    echo [BASARILI] PilicBox_Siparis.exe olusturuldu!
    echo Konum 1: %CD%\dist\PilicBox_Siparis.exe
    echo Konum 2: %CD%\PilicBox_Siparis.exe
) else (
    echo [HATA] dist\PilicBox_Siparis.exe bulunamadi!
    pause
    exit /b 1
)

rem ------------------------------------------------------------
rem 5) Istege Bagli: Inno Setup 6 ile PilicBox_Kurulum.exe Uretimi
rem ------------------------------------------------------------
set "ISCC_EXE="
where iscc >nul 2>nul && for /f "delims=" %%I in ('where iscc') do if not defined ISCC_EXE set "ISCC_EXE=%%I"
if not defined ISCC_EXE if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC_EXE if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC_EXE if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"

set "CAN_INNO=0"
if defined ISCC_EXE if exist "pilicbox_setup.iss" set "CAN_INNO=1"
if "!CAN_INNO!"=="1" (
    echo.
    echo [BILGI] Inno Setup 6 bulundu: !ISCC_EXE!
    choice /C EH /N /M "PilicBox_Kurulum.exe (Setup paketi) da olusturulsun mu? [E=Evet / H=Hayir]: "
    if not errorlevel 2 (
        echo [BILGI] PilicBox_Kurulum.exe derleniyor...
        "!ISCC_EXE!" "pilicbox_setup.iss"
        if errorlevel 1 (
            echo [UYARI] Inno Setup derlemesi basarisiz oldu.
        ) else (
            echo [BASARILI] PilicBox_Kurulum.exe hazir: %CD%\installer\PilicBox_Kurulum.exe
        )
    )
) else (
    echo.
    echo [BILGI] Tek dosya EXE kullanima hazir. Kurulum paketi ^(PilicBox_Kurulum.exe^)
    echo         olusturmak isterseniz Inno Setup 6 kurup pilicbox_setup.iss dosyasini derleyin.
)

echo.
echo [NOT] Kurulum ve derleme bittikten sonra PilicBox_Siparis.exe tamamen INTERNETSIZ calisir.
pause
exit /b 0

rem ============================================================
rem Yardimci Alt Yordamlar
rem ============================================================

:CHECK_INTERNET
set "INET_OK=0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ok=$false; foreach($h in 'aka.ms','pypi.org'){ try{ $c=New-Object Net.Sockets.TcpClient; $ar=$c.BeginConnect($h,443,$null,$null); if($ar.AsyncWaitHandle.WaitOne(3000,$false) -and $c.Connected){ $ok=$true; $c.Close(); break }; $c.Close() }catch{} }; if($ok){exit 0}else{exit 1}" >nul 2>nul
if not errorlevel 1 set "INET_OK=1"
exit /b 0

:FIND_PYTHON
set "PYTHON_EXE="
for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do (
    if not defined PYTHON_EXE (
        "%%P" -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>nul && set "PYTHON_EXE=%%P"
    )
)
if defined PYTHON_EXE exit /b 0

for /f "delims=" %%P in ('python -c "import sys; print(sys.executable)" 2^>nul') do (
    if not defined PYTHON_EXE (
        echo "%%P" | find /I "WindowsApps" >nul
        if errorlevel 1 (
            "%%P" -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>nul && set "PYTHON_EXE=%%P"
        )
    )
)
if defined PYTHON_EXE exit /b 0

for %%D in (
    "%LocalAppData%\Programs\Python\Python313\python.exe"
    "%LocalAppData%\Programs\Python\Python312\python.exe"
    "%LocalAppData%\Programs\Python\Python311\python.exe"
    "%LocalAppData%\Programs\Python\Python310\python.exe"
    "%ProgramFiles%\Python313\python.exe"
    "%ProgramFiles%\Python312\python.exe"
    "%ProgramFiles%\Python311\python.exe"
    "%ProgramFiles%\Python310\python.exe"
) do (
    if not defined PYTHON_EXE if exist "%%~D" (
        "%%~D" -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>nul && set "PYTHON_EXE=%%~D"
    )
)
exit /b 0
