$ErrorActionPreference = 'Stop'
$deckRoot = $PSScriptRoot
$deckPath = Join-Path $deckRoot 'DDP_Project_Presentation_Akshat_Kumar.pptx'
$pdfPath = Join-Path $deckRoot 'DDP_Project_Presentation_Akshat_Kumar.pdf'
$qaPath = Join-Path $deckRoot 'qa'
New-Item -ItemType Directory -Path $qaPath -Force | Out-Null
$powerpoint = $null
$presentation = $null
try {
    $powerpoint = New-Object -ComObject PowerPoint.Application
    $powerpoint.DisplayAlerts = 1
    $presentation = $powerpoint.Presentations.Open($deckPath, -1, 0, 0)
    $presentation.SaveAs($pdfPath, 32)
    foreach ($slide in $presentation.Slides) {
        $imagePath = Join-Path $qaPath ('slide-{0:D2}.png' -f $slide.SlideIndex)
        $slide.Export($imagePath, 'PNG', 1600, 900)
    }
    Write-Output ('Rendered {0} slides and PDF using Microsoft PowerPoint.' -f $presentation.Slides.Count)
} finally {
    if ($presentation) { $presentation.Close() }
    if ($powerpoint) { $powerpoint.Quit() }
}
