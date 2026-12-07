# TahtaPDF v1.3.lnk: pythonw.exe ile main.py'yi konsol penceresi ACMADAN baslatir (simge: assets\tahtapdf.ico)
# Kullanim: powershell -ExecutionPolicy Bypass -File packaging\make_shortcut.ps1
$root = Split-Path -Parent $PSScriptRoot
$py = "$env:LOCALAPPDATA\Programs\Python\Python311\pythonw.exe"
if (-not (Test-Path $py) -and (Get-Command py -ErrorAction SilentlyContinue)) {
    $py = (& py -3.11 -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))").Trim()
}
if (-not (Test-Path $py)) { throw "pythonw.exe bulunamadi: $py" }
$ws = New-Object -ComObject WScript.Shell
$lnkPath = Join-Path $root "TahtaPDF v1.3.lnk"
$lnk = $ws.CreateShortcut($lnkPath)
$lnk.TargetPath = $py
$lnk.Arguments = '"' + (Join-Path $root "main.py") + '"'
$lnk.WorkingDirectory = $root
$lnk.IconLocation = (Join-Path $root "assets\tahtapdf.ico") + ",0"
$lnk.WindowStyle = 1
$lnk.Description = "TahtaPDF v1.3 - Etkilesimli tahta PDF araci"
$lnk.Save()
Write-Output ("Olusturuldu: " + $lnkPath + " -> " + $py)
