# ZAPRET v2 — интерактивное меню. Две зоны: список стратегий и панель команд.
# Tab — переключить зону. Перерисовка без мерцания. Токен пишет в %ZP_OUT%.
$ErrorActionPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::GetEncoding(866) } catch {}

$cur   = $env:ZP_CUR;   if (-not $cur)   { $cur   = '(не запущено)' }
$ip    = $env:ZP_IP;    if (-not $ip)    { $ip    = '?' }
$last  = $env:ZP_LAST;  if (-not $last)  { $last  = '-' }
$brand = $env:ZP_BRAND; if (-not $brand) { $brand = 'MY DPI BYPASS' }

$all = @(
  @{ t='bc';        l='ALT12-v2'    },
  @{ t='alt12';     l='ALT12'       },
  @{ t='autopick';  l='Авто-подбор' },
  @{ t='general';   l='general'     },
  @{ t='alt';       l='ALT'         },
  @{ t='alt2';      l='ALT2'        },
  @{ t='alt3';      l='ALT3'        },
  @{ t='alt4';      l='ALT4'        },
  @{ t='alt6';      l='ALT6'        },
  @{ t='alt7';      l='ALT7'        },
  @{ t='alt8';      l='ALT8'        },
  @{ t='alt9';      l='ALT9'        },
  @{ t='alt10';     l='ALT10'       },
  @{ t='alt11';     l='ALT11'       },
  @{ t='auto';      l='AUTO'        },
  @{ t='autoalt';   l='AUTO-ALT'    },
  @{ t='autoalt2';  l='AUTO-ALT2'   },
  @{ t='autoalt3';  l='AUTO-ALT3'   },
  @{ t='simple';    l='SIMPLE'      },
  @{ t='simplealt'; l='SIMPLE-ALT'  },
  @{ t='simplealt2';l='SIMPLE-ALT2' }
)

$cmds = @(
  @{ t='test';    l='Тест' },
  @{ t='testall'; l='Тест всех' },
  @{ t='diag';    l='Диагностика' },
  @{ t='addsite'; l='+Сайт' },
  @{ t='ip';      l='IP-фильтр' },
  @{ t='update';  l='Обновить' },
  @{ t='cache';   l='Кэш Discord' },
  @{ t='stop';    l='Стоп' },
  @{ t='exit';    l='Выход' }
)

$bar = ('-' * 56)
$vh = 10
$count = $all.Count
$ccount = $cmds.Count
$percol = 5
$firstFrame = $true

function Eol {
  $n = [Console]::WindowWidth - [Console]::CursorLeft - 1
  if ($n -gt 0) { [Console]::Write(' ' * $n) }
  [Console]::WriteLine()
}
function WL($text, $fg) {
  if ($fg) { Write-Host $text -ForegroundColor $fg -NoNewline } else { Write-Host $text -NoNewline }
  Eol
}

function Render($zone, $sel, $top, $cmdSel) {
  if ($firstFrame) { [Console]::Clear(); [Console]::CursorVisible = $false; $script:firstFrame = $false }
  else { [Console]::SetCursorPosition(0, 0) }

  WL '' $null
  WL '      /\___/\' 'Yellow'
  Write-Host '     (  o o  )   ' -ForegroundColor Yellow -NoNewline; Write-Host $brand -ForegroundColor Cyan -NoNewline; Eol
  Write-Host '     (   w   )   ' -ForegroundColor Yellow -NoNewline; Write-Host 'zapret v2  -  by LoST202' -ForegroundColor DarkGray -NoNewline; Eol
  WL '      (")_(")' 'Yellow'
  WL "  $bar" 'DarkGray'
  Write-Host '   Стратегия: ' -NoNewline; Write-Host $cur -ForegroundColor Green -NoNewline
  Write-Host '    IP-фильтр: ' -NoNewline
  if ($ip -eq 'ВКЛ') { Write-Host $ip -ForegroundColor Green -NoNewline } else { Write-Host $ip -ForegroundColor Yellow -NoNewline }
  Eol
  WL "   Последняя рабочая: $last" 'Gray'
  WL "  $bar" 'DarkGray'
  if ($zone -eq 'list') { WL '   Стрелки - стратегия,  Tab - команды,  Enter - выбрать' 'DarkGray' }
  else                  { WL '   Стрелки - команда,  Tab - к списку,  Enter - выполнить' 'DarkGray' }
  WL '' $null

  if ($top -gt 0) { WL '       . . .' 'DarkGray' } else { WL '' $null }
  $bottom = [Math]::Min($top + $vh, $count)
  for ($i = $top; $i -lt $bottom; $i++) {
    $txt = ('  ' + $all[$i].l).PadRight(40)
    if ($i -eq $sel) {
      if ($zone -eq 'list') { Write-Host (' >' + $txt) -ForegroundColor Black -BackgroundColor Gray -NoNewline; Eol }
      else                  { Write-Host (' >' + $txt) -ForegroundColor White -NoNewline; Eol }
    } else {
      Write-Host ('  ' + $txt) -ForegroundColor Gray -NoNewline; Eol
    }
  }
  if ($bottom -lt $count) { WL '       . . .' 'DarkGray' } else { WL '' $null }

  WL "  $bar" 'DarkGray'
  if ($zone -eq 'cmd') { WL '   Команды:  (Tab - назад к стратегиям)' 'White' }
  else                 { WL '   Команды:  (Tab - перейти)' 'DarkGray' }
  for ($r = 0; $r -lt 2; $r++) {
    Write-Host '  ' -NoNewline
    for ($j = 0; $j -lt $percol; $j++) {
      $idx = $r * $percol + $j
      if ($idx -ge $ccount) { break }
      $cell = ' ' + ([string]$cmds[$idx].l).PadRight(11)
      if ($zone -eq 'cmd' -and $idx -eq $cmdSel) {
        Write-Host $cell -ForegroundColor Black -BackgroundColor DarkCyan -NoNewline
      } else {
        Write-Host $cell -ForegroundColor DarkCyan -NoNewline
      }
    }
    Eol
  }
}

$result = ''
$zone = 'list'
$sel = 0
$top = 0
$cmdSel = 0
try {
  while ($true) {
    if ($sel -lt $top) { $top = $sel }
    if ($sel -ge $top + $vh) { $top = $sel - $vh + 1 }
    $maxtop = [Math]::Max(0, $count - $vh)
    if ($top -gt $maxtop) { $top = $maxtop }
    if ($top -lt 0) { $top = 0 }

    Render $zone $sel $top $cmdSel

    $k = [Console]::ReadKey($true)
    $key = $k.Key.ToString()

    if ($key -eq 'Tab') { if ($zone -eq 'list') { $zone = 'cmd' } else { $zone = 'list' }; continue }

    if ($zone -eq 'list') {
      if ($key -eq 'UpArrow')   { $sel = ($sel - 1 + $count) % $count; continue }
      if ($key -eq 'DownArrow') { if ($sel -lt $count - 1) { $sel++ } else { $zone = 'cmd'; $cmdSel = 0 }; continue }
      if ($key -eq 'PageUp')    { $sel = [Math]::Max(0, $sel - $vh); continue }
      if ($key -eq 'PageDown')  { $sel = [Math]::Min($count - 1, $sel + $vh); continue }
      if ($key -eq 'Home')      { $sel = 0; continue }
      if ($key -eq 'End')       { $sel = $count - 1; continue }
      if ($key -eq 'Enter')     { $result = $all[$sel].t; break }
    } else {
      if ($key -eq 'LeftArrow')  { $cmdSel = ($cmdSel - 1 + $ccount) % $ccount; continue }
      if ($key -eq 'RightArrow') { $cmdSel = ($cmdSel + 1) % $ccount; continue }
      if ($key -eq 'DownArrow')  { $cmdSel = ($cmdSel + 1) % $ccount; continue }
      if ($key -eq 'UpArrow')    { if ($cmdSel -ge $percol) { $cmdSel -= $percol } else { $zone = 'list' }; continue }
      if ($key -eq 'Enter')      { $result = $cmds[$cmdSel].t; break }
    }

    if ($key -eq 'Escape') { $result = 'exit'; break }

    $c = ([string]$k.KeyChar).ToLower()
    if ($c -eq 't') { $result = 'test';    break }
    if ($c -eq 'f') { $result = 'testall'; break }
    if ($c -eq 'd') { $result = 'diag';    break }
    if ($c -eq 'a') { $result = 'addsite'; break }
    if ($c -eq 'i') { $result = 'ip';      break }
    if ($c -eq 'u') { $result = 'update';  break }
    if ($c -eq 'c') { $result = 'cache';   break }
    if ($c -eq 's') { $result = 'stop';    break }
    if ($c -eq '0') { $result = 'exit';    break }
  }
}
finally {
  [Console]::CursorVisible = $true
  [Console]::WriteLine()
}

$outf = $env:ZP_OUT
if (-not $outf) { $outf = Join-Path $env:TEMP 'zpsel.txt' }
Set-Content -LiteralPath $outf -Value $result -Encoding ascii
