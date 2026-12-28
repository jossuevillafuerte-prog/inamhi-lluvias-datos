param([string[]]$f)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime];$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime];$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime];$null=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$as=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Esperar($o,$t){$k=$as.MakeGenericMethod($t).Invoke($null,@($o));$k.Wait()|Out-Null;$k.Result}
$en=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('es-ES'))
[Console]::OutputEncoding=[Text.Encoding]::UTF8
foreach($x in $f){$s=Esperar ([Windows.Storage.StorageFile]::GetFileFromPathAsync((Resolve-Path $x).Path)) ([Windows.Storage.StorageFile]);$st=Esperar ($s.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType]);$d=Esperar ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($st)) ([Windows.Graphics.Imaging.BitmapDecoder]);$b=Esperar ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]);$r=Esperar ($en.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult]);"=== $x";foreach($l in $r.Lines){foreach($w in $l.Words){$b=$w.BoundingRect;"{0}`t{1}`t{2}`t{3}`t{4}" -f [int]$b.X,[int]$b.Y,[int]$b.Width,[int]$b.Height,$w.Text}}}
