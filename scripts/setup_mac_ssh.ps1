param(
    [Parameter(Mandatory = $true)]
    [string]$Destination
)

# Run this yourself in a normal PowerShell terminal. Password entry stays there.
$ErrorActionPreference = 'Stop'
if ($Destination -notmatch '^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+$') {
    throw 'Use a username@hostname or username@IPv4 destination.'
}
$dartSshDirectory = Join-Path $env:USERPROFILE '.ssh'
$dartKeyPath = Join-Path $dartSshDirectory 'dart_research_ed25519'
New-Item -ItemType Directory -Force -Path $dartSshDirectory | Out-Null
if (-not (Test-Path -LiteralPath $dartKeyPath)) {
    Write-Host 'Create the DART key. For unattended access, use an empty passphrase or an unlocked SSH agent.'
    & ssh-keygen -t ed25519 -f $dartKeyPath -C 'dart-research'
    if ($LASTEXITCODE -ne 0) { throw 'Key creation failed.' }
}
if (-not (Test-Path -LiteralPath "$dartKeyPath.pub")) {
    throw 'Public key file is missing. Existing private key was not changed.'
}
$dartInstallCommand = @'
umask 077
mkdir -p "$HOME/.ssh"
touch "$HOME/.ssh/authorized_keys"
IFS= read -r dart_key
dart_key=$(printf '%s' "$dart_key" | tr -d '\r')
if ! grep -qxF "$dart_key" "$HOME/.ssh/authorized_keys"; then
    printf '%s\n' "$dart_key" >> "$HOME/.ssh/authorized_keys"
fi
chmod 700 "$HOME/.ssh"
chmod 600 "$HOME/.ssh/authorized_keys"
'@
Write-Host 'Enter the Mac login password when SSH asks. Only the public key is sent.'
Get-Content -LiteralPath "$dartKeyPath.pub" | & ssh $Destination $dartInstallCommand
if ($LASTEXITCODE -ne 0) { throw 'Public key installation failed.' }
& ssh -i $dartKeyPath -o IdentitiesOnly=yes -o BatchMode=yes $Destination 'uname -m'
if ($LASTEXITCODE -ne 0) {
    throw 'Unattended login failed. If the key has a passphrase, unlock it in your SSH agent and retry.'
}
Write-Host 'DART SSH key authentication works. Tell the coding assistant setup is complete.'
