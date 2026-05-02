using System.Diagnostics;
using System.Globalization;
using System.Windows.Forms;

namespace AdvancedLatticeSolidWorksAddin
{
    internal static class LatticeBridge
    {
        public static string Generate(string inputStl, string outputStl, AddinSettings settings)
        {
            string? structure = Prompt("Yapı türü:", settings.Structure,
                "Gyroid, SchwarzP, Diamond, Neovius, Lidinoid");
            if (structure == null) return "";

            string? density = Prompt("Yoğunluk (%):", settings.Density.ToString(CultureInfo.InvariantCulture));
            if (density == null) return "";

            string? cellSize = Prompt("Hücre boyutu (mm):", settings.CellSize.ToString(CultureInfo.InvariantCulture));
            if (cellSize == null) return "";

            string? family = Prompt("Aile (tpms / lattice / auxetic):", settings.Family);
            if (family == null) return "";

            string args = string.Join(" ",
                Quote(settings.BridgeScript),
                "--input",    Quote(inputStl),
                "--output",   Quote(outputStl),
                "--family",   family,
                "--structure", Quote(structure),
                "--density",  density,
                "--cell",     cellSize,
                "--mesh",     settings.Mesh.ToString(),
                "--json");

            using var process = new System.Diagnostics.Process();
            process.StartInfo = new ProcessStartInfo
            {
                FileName               = settings.PythonExe,
                Arguments              = args,
                UseShellExecute        = false,
                RedirectStandardOutput = true,
                RedirectStandardError  = true,
                CreateNoWindow         = true,
            };

            process.Start();
            string stdout = process.StandardOutput.ReadToEnd();
            string stderr = process.StandardError.ReadToEnd();
            process.WaitForExit();

            if (process.ExitCode != 0)
                throw new System.InvalidOperationException(
                    stderr.Length > 0 ? stderr : stdout);

            return stdout;
        }

        private static string? Prompt(string label, string defaultValue, string hint = "")
        {
            int formHeight = hint.Length > 0 ? 175 : 150;
            var form      = new Form
            {
                Text = "LatticeDesigner", Width = 420, Height = formHeight,
                FormBorderStyle = FormBorderStyle.FixedDialog,
                StartPosition   = FormStartPosition.CenterScreen,
                MaximizeBox = false, MinimizeBox = false,
            };
            var lbl = new Label
            {
                Text   = label + (hint.Length > 0 ? $"\n({hint})" : ""),
                Left   = 12, Top = 10, Width = 390,
                Height = hint.Length > 0 ? 40 : 20,
            };
            var txt       = new TextBox { Text = defaultValue, Left = 12, Top = lbl.Bottom + 6, Width = 390 };
            var btnOk     = new Button  { Text = "Tamam",  DialogResult = DialogResult.OK,     Left = 222, Top = txt.Bottom + 10, Width = 80 };
            var btnCancel = new Button  { Text = "İptal",  DialogResult = DialogResult.Cancel, Left = 316, Top = txt.Bottom + 10, Width = 80 };
            form.Controls.AddRange(new Control[] { lbl, txt, btnOk, btnCancel });
            form.AcceptButton = btnOk;
            form.CancelButton = btnCancel;
            return form.ShowDialog() == DialogResult.OK ? txt.Text.Trim() : null;
        }

        private static string Quote(string v) => "\"" + v.Replace("\"", "\\\"") + "\"";
    }
}
