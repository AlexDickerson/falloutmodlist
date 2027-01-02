using Mutagen.Bethesda.Fallout4;
using Mutagen.Bethesda.Plugins;
using Mutagen.Bethesda.Plugins.Records;
var dir = args[0];
var w = new StreamWriter(args[1]);
foreach (var f in args.Skip(2)) {
  try {
    var m = Fallout4Mod.CreateFromBinary(new ModPath(ModKey.FromFileName(f), dir+"/"+f), Fallout4Release.Fallout4);
    foreach (var r in m.EnumerateMajorRecords()) {
      var l = r.EnumerateFormLinks().Where(x=>!x.FormKey.IsNull).Select(x=>$"{x.FormKey.ModKey.FileName.String.ToLowerInvariant()}:{x.FormKey.ID:X6}");
      w.WriteLine($"{f}\t{r.FormKey.ModKey.FileName.String.ToLowerInvariant()}:{r.FormKey.ID:X6}\t{string.Join("|",l)}");
    }
  } catch (Exception e) { Console.WriteLine($"FAIL {f}: {e.Message.Split('\n')[0]}"); var x=e; while(x!=null){Console.WriteLine("  "+x.Message.Split('\n')[0]); x=x.InnerException;} }
}
w.Close();
