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
# Copy bytes with SCP: Windows PowerShell native argument/pipeline conversion can
# corrupt a public key passed through a multiline remote shell command.
& ssh-keygen -lf "$dartKeyPath.pub"
if ($LASTEXITCODE -ne 0) { throw 'Local public key is invalid. No remote files were changed.' }
$dartTransferName = 'dart-public-key-' + [guid]::NewGuid().ToString('N') + '.pub'
Write-Host 'Enter the destination login password when asked (possibly twice). Only the public key is sent.'
& scp -o ConnectTimeout=10 "$dartKeyPath.pub" "${Destination}:$dartTransferName"
if ($LASTEXITCODE -ne 0) { throw 'Public key transfer failed.' }
# Generated filename contains only safe characters. No double quotes or shell
# variables cross Windows native argument parsing. Keep a unique backup before append.
$dartInstallCommand = "umask 077 && mkdir -p ~/.ssh && ssh-keygen -lf ~/$dartTransferName && touch ~/.ssh/authorized_keys && cp -p ~/.ssh/authorized_keys ~/.ssh/authorized_keys.before-$dartTransferName && (grep -qxF -f ~/$dartTransferName ~/.ssh/authorized_keys || (printf '\n' >> ~/.ssh/authorized_keys && cat ~/$dartTransferName >> ~/.ssh/authorized_keys)) && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys && rm ~/$dartTransferName"
& ssh -o ConnectTimeout=10 $Destination $dartInstallCommand
if ($LASTEXITCODE -ne 0) { throw 'Public key installation failed. The transferred public key was left for inspection.' }
& ssh -i $dartKeyPath -o IdentitiesOnly=yes -o BatchMode=yes $Destination 'uname -m'
if ($LASTEXITCODE -ne 0) {
    throw 'Unattended login failed. The server may reject the key or the local key may be locked; inspect SSH verbose diagnostics before changing credentials.'
}
Write-Host 'DART SSH key authentication works. Tell the coding assistant setup is complete.'
