@echo off
rem GitHub sunucusunun açamadığı firma sitelerini (ör. Promaster, TÜVTÜRK, Eşarj) bu bilgisayardan okur,
rem fiyatları depoya gönderir ve güncellemeyi hemen başlatır. Kendi çalışma klasörüne dokunmaz:
rem ayrı bir kopyada (toplayici\yerel\pc-kopya) çalışır. Sessiz çalıştırmak için: PC-Fiyat-Gonder.bat /sessiz
chcp 65001 >nul
setlocal
set "GIT=C:\Program Files\Git\cmd\git.exe"
set "GH=C:\Program Files\GitHub CLI\gh.exe"
set "PATH=C:\Program Files\GitHub CLI;%PATH%"
set "DEPO=halilbayhann/batman-sarj"
set "KLON=%~dp0toplayici\yerel\pc-kopya"

if not exist "%KLON%\.git" (
  echo Depo kopyası hazırlanıyor...
  "%GIT%" -c credential.helper= -c "credential.helper=!gh auth git-credential" clone -q https://github.com/%DEPO%.git "%KLON%" || goto hata
)
echo GitHub'daki son durum alınıyor...
"%GIT%" -C "%KLON%" -c credential.helper= -c "credential.helper=!gh auth git-credential" pull -q --rebase origin main || goto hata

python -X utf8 "%KLON%\toplayici\topla.py" --pc || goto hata

"%GIT%" -C "%KLON%" add toplayici/durum/pc_fiyat.json 2>nul
"%GIT%" -C "%KLON%" diff --cached --quiet && (echo Gönderilecek yeni fiyat yok. & goto son)
"%GIT%" -C "%KLON%" -c user.name=halilbayhann -c user.email=283848450+halilbayhann@users.noreply.github.com commit -q -m "Bilgisayardan okunan fiyatlar" || goto hata
"%GIT%" -C "%KLON%" -c credential.helper= -c "credential.helper=!gh auth git-credential" push -q origin HEAD:main || goto hata
"%GH%" workflow run guncelle.yml -R %DEPO% --ref main >nul && echo Gönderildi; uygulama 2-3 dakika içinde güncellenir.
goto son

:hata
echo.
echo HATA: yukarıdaki iletiye bakın. (İnternet var mı? GitHub girişi duruyor mu: "%GH%" auth status)
endlocal
if /i not "%~1"=="/sessiz" pause
exit /b 1

:son
endlocal
if /i not "%~1"=="/sessiz" pause
exit /b 0
