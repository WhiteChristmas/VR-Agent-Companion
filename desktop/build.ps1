$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
New-Item -ItemType Directory -Force build/ui | Out-Null
if (!(Test-Path build/sdk/lib/net462/Microsoft.Web.WebView2.WinForms.dll)) {
    $version = '1.0.3405.78'
    Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg" -OutFile build/sdk.zip -UseBasicParsing
    if ((Get-FileHash build/sdk.zip).Hash -ne 'D035807B2AABA871E8C014759626F566E96934E6CE6F0587056EE81D5228C373') { throw 'SDK checksum mismatch' }
    Expand-Archive build/sdk.zip build/sdk -Force
}
Copy-Item build/sdk/lib/net462/*.dll build
Copy-Item build/sdk/runtimes/win-x64/native/WebView2Loader.dll build
if (!(Test-Path node_modules/.bin/esbuild.cmd)) {
    npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'npm ci failed' }
}
npm.cmd run build
if ($LASTEXITCODE) { throw 'UI build failed' }
Copy-Item index.html build/ui
foreach ($role in "whale","dragon") {
    $portrait = "../app/src/main/assets/$role-portrait.glb"
    $model = if (Test-Path $portrait) { $portrait } else { "../app/src/main/assets/$role.glb" }
    Copy-Item $model "build/ui/$role.glb"
}
& "$PSScriptRoot/build-icon.ps1"
$asset = '../app/src/main/assets/naiwa-animated.glb'
if (!(Test-Path $asset)) { $asset = '../app/src/main/assets/naiwa.glb' }
Copy-Item $asset build/ui/avatar.glb
& "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /codepage:65001 /win32icon:build/companion.ico /out:build/VRCompanion.exe /r:System.Web.Extensions.dll /r:build/Microsoft.Web.WebView2.Core.dll /r:build/Microsoft.Web.WebView2.WinForms.dll Companion.cs
if ($LASTEXITCODE) { throw 'Desktop build failed' }
# Older shortcuts referenced desktop/companion.ico, which moved into build/.
# Only migrate this build's existing shortcut, leaving custom icons alone.
$link = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'VR Agent Companion.lnk'
if (Test-Path -LiteralPath $link -PathType Leaf) {
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
    $exe = (Resolve-Path build/VRCompanion.exe).Path
    if ($shortcut.TargetPath -eq $exe -and $shortcut.IconLocation -eq "$PSScriptRoot\companion.ico,0") {
        $shortcut.IconLocation = "$exe,0"
        $shortcut.Save()
    }
}
} finally {
    Pop-Location
}
