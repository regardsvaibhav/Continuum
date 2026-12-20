@echo off
setlocal
rem Command Prompt entry point for the pilot planner. Never echo the credential.
powershell.exe -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "$password = aws ssm get-parameter --region ap-southeast-2 --name /continuum-india/first-login/continuum.planner --with-decryption --query Parameter.Value --output text --no-cli-pager;" ^
  "if ($LASTEXITCODE -ne 0 -or !$password) { throw 'Could not retrieve the temporary password. Check your AWS CLI sign-in.' };" ^
  "Set-Clipboard -Value $password;" ^
  "Write-Host 'Temporary password copied for continuum.planner. Paste it into Cognito within 60 seconds.';" ^
  "try { Start-Sleep -Seconds 60 } finally { if ((Get-Clipboard -Raw) -ceq $password) { Set-Clipboard -Value ([string]::Empty) }; Clear-Variable password }"
exit /b %errorlevel%
