$ErrorActionPreference = 'Stop'
$deckPath = Join-Path $PSScriptRoot 'DDP_Project_Presentation_Akshat_Kumar.pptx'
$app = New-Object -ComObject PowerPoint.Application
$deck = $null
try {
 $deck = $app.Presentations.Open($deckPath, -1, 0, 0)
 $issues = @()
 foreach ($slide in $deck.Slides) {
  foreach ($shape in $slide.Shapes) {
   if ($shape.HasTextFrame -eq -1 -and $shape.TextFrame.HasText -eq -1) {
    $range = $shape.TextFrame.TextRange
    $bottom = $range.BoundTop + $range.BoundHeight
    if ($bottom -gt ($shape.Top + $shape.Height + 2)) {
      $issues += [pscustomobject]@{slide=$slide.SlideIndex; shape=$shape.Name; overflow_points=[math]::Round($bottom-($shape.Top+$shape.Height),1); text=$range.Text.Substring(0,[math]::Min(100,$range.Text.Length))}
    }
   }
  }
 }
 ConvertTo-Json -InputObject @($issues) -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $PSScriptRoot 'qa/text-overflow.json')
 $issues | Format-Table -AutoSize
 Write-Output ('Overflow warnings: ' + $issues.Count)
} finally {if ($deck) {$deck.Close()}; $app.Quit()}
