<#
.SYNOPSIS
  Instalador/sincronizador da skill `clippia` entre o repo (fonte) e o perfil global (~/.claude/skills/clippia).

.DESCRIPTION
  A skill `clippia` tem DOIS lares:
    - FONTE (verdade): <repo>/.claude/skills/clipper/clippia/  (SKILL.md + referencias/*.md)
    - INSTALADA:        ~/.claude/skills/clippia/                (o que o agente carrega em sessão global)

  Este script mantém os dois idênticos. Sem flags = DRY-RUN (só mostra, não escreve nada).
    -Apply            executa a cópia (repo -> global)
    -FromGlobal       inverte: global -> repo (quando você editou a cópia global)
    -Check            só compara hashes e sai (exit 1 se divergir)

.EXAMPLE
  .\.claude\skills\clipper\clippia\install.ps1            # dry-run: mostra o que mudaria
  .\.claude\skills\clipper\clippia\install.ps1 -Apply     # instala a versão do repo no perfil global
  .\.claude\skills\clipper\clippia\install.ps1 -Check     # confere divergência (CI/manual)
#>
[CmdletBinding()]
param(
  [switch]$Apply,
  [switch]$FromGlobal,
  [switch]$Check
)

$ErrorActionPreference = 'Stop'

# --- lares -----------------------------------------------------------------
$repoRoot = Split-Path (Split-Path (Split-Path (Split-Path $PSScriptRoot)))  # .claude/skills/clipper/clippia -> repo
$srcRepo  = $PSScriptRoot                                                    # <repo>/.claude/skills/clipper/clippia
$srcGlob  = Join-Path $env:USERPROFILE '.claude\skills\clippia'

if ($FromGlobal) { $from = $srcGlob; $to = $srcRepo; $de = 'global'; $para = 'repo (fonte)' }
else             { $from = $srcRepo; $to = $srcGlob; $de = 'repo (fonte)'; $para = 'global' }

function ListFiles($root) {
  $out = @('SKILL.md')
  $ref = Join-Path $root 'referencias'
  if (Test-Path -LiteralPath $ref) {
    $out += (Get-ChildItem -LiteralPath $ref -Filter '*.md' -File | ForEach-Object { "referencias\$($_.Name)" })
  }
  return $out
}
$files = @((ListFiles $from)) + @((ListFiles $to)) | Sort-Object -Unique

function HashOf($p) { if (Test-Path -LiteralPath $p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash } else { $null } }

$diffs = @()
$extras = @()
foreach ($rel in $files) {
  $h1 = HashOf (Join-Path $from $rel)
  $h2 = HashOf (Join-Path $to $rel)
  if ($h1 -ne $h2) { $diffs += $rel }
  if ($h1 -eq $null -and $h2 -ne $null) { $extras += $rel }
}

if ($Check) {
  if ($diffs.Count -eq 0 -and $extras.Count -eq 0) { Write-Host "OK: repo e global identicos ($($files.Count) arquivos)."; exit 0 }
  if ($diffs.Count -gt 0) { Write-Host "DIVERGENTE ($($diffs.Count)/$($files.Count)):"; $diffs | ForEach-Object { "  $_" } }
  if ($extras.Count -gt 0) { Write-Host "Extras no destino (fantasmas de rename):"; $extras | ForEach-Object { "  $_" } }
  Write-Host "Rode com -Apply (repo->global) ou -FromGlobal -Apply (global->repo). Extras NAO sao apagados automaticamente."
  exit 1
}

if ($diffs.Count -eq 0) { Write-Host "Nada a sincronizar: $de e $para ja identicos."; exit 0 }

Write-Host "Sincronizar $de -> $para :"
$diffs | ForEach-Object { "  $_" }

if (-not $Apply) {
  Write-Host "`nDRY-RUN: nada escrito. Rode com -Apply para aplicar."
  exit 0
}

New-Item -ItemType Directory -Force -Path (Join-Path $to 'referencias') | Out-Null
foreach ($rel in $diffs) {
  Copy-Item -LiteralPath (Join-Path $from $rel) -Destination (Join-Path $to $rel) -Force
}
Write-Host "OK: $($diffs.Count) arquivo(s) sincronizado(s) $de -> $para."
