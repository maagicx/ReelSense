"""Produce two transfer-ready scripts from the reviewed launcher and test fixtures."""
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
release = (here.parents[1] / "release.ps1").read_text()
common = (here / "common.ps1").read_text()
app = (here / "application.py").read_text()
app = app.replace("from cgroup_metrics import controller_metrics, resolve_controllers",
                  (here / "cgroup_metrics.py").read_text())
rollback = (here / "rollback.ps1").read_text()
get_image = release[release.index("function Get-ImageId"):release.index("function Wait-Healthy")]
cut = release[release.index('    if ($old) { Invoke-Engine tag $previous'):release.index('# Explicit tunnel recreation')]
# Retain the actual stop/rename/start, image tagging, removal and recovery statements.
# This historical rehearsal targets the pre-firewall 05bada5 image only.
cut = cut.replace(" + $guard + ", " + ").replace("$port $previousGuarded", "$port")
# Bind only to private loopback, force no restart and use synthetic smoke.
cut = cut.replace("""'-p',"127.0.0.1:${port}:8010",'--restart','unless-stopped',$candidate""",
                  """'--restart','no',$candidate""")
cut = cut[:cut.index('        if ($names -ccontains')] + '''        $null = Invoke-Client $new smoke
''' + cut[cut.index('        Invoke-Engine tag $candidate $image'):]
cut = cut.replace("        if ($Mode -eq 'Update') { Publish-Extractor $manifest }", "")
cut = cut.replace('    try {\n        if ($old)', '    $null = Get-LabId $new\n    try {\n        if ($old)')
cut = cut.replace("        Write-Host 'Cutover failed.", """        Write-Failure $_ $new "cutover/$fault"
        $script:diagnosticId = $old
        Write-Host 'Cutover failed.""")
assert '127.0.0.1:'  not in cut and 'reelsense-' not in cut and 'Get-LabId $new' in cut
rollback = rollback.replace('__CUTOVER__', cut.rstrip().removesuffix('}').rstrip()).replace('__GETIMAGE__', get_image)
if __name__ == "__main__":
    for case, port in [('Workload', 18341), ('Rollback', 18351)]:
        load = case == 'Workload'
        command = ('Invoke-Client $old workload | ForEach-Object { Log-Lab $_ }\n    Show-Metrics $old'
                   if load else 'Invoke-Rehearsal')
        prepare = '' if load else """$sourceImage = $base
    $originalTag = "${name}:original"
    $tags.Add($originalTag)
    $base = New-LabImage $originalTag 'original'"""
        result = (common.replace('__PREPARE__', prepare).replace('__CASE__', case).replace('__PORT__', str(port))
                  .replace('__APPLICATION__', app).replace('__ROLLBACK__', '' if load else rollback)
                  .replace('__RUN__', command))
        target = Path(sys.argv[1]) / f'ReelSense-{case}.ps1'
        target.write_bytes(result.replace('\n', '\r\n').encode('ascii'))
