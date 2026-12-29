param(
  [Parameter(Mandatory = $true)]
  [string]$Name
)

$ErrorActionPreference = "Stop"
$MasterDir = Split-Path -Parent $PSScriptRoot
$WorkspaceRoot = Split-Path -Parent $MasterDir
$TargetDir = Join-Path $WorkspaceRoot $Name

if (Test-Path $TargetDir) {
  Write-Error "Folder sudah ada: $TargetDir"
  exit 1
}

Write-Host "Membuat episode baru di $TargetDir ..."
New-Item -ItemType Directory -Force -Path $TargetDir, "$TargetDir\assets", "$TargetDir\scripts" | Out-Null

# Copy shared assets (exclude generated audio/renders)
$ExcludeAssets = @("vo_clean.wav", "sfx.wav", "audio.wav")
Get-ChildItem "$MasterDir\assets" -File | Where-Object { $ExcludeAssets -notcontains $_.Name } | ForEach-Object {
  Copy-Item $_.FullName "$TargetDir\assets\$($_.Name)" -Force
}

# Copy scripts & starter files
Copy-Item "$MasterDir\scripts\*.py" "$TargetDir\scripts\" -Force
Copy-Item "$MasterDir\episode.json" "$TargetDir\episode.json" -Force

# Update project_name inside episode.json
$ep = Get-Content "$TargetDir\episode.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$ep.project_name = $Name
$ep | ConvertTo-Json -Depth 12 | Set-Content "$TargetDir\episode.json" -Encoding UTF8

# Build initial index.html, meta.json, hyperframes.json
python "$TargetDir\scripts\build_episode.py"

Write-Host ""
Write-Host "Episode baru siap: $TargetDir"
Write-Host "Langkah berikutnya:"
Write-Host "  1. Edit $TargetDir\episode.json (naskah Arabic, terjemahan, layout, transisi)"
Write-Host "  2. Taruh ilustrasi karakter PNG (opsional) di $TargetDir\assets\ dan isi actor_img"
Write-Host "  3. Jalankan: python $TargetDir\scripts\generate_vo.py"
Write-Host "  4. Jalankan: python $TargetDir\scripts\build_episode.py"
