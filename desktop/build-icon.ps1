# Generate Windows icon frames from the same artwork used by the PICO launcher.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$source = Join-Path $PSScriptRoot '../app/src/main/res/mipmap-xxxhdpi/ic_spatial_launcher.png'
Copy-Item $source "$PSScriptRoot/build/ui/companion.png"
$image = [Drawing.Image]::FromFile($source)
try {
    $sizes = 16,20,24,32,40,48,64,96,128,256
    $writer = [IO.BinaryWriter]::new([IO.File]::Create("$PSScriptRoot/build/companion.ico"))
    try {
        $writer.Write([uint16]0)
        $writer.Write([uint16]1)
        $writer.Write([uint16]$sizes.Count)
        $offset = 6 + 16 * $sizes.Count
        foreach ($size in $sizes) {
            $frame = [Drawing.Bitmap]::new($size, $size)
            $graphics = [Drawing.Graphics]::FromImage($frame)
            $png = [IO.MemoryStream]::new()
            try {
                $graphics.InterpolationMode = 'HighQualityBicubic'
                $graphics.PixelOffsetMode = 'Half'
                $graphics.DrawImage($image, 0, 0, $size, $size)
                $frame.Save($png, [Drawing.Imaging.ImageFormat]::Png)
                # ICO directory entries use zero for a 256-pixel dimension.
                $writer.Write([byte]($size % 256))
                $writer.Write([byte]($size % 256))
                $writer.Write([uint16]0)
                $writer.Write([uint16]1)
                $writer.Write([uint16]32)
                $writer.Write([uint32]$png.Length)
                $writer.Write([uint32]$offset)
                $next = $writer.BaseStream.Position
                $writer.BaseStream.Position = $offset
                $writer.Write($png.ToArray())
                $offset += $png.Length
                $writer.BaseStream.Position = $next
            } finally {
                $png.Dispose()
                $graphics.Dispose()
                $frame.Dispose()
            }
        }
    } finally { $writer.Dispose() }
} finally { $image.Dispose() }
