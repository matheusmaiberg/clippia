<#
.SYNOPSIS
  Instalador/sincronizador da skill `concat` entre o repo (fonte) e o perfil global (~/.claude/skills/concat).

.DESCRIPTION
  A skill `concat` tem DOIS lares:
    - FONTE (verdade): <repo>/.claude/skills/clipper/concat/  (SKILL.md + references/*.md)
    - INSTALADA:        ~/.claude/skills/concat/               (o que o agente carrega em sessão global)

  Este script mantém os dois idênticos. Sem flags = DRY-RUN (só mostra, não escreve nada).
    -Apply            executa a cópia (repo -> global)
    -FromGlobal       inverte: global -> repo (quando você editou a cópia global)
    -Check            só compara hashes e sai (exit 1 se divergir)

.EXAMPLE
  .\.claude\skills\clipper\concat\install.ps1            # dry-run: mostra o que mudaria
  .\.claude\skills\clipper\concat\install.ps1 -Apply     # instala a versão do repo no perfil global
  .\.claude\skills\clipper\concat\install.ps1 -Check     # confere divergência (CI/manual)
#>
[CmdletBinding()]
param(
  [switch]$Apply,
  [switch]$FromGlobal,
  [switch]$Check
)

$ErrorActionPreference = 'Stop'

# --- lares -----------------------------------------------------------------
$repoRoot = Split-Path (Split-Path (Split-Path (Split-Path $PSScriptRoot)))  # .claude/skills/clipper/concat -> repo
$srcRepo  = $PSScriptRoot                                                                    # <repo>/.claude/skills/clipper/concat
$srcGlob  = Join-Path $env:USERPROFILE '.claude\skills\concat'

if ($FromGlobal) { $from = $srcGlob; $to = $srcRepo; $de = 'global'; $para = 'repo (fonte)' }
else             { $from = $srcRepo; $to = $srcGlob; $de = 'repo (fonte)'; $para = 'global' }

$files = @('SKILL.md') + (Get-ChildItem -LiteralPath (Join-Path $from 'references') -Filter '*.md' -File |
  ForEach-Object { "references\$($_.Name)" })

function HashOf($p) { if (Test-Path -LiteralPath $p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash } else { $null } }

$diffs = @()
foreach ($rel in $files) {
  $h1 = HashOf (Join-Path $from $rel)
  $h2 = HashOf (Join-Path $to $rel)
  if ($h1 -ne $h2) { $diffs += $rel }
}

if ($Check) {
  if ($diffs.Count -eq 0) { Write-Host "OK: repo e global idênticos ($($files.Count) arquivos)."; exit 0 }
  Write-Host "DIVERGENTE ($($diffs.Count)/$($files.Count)):"; $diffs | ForEach-Object { "  $_" }
  Write-Host "Rode com -Apply (repo->global) ou -FromGlobal -Apply (global->repo)."
  exit 1
}

if ($diffs.Count -eq 0) { Write-Host "Nada a sincronizar: $de e $para já idênticos."; exit 0 }

Write-Host "Sincronizar $de -> $para :"
$diffs | ForEach-Object { "  $_" }

if (-not $Apply) {
  Write-Host "`nDRY-RUN: nada escrito. Rode com -Apply para aplicar."
  exit 0
}

New-Item -ItemType Directory -Force -Path (Join-Path $to 'references') | Out-Null
foreach ($rel in $diffs) {
  Copy-Item -LiteralPath (Join-Path $from $rel) -Destination (Join-Path $to $rel) -Force
}
Write-Host "OK: $($diffs.Count) arquivo(s) sincronizado(s) $de -> $para."
