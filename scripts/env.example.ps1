# 环境变量配置示例（请复制为本地私有副本并按实际安装位置修改，切勿提交真实密钥！）

# .NET 10 SDK（如使用系统全局安装可省略）
$env:DOTNET_ROOT     = "D:\toolchain\dotnet"
$env:NUGET_PACKAGES  = "D:\toolchain\dotnet\.nuget\packages"
$env:DOTNET_CLI_HOME = "D:\toolchain\dotnet\.home"

# JDK 17 与 Android SDK（Android ARM64 APK 构建必需）
$env:JAVA_HOME       = "D:\toolchain\jdk-17"
$env:ANDROID_HOME    = "D:\toolchain\android-sdk"
$env:PATH            = "$env:DOTNET_ROOT;$env:JAVA_HOME\bin;$env:ANDROID_HOME\build-tools\34.0.0;$env:PATH"

# 可选：Gemini API Key（仅运行 tools/translate_sotn.py 时需要，多 Key 用逗号分隔）
# $env:GEMINI_API_KEY = "YOUR_API_KEY_HERE"
