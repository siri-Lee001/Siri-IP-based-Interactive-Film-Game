<#
  build-game.ps1
  用途：把 story.json + ui.json 注入模板，生成可双击运行的 game.html。

  约定：
  - 从“项目目录”运行（目录内包含 story.json 与 assets/）
  - 生成输出：projectDir\game.html
  - ui.json 可选：若不存在则使用 Skill 内置 ui.default.json
#>

param(
  [Parameter(Mandatory = $true)]
  [string]$ProjectDir,

  [Parameter(Mandatory = $false)]
  [string]$UiConfigPath = ""
)

$ErrorActionPreference = "Stop"

function Read-Utf8([string]$p) {
  return [System.IO.File]::ReadAllText($p, [System.Text.Encoding]::UTF8)
}
function Write-Utf8([string]$p, [string]$content) {
  [System.IO.File]::WriteAllText($p, $content, [System.Text.Encoding]::UTF8)
}

if (!(Test-Path -LiteralPath $ProjectDir)) { throw "ProjectDir 不存在：$ProjectDir" }

$skillRoot = Split-Path -Parent $PSScriptRoot
$templatePath = Join-Path $skillRoot "templates\game.singlefile.template.html"
$defaultUiPath = Join-Path $PSScriptRoot "ui.default.json"

$storyPath = Join-Path $ProjectDir "story.json"
$outPath = Join-Path $ProjectDir "game.html"

if (!(Test-Path -LiteralPath $templatePath)) { throw "模板不存在：$templatePath" }
if (!(Test-Path -LiteralPath $storyPath)) { throw "story.json 不存在：$storyPath" }

$uiPath = $UiConfigPath
if ([string]::IsNullOrWhiteSpace($uiPath)) { $uiPath = (Join-Path $ProjectDir "ui.json") }
if (!(Test-Path -LiteralPath $uiPath)) { $uiPath = $defaultUiPath }

$template = Read-Utf8 $templatePath
$storyJson = Read-Utf8 $storyPath
$uiJson = Read-Utf8 $uiPath

$story = $storyJson | ConvertFrom-Json
$ui = $uiJson | ConvertFrom-Json

$title = [string]$story.meta.title
$tagline = [string]$story.meta.tagline
$synopsis = [string]$story.meta.synopsis

$html = $template.Replace('__TITLE__', $title)
$html = $html.Replace('__TAGLINE__', $tagline)
$html = $html.Replace('__SYNOPSIS__', $synopsis)
$html = $html.Replace('__STORY_JSON__', $storyJson)
$html = $html.Replace('__UI_CONFIG_JSON__', $uiJson)

Write-Utf8 $outPath $html
Write-Host "Generated: $outPath"
