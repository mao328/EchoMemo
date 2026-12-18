$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    node node_modules/vite/bin/vite.js build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
    $env:PYTHONPATH = "$PSScriptRoot\.deps"
    python -m PyInstaller --noconfirm --onefile --windowed --name EchoMemo --add-data "viewer.html;." --add-data "dist;dist" --collect-data webview --add-data ".deps/webview/lib;webview/lib" --add-data ".deps/pythonnet/runtime;pythonnet/runtime" --add-data ".deps/clr_loader/ffi;clr_loader/ffi" --hidden-import webview.platforms.edgechromium --hidden-import webview.platforms.winforms --hidden-import clr --hidden-import _cffi_backend --exclude-module PyQt5 --exclude-module PySide6 --distpath build/release --workpath build --specpath . app.py
    if ($LASTEXITCODE -ne 0) { throw "Packaging failed" }
    $release = Join-Path $PSScriptRoot 'build\release\EchoMemo.exe'
    $root = Split-Path -Parent $PSScriptRoot
    $target = Join-Path $root 'EchoMemo.exe'
    if ((Get-Item -LiteralPath $release).Length -lt 1) { throw 'Empty executable' }
    if (Test-Path -LiteralPath $target) {
        [System.IO.File]::Replace($release, $target, [NullString]::Value)
    } else {
        Move-Item -LiteralPath $release -Destination $target
    }
    foreach ($name in 'WeixinReader.exe','WeixinChat.exe','WeixinDesk.exe','WeixinVue.exe','WeixinQueue.exe') {
        $old = Join-Path $root $name
        if (Test-Path -LiteralPath $old -PathType Leaf) {
            Remove-Item -LiteralPath $old
        }
    }
} finally {
    Pop-Location
}


