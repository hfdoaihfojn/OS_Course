param(
    [Parameter(Mandatory = $true)][string]$JavaHome,
    [Parameter(Mandatory = $true)][string]$AndroidSdk,
    [string]$GradleUserHome,
    [string]$AndroidUserHome,
    [string]$ProxyHost,
    [int]$ProxyPort = 7897,
    [switch]$DirectMavenCentral
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path (Join-Path $projectRoot ".local/m2/android-assets/m2/suite.json"))) { throw "Run tools/m2/export_validate.py first." }
if (-not (Test-Path -LiteralPath (Join-Path $JavaHome 'bin\javac.exe'))) { throw 'JavaHome must point to a JDK 17 installation.' }
if (-not (Test-Path -LiteralPath (Join-Path $AndroidSdk 'platforms\android-35\android.jar'))) { throw 'AndroidSdk must contain platforms;android-35.' }
$env:JAVA_HOME = $JavaHome
$env:ANDROID_HOME = $AndroidSdk
$env:GRADLE_USER_HOME = if ($GradleUserHome) { $GradleUserHome } else { Join-Path $projectRoot '.local\gradle' }
$env:ANDROID_USER_HOME = if ($AndroidUserHome) { $AndroidUserHome } else { Join-Path $projectRoot '.local\android' }
# Keep one preferences location and avoid a nested Kotlin daemon in restricted hosts.
$env:ANDROID_SDK_HOME = $null
$buildArgs = @('-p', $projectRoot, 'clean', 'assembleDebug', 'assembleDebugAndroidTest', 'lintDebug', 'testDebugUnitTest', '-Pkotlin.compiler.execution.strategy=in-process', '--no-daemon', '--no-watch-fs', '--max-workers=2', '--console=plain')
if ($ProxyHost) {
    $buildArgs += @("-Dhttps.proxyHost=$ProxyHost", "-Dhttps.proxyPort=$ProxyPort", "-Dhttp.proxyHost=$ProxyHost", "-Dhttp.proxyPort=$ProxyPort")
}
if ($DirectMavenCentral) { $buildArgs += '-Dhttp.nonProxyHosts=repo.maven.apache.org' }
& (Join-Path $projectRoot 'gradlew.bat') @buildArgs
exit $LASTEXITCODE
