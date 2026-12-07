$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$MaterialRoot = Join-Path $ProjectRoot 'tmp/materials'
$Scenes = Get-Content -LiteralPath (Join-Path $MaterialRoot 'narration.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$Speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
$EnglishVoice = $Speaker.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -eq 'en-US' } | Select-Object -First 1
if (-not $EnglishVoice) { throw 'An installed English Windows voice is required for this optional local narration step.' }
$Speaker.SelectVoice($EnglishVoice.VoiceInfo.Name)
$Speaker.Rate = 0
try {
    for ($SceneIndex = 0; $SceneIndex -lt $Scenes.Count; $SceneIndex++) {
        $WavePath = Join-Path $MaterialRoot ('scene-{0:D2}.wav' -f $SceneIndex)
        $Speaker.SetOutputToWaveFile($WavePath)
        $Speaker.Speak([string]$Scenes[$SceneIndex].narration)
        $Speaker.SetOutputToNull()
    }
} finally { $Speaker.Dispose() }
Write-Output ('Created {0} local English narration clips.' -f $Scenes.Count)
