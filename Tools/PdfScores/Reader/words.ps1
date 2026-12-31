# Reads the printed words of page pictures with the text recognizer that is part of Windows. One JSON line for each picture.
param([Parameter(ValueFromRemainingArguments)][string[]]$Pictures)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$task = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Wait-For($Operation, $Type) { $t = $task.MakeGenericMethod($Type).Invoke($null, @($Operation)); $null = $t.Wait(-1); $t.Result }
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { exit 3 }
[Console]::OutputEncoding = [Text.Encoding]::UTF8
foreach ($p in $Pictures) {
	$file = Wait-For ([Windows.Storage.StorageFile]::GetFileFromPathAsync((Resolve-Path -LiteralPath $p).Path)) ([Windows.Storage.StorageFile])
	$stream = Wait-For ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
	$decoder = Wait-For ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
	$bitmap = Wait-For ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
	$found = Wait-For ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
	$lines = @(foreach ($line in $found.Lines) { ,@(foreach ($w in $line.Words) { $r = $w.BoundingRect; ,@($w.Text, [int]$r.X, [int]$r.Y, [int]($r.X + $r.Width), [int]($r.Y + $r.Height)) }) })
	ConvertTo-Json -InputObject @{ limit = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension; lines = $lines } -Depth 6 -Compress
	$stream.Dispose()
}
