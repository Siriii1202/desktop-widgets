$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$pythonw = Join-Path $project '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw)) {
    throw '请先安装项目的虚拟环境。'
}
$programs = [Environment]::GetFolderPath('Programs')
if (-not $programs) { throw '无法定位当前用户的开始菜单。' }
$shortcutPath = Join-Path $programs '桌面组件.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonw
$data = Join-Path $project '.local-data'
$shortcut.Arguments = '-X utf8 -m desktop_widgets --data-dir "' + $data + '"'
$shortcut.WorkingDirectory = $project
$shortcut.IconLocation = (Join-Path $project 'assets\desktop-widgets.ico') + ',0'
$shortcut.Description = '待办、便签、照片与日程'
$shortcut.WindowStyle = 7
$shortcut.Save()
if (-not (Test-Path -LiteralPath $shortcutPath)) { throw '开始菜单快捷方式未保存。' }
Write-Output ('已加入开始菜单：' + $shortcutPath)
