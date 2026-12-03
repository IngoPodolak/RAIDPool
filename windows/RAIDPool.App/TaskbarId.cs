using System;
using System.Runtime.InteropServices;

namespace RAIDPoolApp
{
    /// <summary>Eigene Taskleisten-Identität je Fenster: RAIDPool (Verwaltung) und Dateimanager gruppieren und
    /// lassen sich getrennt anheften – mit eigenem Symbol und eigenem Startbefehl.</summary>
    public static class TaskbarId
    {
        public const string App = "RAIDPool.App", Files = "RAIDPool.Files";

        [DllImport("shell32.dll")] static extern int SetCurrentProcessExplicitAppUserModelID([MarshalAs(UnmanagedType.LPWStr)] string id);
        [DllImport("shell32.dll")] static extern int SHGetPropertyStoreForWindow(IntPtr hwnd, ref Guid iid, [MarshalAs(UnmanagedType.Interface)] out IPropertyStore ps);

        [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IPropertyStore
        {
            int GetCount(out uint c);
            int GetAt(uint i, out PropKey k);
            int GetValue(ref PropKey k, out PropVariant v);
            int SetValue(ref PropKey k, ref PropVariant v);
            int Commit();
        }

        [StructLayout(LayoutKind.Sequential, Pack = 4)]
        struct PropKey { public Guid fmtid; public uint pid; public PropKey(Guid g, uint p) { fmtid = g; pid = p; } }

        [StructLayout(LayoutKind.Explicit)]
        struct PropVariant
        {
            [FieldOffset(0)] public ushort vt;
            [FieldOffset(8)] public IntPtr p;
            public static PropVariant Str(string s) => new PropVariant { vt = 31 /* VT_LPWSTR */, p = Marshal.StringToCoTaskMemUni(s) };
        }
        [DllImport("ole32.dll")] static extern int PropVariantClear(ref PropVariant v);

        static readonly Guid AUMID = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");

        public static void Process() { try { SetCurrentProcessExplicitAppUserModelID(App); } catch { } }

        public static void Apply(IntPtr hwnd, bool files)
        {
            try
            {
                var iid = typeof(IPropertyStore).GUID;
                if (SHGetPropertyStoreForWindow(hwnd, ref iid, out var ps) != 0 || ps == null) return;
                void Set(uint pid, string val)
                {
                    var k = new PropKey(AUMID, pid); var v = PropVariant.Str(val);
                    try { ps.SetValue(ref k, ref v); } finally { PropVariantClear(ref v); }
                }
                string exe = AppMain.Exe;
                // Startbefehl/Symbol/Name zuerst, die ID zuletzt (so verlangt es Windows)
                Set(2, $"\"{exe}\" {(files ? "--files" : "--new-window")}");
                Set(3, files ? System.IO.Path.Combine(AppContext.BaseDirectory, "files.ico") : exe + ",0");
                Set(4, files ? "RAIDPool Dateimanager" : "RAIDPool");
                Set(5, files ? Files : App);
                ps.Commit();
                Marshal.ReleaseComObject(ps);
            }
            catch { }
        }
    }
}
