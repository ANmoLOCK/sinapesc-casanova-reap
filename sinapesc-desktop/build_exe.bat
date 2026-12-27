@echo off
REM ============================================================
REM  Gera SinapescREAP.exe para instalar/usar no notebook Windows
REM  Requisitos: Python 3.10+ instalado e no PATH
REM ============================================================
cd /d "%~dp0"

echo [1/3] Instalando dependencias...
python -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo [2/3] Gerando executavel com PyInstaller...
python -m PyInstaller --noconfirm build_exe.spec
if errorlevel 1 goto :error

echo [3/3] Montando pasta release...
if not exist release mkdir release
xcopy /E /I /Y dist\SinapescREAP release
copy /Y config.example.json release\
copy /Y COMO_INTEGRAR_API.md release\
copy /Y README.md release\
echo Pronto!
echo.
echo Arquivo gerado:
echo   dist\SinapescREAP\
echo   release\  (pasta pronta para zipar e distribuir)
echo.
echo Copie a pasta release INTEIRA para o notebook. Na primeira vez,
echo abra Configuracoes e importe o JSON da Conta de Servico Google.
echo.
pause
exit /b 0

:error
echo.
echo Falha na geracao do exe. Verifique se o Python esta instalado.
pause
exit /b 1
