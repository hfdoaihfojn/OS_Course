param([string[]]$Tasks=@('testDebugUnitTest','assembleDebug','assembleDebugAndroidTest','lintDebug'))
$ErrorActionPreference='Stop'
$projectRoot=(Get-Item -LiteralPath (Join-Path $PSScriptRoot '..')).FullName
function Ensure-Junction([string]$AliasPath,[string]$TargetPath){
 if(Test-Path -LiteralPath $AliasPath){$entry=Get-Item -LiteralPath $AliasPath;if($entry.LinkType -ne 'Junction' -or $entry.Target -ne $TargetPath){throw 'Build alias exists with a different target'}}
 else{New-Item -ItemType Junction -Path $AliasPath -Target $TargetPath | Out-Null}
}
$buildAlias='D:\FaceOSLabBuild'
$toolRoot='D:\操作系统实验\开发环境\faceos-lab-m1-m2\work'
$toolAlias='D:\FaceOSWork'
Ensure-Junction $buildAlias $projectRoot
Ensure-Junction $toolAlias $toolRoot
$env:JAVA_HOME=Join-Path $toolAlias 'toolchain\jdk17\jdk-17.0.21+9'
if(-not (Test-Path -LiteralPath (Join-Path $env:JAVA_HOME 'bin\jlink.exe'))){throw 'Complete JDK17 required; see docs/acceptance-m5a.md'}
$env:ANDROID_HOME=Join-Path $toolAlias 'android-sdk'
$env:GRADLE_USER_HOME=Join-Path $toolAlias 'gradle-home'
$env:ANDROID_USER_HOME=Join-Path $toolAlias 'android-user'
$env:TEMP=Join-Path $toolAlias 'tmp'
$env:TMP=$env:TEMP
New-Item -ItemType Directory -Path $env:TEMP -Force | Out-Null
# Change only ignored machine-local sdk.dir, preserving any unrelated local properties.
$localFile=Join-Path $projectRoot 'local.properties'
$lines=if(Test-Path -LiteralPath $localFile){@(Get-Content -LiteralPath $localFile | Where-Object {$_ -notmatch '^sdk\.dir='})}else{@()}
$lines+= 'sdk.dir=D:/FaceOSWork/android-sdk'
[IO.File]::WriteAllLines($localFile,[string[]]$lines,[Text.UTF8Encoding]::new($false))
& (Join-Path $buildAlias 'gradlew.bat') -p $buildAlias @Tasks --offline '-Pkotlin.compiler.execution.strategy=in-process' --no-daemon --no-watch-fs --max-workers=2 --console=plain
exit $LASTEXITCODE
