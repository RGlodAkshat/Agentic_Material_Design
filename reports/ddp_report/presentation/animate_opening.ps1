$ErrorActionPreference = 'Stop'
$deckPath = Join-Path $PSScriptRoot 'DDP_Project_Presentation_Akshat_Kumar.pptx'
$app = New-Object -ComObject PowerPoint.Application
$deck = $null
try {
    $deck = $app.Presentations.Open($deckPath, 0, 0, 0)
    foreach ($slide in $deck.Slides) {
        $slide.SlideShowTransition.EntryEffect = 1793 # Native PowerPoint fade.
        $slide.SlideShowTransition.Duration = 0.35
        $slide.SlideShowTransition.AdvanceOnClick = -1
        $slide.SlideShowTransition.AdvanceOnTime = 0
        while ($slide.TimeLine.MainSequence.Count -gt 0) { $slide.TimeLine.MainSequence.Item(1).Delete() }
        $names = @('opening-motivation','opening-user-need','opening-compression-illustration','opening-design-limits')
        foreach ($shape in $slide.Shapes) {
            if ($shape.Name -notin $names) { continue }
            $effect = $slide.TimeLine.MainSequence.AddEffect($shape,10,0,3)
            $effect.Timing.Duration = 0.4
            $effect.Timing.TriggerDelayTime = 0.08
        }
    }
    $deck.Save()
    Write-Output 'Saved subtle transitions and named-shape fades; the slide 24 concept GIF animates in slide-show mode.'
} finally {
    if ($deck) { $deck.Close() }
    $app.Quit()
}
