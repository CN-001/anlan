$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if(!(Get-Command cl.exe -ErrorAction SilentlyContinue)){
  # 本机绝对路径不入库：先在 VS x64 开发者终端运行，或设置这两个环境变量。
  $vc=$env:HYDRO_MSVC_DIR
  $sdk=$env:HYDRO_WINDOWS_SDK_DIR
  if(!$vc -or !$sdk){ throw '找不到 cl.exe：请在 VS x64 开发者终端运行，或设置 HYDRO_MSVC_DIR 与 HYDRO_WINDOWS_SDK_DIR。' }
  $inc="$sdk\Include\10.0.26100.0"
  $env:Path="$vc\bin\Hostx64\x64;$sdk\bin\10.0.26100.0\x64;$env:Path"
  $env:INCLUDE="$vc\include;$inc\ucrt;$inc\shared;$inc\um;$inc\winrt"
  $env:LIB="$vc\lib\x64;$sdk\ucrt\x64;$sdk\um\x64"
}
cmake -G Ninja -S . -B build -DCMAKE_BUILD_TYPE=Release
if($LASTEXITCODE){exit 1}
cmake --build build

