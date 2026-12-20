param([ValidatePattern('^[a-z][a-z0-9._-]{2,62}$')][string]$Username='continuum.planner')
$ErrorActionPreference = 'Stop'
$password = aws ssm get-parameter --region ap-southeast-2 --name "/continuum-india/first-login/$Username" --with-decryption --query Parameter.Value --output text --no-cli-pager
if ($LASTEXITCODE -ne 0 -or !$password) { throw 'Unable to read the temporary credential.' }
Set-Clipboard -Value $password
Write-Output "Copied the temporary password for $Username. Paste it into Continuum, then choose a new password. The clipboard will clear in 60 seconds."
Start-Sleep -Seconds 60
if ((Get-Clipboard -Raw) -ceq $password) {
    Set-Clipboard -Value ''
}
Clear-Variable password
