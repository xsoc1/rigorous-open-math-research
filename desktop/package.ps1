param(
	[Parameter(Mandatory=$true)][string]$Out,
	[string]$Binary="$PSScriptRoot/src-tauri/target/release",
	[string]$PythonZip,
	[string]$GitZip,
	[string]$YamlZip,
	[string]$DigestFile,
	[string]$Modules="$PSScriptRoot/node_modules",
	[switch]$NoZip
)
$ErrorActionPreference="Stop"
$Parent=Split-Path $PSScriptRoot
$Workflow="plugins/math-research-workflow"
if((Test-Path -LiteralPath $Out) -or (Test-Path -LiteralPath "$Out.zip")){throw "Select a fresh output directory"}
$null=New-Item -Type Directory -Path $Out
$Out=(Resolve-Path -LiteralPath $Out).Path
if(!$PythonZip)
{
	$PythonZip=Join-Path $env:TEMP ("mathdesk-"+[guid]::NewGuid().ToString()+".zip")
	Invoke-WebRequest https://www.python.org/ftp/python/3.14.9/python-3.14.9-embed-amd64.zip -OutFile $PythonZip
}
Expand-Archive -LiteralPath $PythonZip -DestinationPath "$Out/runtime"
Copy-Item -LiteralPath "$Binary/mathdesk.exe" -Destination "$Out/MathDesk.exe"
if(Test-Path -LiteralPath "$Binary/WebView2Loader.dll")
{
	Copy-Item -LiteralPath "$Binary/WebView2Loader.dll" -Destination $Out
}
# Only version-controlled application inputs. Never glob a checkout or a workspace.
$Files=git -C $Parent -c core.quotepath=false ls-files -- .agents/plugins/marketplace.json plugins desktop/core desktop/template desktop/example
if($LASTEXITCODE -or !($Files -contains "desktop/core/desk.py")){throw "Build from the release Git checkout"}
if(!($Files -contains "$Workflow/skills/math-research-workflow/references/research-standards.md")){throw "Missing bundled research standards"}
foreach($Required in "scripts/writing_standard.py","skills/math-research-workflow/references/writing-language.md","scripts/project_modules.py","scripts/research_check.py","scripts/claim_changes.py","assets/collaboration/LICENSE","assets/collaboration/mathdesk.yml","assets/collaboration/zh/.github/ISSUE_TEMPLATE/research-proposal.md","assets/collaboration/en/.github/ISSUE_TEMPLATE/research-proposal.md","assets/collaboration/zh/CONTRIBUTING.md","assets/collaboration/zh/.github/pull_request_template.md","assets/collaboration/en/CONTRIBUTING.md","assets/collaboration/en/.github/pull_request_template.md")
{
	if(!($Files -contains "$Workflow/$Required")){throw "Missing collaboration input: $Required"}
}
foreach($File in $Files)
{
	$Rel=$File -replace '^desktop/',''
	$Dest=Join-Path $Out $Rel
	$null=New-Item -ItemType Directory -Force -Path (Split-Path $Dest)
	Copy-Item -LiteralPath "$Parent/$File" -Destination $Dest
}
Copy-Item "$Parent/$Workflow/skills/math-research-workflow/references/research-hints.zh.md" -Destination "$Out/template/research_hints.md"
foreach($Name in "CONTRIBUTING.md",".github/pull_request_template.md",".github/ISSUE_TEMPLATE/research-proposal.md")
{
	$Dest=Join-Path "$Out/template" $Name
	$null=New-Item -ItemType Directory -Force -Path (Split-Path $Dest)
	Copy-Item -LiteralPath "$Out/$Workflow/assets/collaboration/zh/$Name" -Destination $Dest
}
if(!$DigestFile)
{
	$DigestFile="$Out/core/stories.js"
	Invoke-WebRequest "https://raw.githubusercontent.com/xsoc1/math-frontier-digest/main/stories.js" -OutFile $DigestFile
}
else { Copy-Item -LiteralPath $DigestFile -Destination "$Out/core/stories.js" }
function vendor_zip($InputZip,$Url,$Digest,$Destination)
{
	$Download=!$InputZip
	if($Download)
	{
		$InputZip=$Out+"."+(Split-Path -Leaf $Destination)+".zip"
		Invoke-WebRequest $Url -OutFile $InputZip
	}
	if((Get-FileHash -LiteralPath $InputZip -Algorithm SHA256).Hash -ne $Digest){throw "Vendor integrity check failed: $Url"}
	[IO.Compression.ZipFile]::ExtractToDirectory($InputZip,$Destination)
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
vendor_zip $GitZip 'https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/MinGit-2.56.1.2-64-bit.zip' 'e9a9cad9be796c049d2bf709aadb728d85615011675b8e0c67548bda66f30d28' "$Out/git"
vendor_zip $YamlZip 'https://files.pythonhosted.org/packages/23/20/bb6982b26a40bb43951265ba29d4c246ef0ff59c9fdcdf0ed04e0687de4d/pyyaml-6.0.3-cp314-cp314-win_amd64.whl' '4a2e8cebe2ff6ab7d1050ecd59c25d4c8bd7e6f400f5f82b96557ac0abafd0ac' "$Out/runtime"
Copy-Item -LiteralPath "$Parent/LICENSE","$Parent/LICENSE-LEGACY-MIT","$PSScriptRoot/mathdesk.cmd" -Destination $Out
if(Test-Path "$PSScriptRoot/README.md"){
	[IO.File]::WriteAllText("$Out/README.md",[IO.File]::ReadAllText("$PSScriptRoot/README.md").Replace("](../plugins/","](plugins/"))
}
# Embedded Python ignores the working directory and PYTHONPATH. Only add
# the bundled peer modules used by plugin scripts and their subprocesses.
@(
	"python314.zip"
	"."
	"..\core"
	"..\plugins\math-research-workflow\scripts"
	"..\plugins\lean-verify\scripts"
	"..\plugins\manage-math-research-program\skills\manage-math-research-program\scripts"
	"..\plugins\manage-math-research-program\skills\manage-math-research-program\assets\blueprint-accepted-knowledge\tools"
	"..\plugins\math-research-workflow\skills\math-research-workflow\scripts"
) | Set-Content "$Out/runtime/python314._pth" -Encoding ascii
& "$Out/runtime/python.exe" -I -B -X utf8 -c "import lean_develop, lean_routes, proof_assembly, route_credit, research_assets, blueprint_query, performance_alert, writing; lean_develop.workflow_module()"
if($LASTEXITCODE){throw "Bundled plugin imports or Lean workflow pairing failed"}
& "$Out/runtime/python.exe" -I -B -X utf8 -c "from pathlib import Path; import sys,research_notes,public_digest,yaml; public_digest.read(public_digest.BUNDLED); research_notes.apply(Path(sys.argv[1]).resolve(),{'sync':'*'}); Path(sys.argv[2]).write_bytes(research_notes.public_delivery.DEFAULTS.encode())" "$Out/example" "$Out/template/.gitignore"
if($LASTEXITCODE){throw "Cannot prepare the built-in reader example"}
& "$Out/runtime/python.exe" -I -B -X utf8 "$PSScriptRoot/notices.py" "$Out/third-party.txt" $Modules
if($LASTEXITCODE){throw "Failed to collect third party notices"}
$Target="$Out.exe"
if(Test-Path -LiteralPath $Target){throw "Refusing to replace $Target"}
$Payload=if($NoZip){"$Out.payload.zip"}else{"$Out.zip"}
$Compiler="$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
$Manifest=Join-Path $PSScriptRoot 'Launcher.manifest'
# The updater runs only on request, from the unpacked bundle rather than the EXE it replaces.
$Updater=Join-Path $PSScriptRoot 'Updater.cs'
$Helper=Join-Path $Out 'MathDesk.Update.exe'
& $Compiler /nologo /target:exe /platform:x64 /optimize+ /codepage:65001 "/win32manifest:$Manifest" "/out:$Helper" /r:System.IO.Compression.dll /r:System.Windows.Forms.dll $Updater
if($LASTEXITCODE){throw "Failed to build the portable updater"}
[IO.Compression.ZipFile]::CreateFromDirectory($Out,$Payload,[IO.Compression.CompressionLevel]::Optimal,$false)
$Target=[IO.Path]::GetFullPath($Target)
$Payload=[IO.Path]::GetFullPath($Payload)
$Icon=Join-Path $PSScriptRoot 'src-tauri/icons/icon.ico'
$Source=Join-Path $PSScriptRoot 'Launcher.cs'
& $Compiler /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 "/win32icon:$Icon" "/win32manifest:$Manifest" "/out:$Target" "/resource:$Payload,desk.zip" /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:System.Windows.Forms.dll $Source
if($LASTEXITCODE){throw "Failed to build the single file launcher"}
Get-Item -LiteralPath $Target | Select-Object FullName,Length
