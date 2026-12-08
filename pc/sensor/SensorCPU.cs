// Cada 2 s lee la temperatura del procesador y los ventiladores de la placa y los deja en memoria compartida para el panel.
// 0: temperatura (double), 8: hora (ticks), 16: largo del texto (int), 20: "nombre|rpm|porcentaje" por linea, en UTF-8
// Si max_fans.py tiene puesta su marca (una hora que se renueva cada segundo), pone los ventiladores de la placa al 100 %.
// En cuanto la marca falta o se queda vieja, los devuelve a su modo anterior. No acepta ninguna otra orden.
using System; using System.Collections.Generic; using System.Globalization; using System.IO.MemoryMappedFiles; using System.Runtime.InteropServices; using System.Security.AccessControl; using System.Security.Principal; using System.Text; using System.Threading;
using LibreHardwareMonitor.Hardware;
static class P {
  const int TAM = 2048;
  [DllImport("kernel32", CharSet = CharSet.Unicode)] static extern IntPtr OpenFileMapping(int acceso, bool hereda, string nombre);
  [DllImport("kernel32")] static extern IntPtr MapViewOfFile(IntPtr h, int acceso, int a, int b, IntPtr n);
  [DllImport("kernel32")] static extern bool UnmapViewOfFile(IntPtr p);
  [DllImport("kernel32")] static extern bool CloseHandle(IntPtr h);
  static bool Tope() {
    IntPtr h = OpenFileMapping(4, false, @"Local\SidedeskMaxFans2"); if (h == IntPtr.Zero) return false;
    try { IntPtr p = MapViewOfFile(h, 4, 0, 0, (IntPtr)8); if (p == IntPtr.Zero) return false;
      try { return Math.Abs(DateTime.UtcNow.Ticks - Marshal.ReadInt64(p)) < 8 * TimeSpan.TicksPerSecond; } finally { UnmapViewOfFile(p); }
    } finally { CloseHandle(h); }
  }
  static string N(float? v) { return v.HasValue ? Math.Round(v.Value).ToString(CultureInfo.InvariantCulture) : ""; }
  static void Main() {
    bool solo; using (new Mutex(true, @"Local\SidedeskSensor", out solo)) {
      if (!solo) return;
      var s = new MemoryMappedFileSecurity();
      s.AddAccessRule(new AccessRule<MemoryMappedFileRights>(new SecurityIdentifier(WellKnownSidType.BuiltinUsersSid, null), MemoryMappedFileRights.Read, AccessControlType.Allow));
      s.AddAccessRule(new AccessRule<MemoryMappedFileRights>(WindowsIdentity.GetCurrent().User, MemoryMappedFileRights.FullControl, AccessControlType.Allow));
      var mandados = new List<ISensor>();
      using (var m = MemoryMappedFile.CreateNew(@"Local\SidedeskCPU", TAM, MemoryMappedFileAccess.ReadWrite, MemoryMappedFileOptions.None, s, System.IO.HandleInheritability.None))
      using (var v = m.CreateViewAccessor()) {
        var c = new Computer { IsCpuEnabled = true, IsMotherboardEnabled = true }; c.Open(); ISensor t = null;
        try { while (true) {
          bool tope = Tope(); var b = new StringBuilder();
          if (!tope && mandados.Count > 0) { foreach (var k in mandados) k.Control.SetDefault(); mandados.Clear(); }
          foreach (var h in c.Hardware) { h.Update();
            if (h.HardwareType == HardwareType.Cpu && t == null) foreach (var x in h.Sensors) if (x.SensorType == SensorType.Temperature && (t == null || x.Name.Contains("Tctl"))) t = x;
            foreach (var p in h.SubHardware) { p.Update();
              foreach (var f in p.Sensors) if (f.SensorType == SensorType.Fan) {
                ISensor k = null; foreach (var y in p.Sensors) if (y.SensorType == SensorType.Control && y.Index == f.Index) k = y;
                if (tope && k != null && k.Control != null) {
                  if (!mandados.Contains(k)) { if (f.Value.HasValue && f.Value.Value > 0) { mandados.Add(k); k.Control.SetSoftware(100); } }
                  else if (!k.Value.HasValue || k.Value.Value < 99) { k.Control.SetDefault(); k.Control.SetSoftware(100); }   // p. ej. al volver de suspender
                }
                b.Append(f.Name).Append('|').Append(N(f.Value)).Append('|').Append(k == null ? "" : N(k.Value)).Append('\n'); } } }
          var d = Encoding.UTF8.GetBytes(b.ToString()); int n = Math.Min(d.Length, TAM - 20);
          v.Write(0, t != null && t.Value.HasValue ? (double)t.Value.Value : 0.0);
          v.WriteArray(20, d, 0, n); v.Write(16, n); v.Write(8, DateTime.UtcNow.Ticks);
          Thread.Sleep(2000);
        } } finally { foreach (var k in mandados) k.Control.SetDefault(); c.Close(); }
      } } } }
