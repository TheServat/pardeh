; Installer hooks (bundle.windows.nsis.installerHooks). Runs before Tauri copies the new files.
;
; An update or reinstall over an old install used to leave stale files (old DLLs and Python modules of the engine) that
; the new engine could load by mistake. The engine folder and the browser extension are shipped whole with every
; version, so they are removed first. Only folders inside $INSTDIR are touched: the library, settings and logs live in
; %APPDATA%\Oly, %APPDATA%\ir.oly.app and %LOCALAPPDATA%\ir.oly.app, never here.
!macro NSIS_HOOK_PREINSTALL
  ; Stop an engine that still runs from THIS install folder (Tauri's own check closes oly-desktop.exe, not the engine).
  ; The path filter leaves other pardeh-backend.exe copies (development runs) alone.
  nsExec::Exec `powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='pardeh-backend.exe'\" | Where-Object { $$_.ExecutablePath -and $$_.ExecutablePath.StartsWith('$INSTDIR\', [StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }"`
  Pop $0
  Sleep 1000 ; let Windows release the file handles
  ; Best effort: a locked file stays and is overwritten by the copy below, as before.
  RMDir /r "$INSTDIR\pardeh-backend"
  RMDir /r "$INSTDIR\extension"
!macroend
