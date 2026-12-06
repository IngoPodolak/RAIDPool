using System;
using System.Collections.Concurrent;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;

namespace RAIDPoolApp
{
    /// <summary>Symbole so, wie Windows sie für einen Dateityp zeigt (installierte Programme, Ordner).</summary>
    public static class ShellIcons
    {
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        struct SHFILEINFO { public IntPtr hIcon; public int iIcon; public uint dwAttributes; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] public string szDisplayName; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 80)] public string szTypeName; }
        [DllImport("shell32.dll", CharSet = CharSet.Unicode)] static extern IntPtr SHGetFileInfo(string path, uint attr, ref SHFILEINFO info, uint size, uint flags);
        [DllImport("shell32.dll")] static extern int SHGetImageList(int list, ref Guid iid, out IntPtr ppv);
        [DllImport("comctl32.dll")] static extern IntPtr ImageList_GetIcon(IntPtr himl, int i, uint flags);
        [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr h);
        const uint SHGFI_SYSICONINDEX = 0x4000, SHGFI_USEFILEATTRIBUTES = 0x10, FILE_ATTRIBUTE_NORMAL = 0x80, FILE_ATTRIBUTE_DIRECTORY = 0x10;
        static readonly ConcurrentDictionary<string, byte[]> cache = new ConcurrentDictionary<string, byte[]>();

        /// <summary>Symbol eines echten Ordners/Laufwerks (Desktop, Downloads, C:, Netzlaufwerk …) – genau wie im Explorer.</summary>
        public static byte[] PngForPath(string path, int size)
        {
            if (string.IsNullOrEmpty(path)) return null;
            string key = "p:" + path.ToLowerInvariant() + "|" + size;
            if (cache.TryGetValue(key, out var b)) return b;
            try
            {
                var fi = new SHFILEINFO();
                if (SHGetFileInfo(path, 0, ref fi, (uint)Marshal.SizeOf(fi), SHGFI_SYSICONINDEX) == IntPtr.Zero) return null;
                b = FromIndex(fi.iIcon, size);
                if (b != null) cache[key] = b;
                return b;
            }
            catch { return null; }
        }

        static byte[] FromIndex(int index, int size)
        {
            int list = size <= 16 ? 1 : size <= 32 ? 0 : size <= 48 ? 2 : 4;
            var iid = new Guid("46EB5926-582E-4017-9FDF-E8998DAA0950");   // IImageList
            if (SHGetImageList(list, ref iid, out var himl) != 0 || himl == IntPtr.Zero) return null;
            IntPtr h = ImageList_GetIcon(himl, index, 0x1 /* ILD_TRANSPARENT */);
            if (h == IntPtr.Zero) return null;
            try
            {
                using var ico = Icon.FromHandle(h);
                using var bmp = ico.ToBitmap();
                using var ms = new MemoryStream();
                bmp.Save(ms, ImageFormat.Png);
                return ms.ToArray();
            }
            finally { DestroyIcon(h); }
        }

        public static byte[] Png(string ext, int size)
        {
            ext = (ext ?? "").ToLowerInvariant();
            if (ext.Length > 16 || ext.IndexOfAny(new[] { '\\', '/', ':' }) >= 0) ext = ".";
            string key = ext + "|" + size;
            if (cache.TryGetValue(key, out var b)) return b;
            try
            {
                bool dir = ext == "folder";
                var fi = new SHFILEINFO();
                SHGetFileInfo(dir ? "Ordner" : "datei" + (ext == "." ? "" : ext), dir ? FILE_ATTRIBUTE_DIRECTORY : FILE_ATTRIBUTE_NORMAL, ref fi, (uint)Marshal.SizeOf(fi), SHGFI_SYSICONINDEX | SHGFI_USEFILEATTRIBUTES);
                // SHIL_SMALL=1 (16), SHIL_LARGE=0 (32), SHIL_EXTRALARGE=2 (48), SHIL_JUMBO=4 (256)
                int list = size <= 16 ? 1 : size <= 32 ? 0 : size <= 48 ? 2 : 4;
                var iid = new Guid("46EB5926-582E-4017-9FDF-E8998DAA0950");   // IImageList
                if (SHGetImageList(list, ref iid, out var himl) != 0 || himl == IntPtr.Zero) return null;
                IntPtr h = ImageList_GetIcon(himl, fi.iIcon, 0x1 /* ILD_TRANSPARENT */);
                if (h == IntPtr.Zero) return null;
                try
                {
                    using var ico = Icon.FromHandle(h);
                    using var bmp = ico.ToBitmap();
                    using var ms = new MemoryStream();
                    bmp.Save(ms, ImageFormat.Png);
                    b = ms.ToArray();
                }
                finally { DestroyIcon(h); }
                cache[key] = b;
                return b;
            }
            catch { return null; }
        }
    }
}
