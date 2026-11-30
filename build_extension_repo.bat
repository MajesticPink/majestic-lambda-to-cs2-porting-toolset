@echo off
setlocal

set "BLENDER=%~1"
if "%BLENDER%"=="" goto usage
if not exist "%BLENDER%" goto blender_not_found

set "ROOT=%~dp0"
set "SITE=%ROOT%docs"
for /d %%D in ("%ROOT%majestic_*_to_CS2_Porting_Toolset") do set "SOURCE=%%~fD"

if not defined SOURCE goto source_not_found
if not exist "%SOURCE%\blender_manifest.toml" goto manifest_not_found
if not exist "%SITE%" mkdir "%SITE%"

"%BLENDER%" --command extension build --source-dir "%SOURCE%" --output-dir "%SITE%"
if errorlevel 1 exit /b 1

"%BLENDER%" --command extension server-generate --repo-dir "%SITE%" --html
if errorlevel 1 exit /b 1

echo Extension packages and index are ready in "%SITE%".
endlocal
exit /b 0

:usage
echo Usage: build_extension_repo.bat "C:\path\to\blender.exe"
exit /b 2

:blender_not_found
echo Blender executable not found: %BLENDER%
exit /b 2

:source_not_found
echo Add-on package folder not found.
exit /b 2

:manifest_not_found
echo Extension manifest not found in %SOURCE%.
exit /b 2
