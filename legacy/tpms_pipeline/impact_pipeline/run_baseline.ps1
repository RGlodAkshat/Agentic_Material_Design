$abaqus = 'C:\Program Files\SIMULIA\Commands\abaqus.bat'
& $abaqus cae noGUI=run_impact.py -- params/solid_block_baseline.json
exit $LASTEXITCODE
