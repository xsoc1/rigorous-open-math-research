param(
	[Parameter(Mandatory=$true)][string]$Work,
	[Parameter(Mandatory=$true)][string]$Out,
	[string]$PythonZip
)
$ErrorActionPreference="Stop"
if(Test-Path -LiteralPath $Work){throw "Use a new build directory outside the checkout"}
$null=New-Item -Type Directory -Path $Work
$Work=(Resolve-Path -LiteralPath $Work).Path
foreach($Name in "package.json","package-lock.json","index.html","tsconfig.json","src","src-tauri")
{
	Copy-Item -LiteralPath "$PSScriptRoot/$Name" -Destination $Work -Recurse
}
Push-Location $Work
try
{
	npm.cmd ci --no-fund --no-audit
	if($LASTEXITCODE){throw "npm ci failed"}
	npm.cmd run build
	if($LASTEXITCODE){throw "frontend build failed"}
	cargo build --manifest-path src-tauri/Cargo.toml --locked --release --target-dir "$Work/target"
	if($LASTEXITCODE){throw "native build failed"}
}
finally
{
	Pop-Location
}
& "$PSScriptRoot/package.ps1" -Out $Out -Binary "$Work/target/release" -PythonZip $PythonZip -Modules "$Work/node_modules"
