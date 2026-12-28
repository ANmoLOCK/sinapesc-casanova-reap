# Faz o que a pessoa faz: baixa o ZIP (o Windows marca como «veio da internet»),
# extrai pelo Explorer e abre o programa. Só passa se a janela abrir.
param([Parameter(Mandatory)][string]$Zip, [string]$Foto = "janela.png", [switch]$SoLeitura)
$ErrorActionPreference = "Stop"
$marca = "[ZoneTransfer]`r`nZoneId=3`r`nHostUrl=https://github.com/"
$Zip = (Resolve-Path $Zip).Path
$dest = Join-Path $env:RUNNER_TEMP ("baixado-" + [guid]::NewGuid().ToString("N").Substring(0, 6))
New-Item -ItemType Directory $dest | Out-Null
Set-Content -LiteralPath $Zip -Stream Zone.Identifier -Value $marca

$casca = New-Object -ComObject Shell.Application
$casca.NameSpace($dest).CopyHere($casca.NameSpace($Zip).Items(), 0x14)
$antes = -1
for ($i = 0; $i -lt 90; $i++) {
  Start-Sleep 2
  $n = (Get-ChildItem $dest -Recurse -File).Count
  if ($n -gt 0 -and $n -eq $antes) { break }
  $antes = $n
}
$exe = Get-ChildItem $dest -Recurse -Filter SinapescREAP.exe | Select-Object -First 1
$dll = Get-ChildItem $dest -Recurse -Filter Python.Runtime.dll | Select-Object -First 1
$marcado = { [bool](Get-Item -LiteralPath $dll.FullName -Stream Zone.Identifier -ErrorAction SilentlyContinue) }
Write-Host "extraidos: $n arquivos; marcado pelo Explorer: $(& $marcado)"
if (-not (& $marcado)) { Get-ChildItem $dest -Recurse -File | ForEach-Object { Set-Content -LiteralPath $_.FullName -Stream Zone.Identifier -Value $marca } }
if ($SoLeitura) { Get-ChildItem $dest -Recurse -File | ForEach-Object { $_.IsReadOnly = $true } }  # pasta em que o programa nao pode mexer

# direto, sem a pergunta «Deseja executar este arquivo?», que aqui ninguém responde
$como = New-Object System.Diagnostics.ProcessStartInfo $exe.FullName
$como.UseShellExecute = $false
$como.WorkingDirectory = $exe.DirectoryName
$p = [System.Diagnostics.Process]::Start($como)
$titulo = ""
for ($i = 0; $i -lt 60 -and -not $titulo; $i++) {
  Start-Sleep 1
  $p.Refresh()
  if ($p.HasExited) { break }
  $titulo = $p.MainWindowTitle
}
Start-Sleep 6
try {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  $t = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $b = New-Object System.Drawing.Bitmap $t.Width, $t.Height
  [System.Drawing.Graphics]::FromImage($b).CopyFromScreen($t.Location, [System.Drawing.Point]::Empty, $t.Size)
  $b.Save((Join-Path $PWD $Foto))
} catch { Write-Host "sem foto da tela: $_" }
Write-Host "saiu sozinho: $($p.HasExited); janela: '$titulo'; ainda marcado: $(& $marcado)"
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }
if ($titulo -notlike "*REAP*") { Write-Error "O programa nao abriu a partir do ZIP baixado."; exit 1 }
