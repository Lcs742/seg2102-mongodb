# Extract this windows folder beside the kit's experiment folder.
param([string]$ExperimentDirectory = (Join-Path $PSScriptRoot '..\experiment'))
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Get-VerifiedArchive([string]$Name, [string]$Url, [string]$Sha256) {
    $path = Join-Path $PSScriptRoot "downloads\$Name"
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) {
        $path = Join-Path $cache $Name
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) {
            Write-Host "Downloading $Name ..."
            $temporaryPath = "$path.$PID.part"
            try {
                Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $temporaryPath
                if ((Get-FileHash -LiteralPath $temporaryPath -Algorithm SHA256).Hash -ne $Sha256) {
                    throw "The downloaded file failed its SHA256 check: $Name"
                }
                Move-Item -LiteralPath $temporaryPath -Destination $path
            } finally {
                if (Test-Path -LiteralPath $temporaryPath) { Remove-Item -LiteralPath $temporaryPath }
            }
        }
    }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $Sha256) {
        throw "SHA256 mismatch for $path. Replace this file with a fresh official download."
    }
    return $path
}

function Invoke-StudyPython([string[]]$Arguments) {
    & $python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python stopped with exit code $LASTEXITCODE. See the message above." }
}

if ($env:OS -ne 'Windows_NT') { throw 'This launcher needs Windows 11 x64.' }
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
if (([int]$os.BuildNumber -lt 22000) -or ($os.ProductType -ne 1) -or ($cpu.Architecture -ne 9)) {
    throw 'This launcher is for Windows 11 on an x64 PC.'
}
$experiment = (Resolve-Path -LiteralPath $ExperimentDirectory).ProviderPath
foreach ($script in @('bootstrap.py', 'study.py', 'model.py', 'start-lab.ps1')) {
    if (!(Test-Path -LiteralPath (Join-Path $experiment $script) -PathType Leaf)) {
        throw "The experiment folder is missing $script. Extract the full package before running this script."
    }
}
if (Get-NetTCPConnection -State Listen -LocalPort 27018 -ErrorAction SilentlyContinue) {
    throw 'Port 27018 is already in use. Close your previous SEG2102 MongoDB window with Ctrl+C before retrying. Leave other services alone.'
}
$runtimeRoot = Join-Path $experiment '.local\portable-7.0.16'
$cache = Join-Path $runtimeRoot 'downloads'
[IO.Directory]::CreateDirectory($cache) | Out-Null
$serverZip = Get-VerifiedArchive 'mongodb-windows-x86_64-7.0.16.zip' 'https://fastdl.mongodb.org/windows/mongodb-windows-x86_64-7.0.16.zip' 'dbd4bd79cd58696aed254a2b4e36f8b57ebc4cadacdefbe4c4f24355a363adff'
$pythonZip = Get-VerifiedArchive 'python-3.12.10-embed-amd64.zip' 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3'
$driverWheel = Get-VerifiedArchive 'pymongo-4.10.1-cp312-cp312-win_amd64.whl' 'https://files.pythonhosted.org/packages/76/8b/5afce891d78159912c43726fab32641e3f9718f14be40f978c148ea8db48/pymongo-4.10.1-cp312-cp312-win_amd64.whl' 'dcc07b1277e8b4bf4d7382ca133850e323b7ab048b8353af496d050671c7ac52'
$dnsWheel = Get-VerifiedArchive 'dnspython-2.7.0-py3-none-any.whl' 'https://files.pythonhosted.org/packages/68/1b/e0a87d256e40e8c888847551b20a017a6b98139178505dc7ffb96f04e954/dnspython-2.7.0-py3-none-any.whl' 'b4c34b7d10b51bcc3a5071e7b8dee77939f1e878477eeecc965e9835f63c6c86'

$runtime = Join-Path $runtimeRoot 'runtime'
if (!(Test-Path -LiteralPath $runtime)) {
    $stage = Join-Path $runtimeRoot ("install-" + [guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($stage) | Out-Null
    try {
        $stagePython = Join-Path $stage 'python'
        [IO.Compression.ZipFile]::ExtractToDirectory($pythonZip, $stagePython)
        $packages = Join-Path $stagePython 'packages'
        [IO.Compression.ZipFile]::ExtractToDirectory($driverWheel, $packages)
        [IO.Compression.ZipFile]::ExtractToDirectory($dnsWheel, $packages)
        # The last search path points from runtime/python back to experiment.
        [IO.File]::WriteAllLines((Join-Path $stagePython 'python312._pth'), [string[]]@('python312.zip', '.', 'packages', '..\..\..\..'))

        $zip = [IO.Compression.ZipFile]::OpenRead($serverZip)
        try {
            $prefix = 'mongodb-win32-x86_64-windows-7.0.16/'
            $mongoDir = Join-Path $stage 'mongo'
            [IO.Directory]::CreateDirectory($mongoDir) | Out-Null
            foreach ($entry in @('bin/mongod.exe','LICENSE-Community.txt','MPL-2','README','THIRD-PARTY-NOTICES')) {
                $source = $zip.GetEntry($prefix + $entry)
                if (!$source) { throw "Missing MongoDB archive entry: $entry" }
                $destination = Join-Path $mongoDir ([IO.Path]::GetFileName($entry))
                [IO.Compression.ZipFileExtensions]::ExtractToFile($source, $destination)
            }
        } finally { $zip.Dispose() }
        [IO.Directory]::Move($stage, $runtime)
    } finally {
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    }
}

$python = Join-Path $runtime 'python\python.exe'
$server = Join-Path $runtime 'mongo\mongod.exe'
Invoke-StudyPython -Arguments @('-c','import sys, pymongo, dns.version, model; assert sys.version_info[:3] == (3,12,10) and pymongo.version_tuple == (4,10,1) and (dns.version.MAJOR,dns.version.MINOR,dns.version.MICRO) == (2,7,0)')
& $server --version
if ($LASTEXITCODE -ne 0) { throw 'MongoDB could not start. Check that this PC has the Microsoft Visual C++ x64 runtime.' }

$starter = Join-Path $experiment 'start-lab.ps1'
$shell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$child = Start-Process -FilePath $shell -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $starter + '"'),'-MongoBin',('"' + $server + '"')) -WorkingDirectory $experiment -PassThru
Write-Host 'A second window starts the local MongoDB lab. Keep it open while the pilot runs.'
$ready = $false
for ($attempt=0; $attempt -lt 90; $attempt++) {
    if ($child.HasExited) { throw 'The MongoDB window closed on startup. Run experiment/start-lab.ps1 with the portable MongoBin path to see the server error.' }
    $listener = Get-NetTCPConnection -State Listen -LocalPort 27018 -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
        $owner = Get-CimInstance Win32_Process -Filter ("ProcessId={0}" -f $listener.OwningProcess)
        if (($owner.ParentProcessId -ne $child.Id) -or ($owner.ExecutablePath -ne $server)) {
            throw 'Port 27018 belongs to a different process. The pilot did not start.'
        }
        $ready = $true
        break
    }
    Start-Sleep -Milliseconds 500
}
if (!$ready) { throw 'The local MongoDB lab did not listen on port 27018. Check its console window.' }
Invoke-StudyPython -Arguments @((Join-Path $experiment 'bootstrap.py'))
$results = Join-Path $experiment 'results'
$before = @(Get-ChildItem -LiteralPath $results -Directory -Filter '*_pilot' | Select-Object -ExpandProperty Name)
Invoke-StudyPython -Arguments @((Join-Path $experiment 'study.py'), 'pilot', '--mixed')
$new = @(Get-ChildItem -LiteralPath $results -Directory -Filter '*_pilot' | Where-Object { $before -notcontains $_.Name })
if ($new.Count -ne 1) { throw 'Could not identify exactly one new pilot run. See the results folder.' }
$finished = $new[0].FullName
$meta = Get-Content -LiteralPath (Join-Path $finished 'metadata.json') -Raw | ConvertFrom-Json
if (($meta.status -ne 'complete') -or ($meta.phase -ne 'pilot') -or ($meta.mongodb -ne '7.0.16')) {
    throw 'The run did not complete as the expected MongoDB 7.0.16 pilot. See metadata.json.'
}
$evidence = @('metadata.json','summary.csv','storage.json','allocation_100.json','validation_100.json') | ForEach-Object { (Resolve-Path -LiteralPath (Join-Path $finished $_)).ProviderPath }
$zipPath = Join-Path $finished 'pilot-evidence.zip'
Compress-Archive -LiteralPath $evidence -DestinationPath $zipPath
Write-Host "Pilot completed. Share this evidence file: $zipPath"
Write-Host 'Keep the MongoDB console open to continue to calibration, or press Ctrl+C in that console to stop it.'
