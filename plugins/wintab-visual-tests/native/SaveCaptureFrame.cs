using System;
using System.Diagnostics;
using System.IO;
using System.Threading;
using Windows.Foundation;
using Windows.Graphics.DirectX.Direct3D11;
using Windows.Graphics.Imaging;
using Windows.Storage.Streams;

public static class SaveCaptureFrame
{
    public static void WritePng(object capturedSurface, string path)
    {
        var surface = (IDirect3DSurface)capturedSurface;
        using (var bitmap = Read(SoftwareBitmap.CreateCopyFromSurfaceAsync(surface, BitmapAlphaMode.Ignore)))
        using (var memory = new InMemoryRandomAccessStream())
        {
            var encoder = Read(BitmapEncoder.CreateAsync(BitmapEncoder.PngEncoderId, memory));
            encoder.SetSoftwareBitmap(bitmap);
            var flush = encoder.FlushAsync();
            try { Wait(flush); flush.GetResults(); }
            finally { flush.Close(); }
            if (memory.Size == 0 || memory.Size > 32 * 1024 * 1024)
                throw new InvalidDataException("Captured PNG length is outside the expected range");
            var bytes = new byte[(int)memory.Size];
            using (var input = memory.GetInputStreamAt(0))
            using (var encoded = new DataReader(input))
            using (var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                if (Read(encoded.LoadAsync((uint)bytes.Length)) != bytes.Length)
                    throw new EndOfStreamException("PNG stream ended early");
                encoded.ReadBytes(bytes);
                file.Write(bytes, 0, bytes.Length);
            }
        }
    }

    private static T Read<T>(IAsyncOperation<T> operation)
    {
        try { Wait(operation); return operation.GetResults(); }
        finally { operation.Close(); }
    }

    private static void Wait(IAsyncInfo operation)
    {
        var timer = Stopwatch.StartNew();
        while (operation.Status == AsyncStatus.Started)
        {
            if (timer.ElapsedMilliseconds >= 6000)
            {
                operation.Cancel();
                throw new TimeoutException("Timed out exporting the captured frame");
            }
            Thread.Sleep(20);
        }
    }
}
