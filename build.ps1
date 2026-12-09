# Builds the two installable packages into dist/
$root = $PSScriptRoot
$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Force $dist | Out-Null
Get-ChildItem "$root\blender\asender" -Exclude __pycache__ |
    Compress-Archive -Force -DestinationPath "$dist\asender-blender.zip"
Get-ChildItem "$root\aseprite\asender" |
    Compress-Archive -Force -DestinationPath "$dist\asender-aseprite.zip"
Move-Item -Force "$dist\asender-aseprite.zip" "$dist\asender.aseprite-extension"
Get-ChildItem $dist | Select-Object Name, Length
