# vision_loop.ps1 — Windows PowerShell equivalent of vision_loop.sh
#
# Usage:
#   pwsh -File vision_loop.ps1 -Model <model.py> [-Reference <reference.png>]
#
# Produces:
#   $Work\renders\{iso,top,front,right}.png
#
# Env overrides:
#   $env:BLENDER            blender binary (default: blender on PATH)
#   $env:IMAGE_TO_3D_WORK   work dir (default: $env:TEMP\image-to-3d)
#   $env:IMAGE_TO_3D_RES    render resolution (default: 1024)

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$Model,

    [Parameter(Position = 1)]
    [string]$Reference
)

$ErrorActionPreference = 'Stop'

$BlenderBin = if ($env:BLENDER) { $env:BLENDER } else { 'blender' }
$Work       = if ($env:IMAGE_TO_3D_WORK) { $env:IMAGE_TO_3D_WORK } else { Join-Path $env:TEMP 'image-to-3d' }
$Renders    = Join-Path $Work 'renders'
$ScriptDir  = Split-Path -Parent $MyInvocation.MyCommand.Path

New-Item -ItemType Directory -Force -Path $Renders | Out-Null

if ($Reference -and (Test-Path $Reference)) {
    Copy-Item -Force $Reference (Join-Path $Work 'reference.png')
}

if (-not (Get-Command $BlenderBin -ErrorAction SilentlyContinue)) {
    Write-Error "[image-to-3d] '$BlenderBin' not found on PATH. Install Blender 3.6+ or set `$env:BLENDER."
    exit 127
}

if (-not (Test-Path $Model)) {
    Write-Error "[image-to-3d] model script not found: $Model"
    exit 2
}

$env:IMAGE_TO_3D_RENDERS = $Renders

# Run model.py + blender_render.py in the same Blender instance so the rendered
# scene is the one the model script just built.
$renderHelper = Join-Path $ScriptDir 'blender_render.py'

& $BlenderBin --background `
    --python $Model `
    --python $renderHelper

if ($LASTEXITCODE -ne 0) {
    Write-Error "[image-to-3d] blender exited with code $LASTEXITCODE"
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "[image-to-3d] renders at: $Renders"
Get-ChildItem -Path $Renders | Select-Object -ExpandProperty Name
