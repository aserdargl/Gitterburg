using Microsoft.Win32;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;
using SolidWorks.Interop.swpublished;
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace AdvancedLatticeSolidWorksAddin
{
    [ComVisible(true)]
    [Guid("8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0")]
    [ClassInterface(ClassInterfaceType.AutoDispatch)]
    public class SolidWorksAddin : ISwAddin
    {
        private ISldWorks? _swApp;
        private ICommandManager? _cmdMgr;
        private int _addinCookie;
        private ICommandGroup? _cmdGroup;

        private const string AddinGuid = "8F7EF774-1DC5-4B91-B5F0-D28C2A8465E0";
        private static readonly int[] StaleCmdGroupIds = { 501, 502 };
        private const int CmdGroupId  = 503;
        private const int CmdRegionDesigner = 2;
        private const int CmdEditRegionDesigner = 3;
        private const int CmdConvertAldMesh = 4;

        [ComRegisterFunction]
        public static void RegisterFunction(Type type)
        {
            RegisterSolidWorksAddin(Registry.LocalMachine, true);
            RegisterSolidWorksAddin(Registry.CurrentUser, false);
            RegisterSolidWorksStartup(Registry.CurrentUser, true);
        }

        [ComUnregisterFunction]
        public static void UnregisterFunction(Type type)
        {
            UnregisterSolidWorksAddin(Registry.LocalMachine);
            UnregisterSolidWorksAddin(Registry.CurrentUser);
            UnregisterSolidWorksStartup(Registry.CurrentUser);
        }

        private static void RegisterSolidWorksAddin(RegistryKey root, bool requireWrite)
        {
            try
            {
                using var key = root.CreateSubKey($@"SOFTWARE\SolidWorks\AddIns\{{{AddinGuid}}}");
                if (key == null)
                    return;
                key.SetValue(null, 1, RegistryValueKind.DWord);
                key.SetValue("Title", "LatticeDesigner", RegistryValueKind.String);
                key.SetValue("Description", "Generate TPMS / lattice structures from SolidWorks parts.", RegistryValueKind.String);
            }
            catch
            {
                if (requireWrite)
                    throw;
            }
        }

        private static void RegisterSolidWorksStartup(RegistryKey root, bool loadOnStartup)
        {
            using var key = root.CreateSubKey($@"SOFTWARE\SolidWorks\AddInsStartup\{{{AddinGuid}}}");
            key?.SetValue(null, loadOnStartup ? 1 : 0, RegistryValueKind.DWord);
        }

        private static void UnregisterSolidWorksAddin(RegistryKey root)
        {
            try
            {
                root.DeleteSubKeyTree($@"SOFTWARE\SolidWorks\AddIns\{{{AddinGuid}}}", false);
            }
            catch
            {
                // Best effort cleanup for machines where HKLM requires elevation.
            }
        }

        private static void UnregisterSolidWorksStartup(RegistryKey root)
        {
            try
            {
                root.DeleteSubKeyTree($@"SOFTWARE\SolidWorks\AddInsStartup\{{{AddinGuid}}}", false);
            }
            catch
            {
                // Best effort cleanup.
            }
        }

        // â”€â”€ ISwAddin â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        public bool ConnectToSW(object ThisSW, int Cookie)
        {
            try
            {
                Trace("ConnectToSW START");
                _swApp       = (ISldWorks)ThisSW;
                _addinCookie = Cookie;
                _swApp.SetAddinCallbackInfo2(0, this, Cookie);
                _cmdMgr = _swApp.GetCommandManager(Cookie);
                AddCommands();
                Trace("ConnectToSW OK");
                return true;
            }
            catch (Exception ex)
            {
                Directory.CreateDirectory(@"C:\ALD");
                File.WriteAllText(@"C:\ALD\addin_error.log",
                    $"[{DateTime.Now}] ConnectToSW FAILED\n\n{ex}");
                return false;
            }
        }

        public bool DisconnectFromSW()
        {
            RemoveCommands();
            _cmdMgr = null;
            _swApp  = null;
            return true;
        }

        // â”€â”€ Toolbar / Menu â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        private void AddCommands()
        {
            Trace("AddCommands START");
            string title   = "LatticeDesigner";
            string tooltip = "Generate TPMS / Lattice / Porous structure";

            int docTypes = (int)swDocumentTypes_e.swDocPART |
                           (int)swDocumentTypes_e.swDocASSEMBLY;

            RemoveStaleCommandGroups();
            RemoveCommandGroupIfExists(CmdGroupId);

            _cmdGroup = _cmdMgr!.CreateCommandGroup2(
                CmdGroupId, title, tooltip, tooltip, -1, true, ref docTypes);

            _cmdGroup.AddCommandItem2(
                "Region Designer", -1,
                "Open selected SolidWorks bodies as LatticeDesigner regions", "Region Designer", 0,
                nameof(OpenRegionDesigner), nameof(CanOpenRegionDesigner),
                CmdRegionDesigner,
                (int)swCommandItemType_e.swMenuItem |
                (int)swCommandItemType_e.swToolbarItem);

            _cmdGroup.AddCommandItem2(
                "Edit Region Designer", -1,
                "Re-open the last LatticeDesigner region project for editing", "Edit Region Designer", 0,
                nameof(EditRegionDesigner), nameof(CanEditRegionDesigner),
                CmdEditRegionDesigner,
                (int)swCommandItemType_e.swMenuItem |
                (int)swCommandItemType_e.swToolbarItem);

            _cmdGroup.AddCommandItem2(
                "Convert LatticeDesigner Mesh to Body", -1,
                "Convert the last LatticeDesigner mesh transfer into SolidWorks body geometry", "Convert Mesh to Body", 0,
                nameof(ConvertAldMeshToBody), nameof(CanConvertAldMeshToBody),
                CmdConvertAldMesh,
                (int)swCommandItemType_e.swMenuItem |
                (int)swCommandItemType_e.swToolbarItem);

            _cmdGroup.HasToolbar = true;
            _cmdGroup.HasMenu    = true;
            _cmdGroup.Activate();
            Trace("AddCommands OK");
        }

        private void RemoveCommands()
        {
            RemoveCommandGroupIfExists(CmdGroupId);
            RemoveStaleCommandGroups();
        }

        private void RemoveStaleCommandGroups()
        {
            foreach (int groupId in StaleCmdGroupIds)
            {
                RemoveCommandGroupIfExists(groupId);
            }
        }

        private void RemoveCommandGroupIfExists(int groupId)
        {
            try
            {
                _cmdMgr?.RemoveCommandGroup2(groupId, true);
                Trace($"RemoveCommandGroup OK: {groupId}");
            }
            catch (Exception ex)
            {
                Trace($"RemoveCommandGroup skipped: {groupId}: {ex.Message}");
                // SolidWorks keeps command groups in UI cache; cleanup is best effort.
            }
        }

        // â”€â”€ Callbacks â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        public int CanOpenRegionDesigner() => _swApp?.ActiveDoc != null ? 1 : 0;

        public int CanEditRegionDesigner()
        {
            string projectPath = LastRegionProjectPath();
            return _swApp?.ActiveDoc != null && File.Exists(projectPath) ? 1 : 0;
        }

        public int CanConvertAldMeshToBody()
        {
            string projectPath = LastRegionProjectPath();
            string outputStl = Path.Combine(Path.GetDirectoryName(projectPath) ?? "", "solidworks_region_output.stl");
            return _swApp?.ActiveDoc != null && File.Exists(projectPath) && File.Exists(outputStl) ? 1 : 0;
        }

        public void OpenRegionDesigner()
        {
            try
            {
                Trace("OpenRegionDesigner START");
                var swDoc = _swApp!.ActiveDoc as IModelDoc2;
                if (swDoc == null)
                    throw new InvalidOperationException("Open a SolidWorks part and select one or more solid bodies.");

                var bodies = GetSelectedBodies(swDoc);
                if (bodies.Count == 0)
                    throw new InvalidOperationException("Select the solid bodies that will become LatticeDesigner regions.");
                var bodyIdsToReplace = bodies
                    .Select(SafeBodyId)
                    .Where(id => !string.IsNullOrWhiteSpace(id))
                    .Distinct(StringComparer.OrdinalIgnoreCase)
                    .ToList();
                Trace($"OpenRegionDesigner body IDs to replace: {string.Join(", ", bodyIdsToReplace)}");

                var settings = BuildSettings();
                string tempDir = Path.Combine(Path.GetTempPath(), "LatticeDesigner", "regions");
                Directory.CreateDirectory(tempDir);

                double[] selectedBodyBox;
                if (!TryGetSelectedBodyBox(swDoc, out selectedBodyBox, out int selectedBodyCount))
                    throw new InvalidOperationException("Select the solid bodies that will become LatticeDesigner regions.");
                Trace($"OpenRegionDesigner selected body count={selectedBodyCount}, box={FormatBox(selectedBodyBox)}");

                string origPath = swDoc.GetPathName();
                string origTitle = swDoc.GetTitle();
                if (string.IsNullOrEmpty(origPath))
                {
                    var tempPartDir = Path.Combine(Path.GetTempPath(), "LatticeDesigner");
                    Directory.CreateDirectory(tempPartDir);
                    origPath = Path.Combine(tempPartDir, "active_region_part.sldprt");
                    int e = 0, w = 0;
                    swDoc.Extension.SaveAs2(origPath,
                        (int)swSaveAsVersion_e.swSaveAsCurrentVersion,
                        (int)swSaveAsOptions_e.swSaveAsOptions_Silent,
                        null, null, false, ref e, ref w);
                    origTitle = swDoc.GetTitle();
                }

                var regionFiles = new List<string>();
                for (int i = 0; i < bodies.Count; i++)
                {
                    swDoc.ClearSelection2(true);
                    string regionPath = Path.Combine(tempDir, $"region_{i + 1:000}.stl");
                    ExportBodyToStl(swDoc, bodies[i], regionPath);
                    regionFiles.Add(regionPath);
                }

                string projectPath = Path.Combine(tempDir, "solidworks_region_project.json");
                string outputStl = Path.Combine(tempDir, "solidworks_region_output.stl");
                string outputPrt = Path.Combine(tempDir, "solidworks_region_output.sldprt");
                TryDeleteFile(outputStl);
                TryDeleteFile(outputPrt);
                File.WriteAllText(
                    projectPath,
                    BuildRegionProjectJson(regionFiles, outputStl, origPath, origTitle, bodyIdsToReplace, selectedBodyBox, tempDir),
                    Encoding.UTF8);
                swDoc.ClearSelection2(true);

                using var process = new System.Diagnostics.Process();
                process.StartInfo = BuildDesignerStartInfo(settings, projectPath);
                process.Start();
                Trace($"OpenRegionDesigner process started: {projectPath}");
                process.WaitForExit();
                Trace($"OpenRegionDesigner process exited code={process.ExitCode}");
                if (!File.Exists(outputStl))
                {
                    Trace($"OpenRegionDesigner output STL not found, skipping import: {outputStl}");
                    return;
                }

                var insertedBodyIds = InsertLatticeIntoDoc(
                    outputStl,
                    outputPrt,
                    swDoc,
                    origPath,
                    origTitle,
                    selectedBodyBox,
                    bodyIdsToReplace);
                if (insertedBodyIds.Count > 0)
                    UpdateRegionProjectBodyIds(projectPath, insertedBodyIds);
                Trace("OpenRegionDesigner Send SW import completed.");
            }
            catch (Exception ex)
            {
                Trace("OpenRegionDesigner FAILED\n" + ex);
                MessageBox.Show(
                    "Hata:\n\n" + ex.Message,
                    "LatticeDesigner",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        public void EditRegionDesigner()
        {
            try
            {
                Trace("EditRegionDesigner START");
                var swDoc = _swApp!.ActiveDoc as IModelDoc2;
                if (swDoc == null)
                    throw new InvalidOperationException("Open the SolidWorks part that contains the LatticeDesigner region output.");

                string projectPath = LastRegionProjectPath();
                if (!File.Exists(projectPath))
                    throw new FileNotFoundException("Son Region Designer projesi bulunamadi.", projectPath);

                var settings = BuildSettings();
                string tempDir = Path.GetDirectoryName(projectPath) ?? Path.Combine(Path.GetTempPath(), "LatticeDesigner", "regions");
                string outputStl = Path.Combine(tempDir, "solidworks_region_output.stl");
                string outputPrt = Path.Combine(tempDir, "solidworks_region_output.sldprt");
                TryDeleteFile(outputStl);
                TryDeleteFile(outputPrt);

                using var process = new System.Diagnostics.Process();
                process.StartInfo = BuildDesignerStartInfo(settings, projectPath);
                process.Start();
                Trace($"EditRegionDesigner process started: {projectPath}");
                process.WaitForExit();
                Trace($"EditRegionDesigner process exited code={process.ExitCode}");
                if (!File.Exists(outputStl))
                {
                    Trace($"EditRegionDesigner output STL not found, skipping import: {outputStl}");
                    return;
                }

                string origPath = swDoc.GetPathName();
                string origTitle = swDoc.GetTitle();
                var bodyIdsToReplace = ReadRegionProjectBodyIds(projectPath);
                var selectedBodyBox = ReadRegionProjectSelectedBox(projectPath);
                var insertedBodyIds = InsertLatticeIntoDoc(
                    outputStl,
                    outputPrt,
                    swDoc,
                    origPath,
                    origTitle,
                    selectedBodyBox,
                    bodyIdsToReplace);
                if (insertedBodyIds.Count > 0)
                    UpdateRegionProjectBodyIds(projectPath, insertedBodyIds);
                Trace("EditRegionDesigner Send SW import completed.");
            }
            catch (Exception ex)
            {
                Trace("EditRegionDesigner FAILED\n" + ex);
                MessageBox.Show(
                    "Hata:\n\n" + ex.Message,
                    "LatticeDesigner",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        public void ConvertAldMeshToBody()
        {
            try
            {
                Trace("ConvertAldMeshToBody START");
                var swDoc = _swApp!.ActiveDoc as IModelDoc2;
                if (swDoc == null)
                    throw new InvalidOperationException("Open the SolidWorks part that contains the LatticeDesigner mesh output.");

                string projectPath = LastRegionProjectPath();
                if (!File.Exists(projectPath))
                    throw new FileNotFoundException("Son Region Designer projesi bulunamadi.", projectPath);

                string tempDir = Path.GetDirectoryName(projectPath) ?? Path.Combine(Path.GetTempPath(), "LatticeDesigner", "regions");
                string outputStl = Path.Combine(tempDir, "solidworks_region_output.stl");
                if (!File.Exists(outputStl))
                    throw new FileNotFoundException("Son LatticeDesigner mesh STL dosyasi bulunamadi.", outputStl);

                string outputPrt = Path.Combine(tempDir, "solidworks_region_body_output.sldprt");
                TryDeleteFile(outputPrt);
                string origPath = swDoc.GetPathName();
                string origTitle = swDoc.GetTitle();
                var bodyIdsToReplace = ReadRegionProjectBodyIds(projectPath);
                var selectedBodyBox = ReadRegionProjectSelectedBox(projectPath);
                var insertedBodyIds = InsertLatticeIntoDoc(
                    outputStl,
                    outputPrt,
                    swDoc,
                    origPath,
                    origTitle,
                    selectedBodyBox,
                    bodyIdsToReplace,
                    importAsGraphics: false);
                if (insertedBodyIds.Count > 0)
                    UpdateRegionProjectBodyIds(projectPath, insertedBodyIds);
                Trace("ConvertAldMeshToBody OK.");
            }
            catch (Exception ex)
            {
                Trace("ConvertAldMeshToBody FAILED\n" + ex);
                MessageBox.Show(
                    "Hata:\n\n" + ex.Message,
                    "LatticeDesigner",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private static void Trace(string message)
        {
            try
            {
                Directory.CreateDirectory(@"C:\ALD");
                File.AppendAllText(@"C:\ALD\addin_trace.log",
                    $"[{DateTime.Now:yyyy-MM-dd HH:mm:ss}] {message}{System.Environment.NewLine}");
            }
            catch
            {
                // Logging must never break the SolidWorks callback path.
            }
        }

        private static int SelectDocument(string[] names)
        {
            using var form = new Form
            {
                Text = "LatticeDesigner",
                Width = 420,
                Height = 260,
                FormBorderStyle = FormBorderStyle.FixedDialog,
                StartPosition = FormStartPosition.CenterScreen,
                MaximizeBox = false,
                MinimizeBox = false,
            };

            var label = new Label
            {
                Text = "Kafes uygulanacak SolidWorks parcasini secin:",
                Left = 12,
                Top = 12,
                Width = 380,
                Height = 20,
            };
            var list = new ListBox
            {
                Left = 12,
                Top = 38,
                Width = 380,
                Height = 130,
            };
            list.Items.AddRange(names.Cast<object>().ToArray());
            if (list.Items.Count > 0)
                list.SelectedIndex = 0;

            var btnOk = new Button
            {
                Text = "Tamam",
                DialogResult = DialogResult.OK,
                Left = 222,
                Top = 180,
                Width = 80,
            };
            var btnCancel = new Button
            {
                Text = "Iptal",
                DialogResult = DialogResult.Cancel,
                Left = 312,
                Top = 180,
                Width = 80,
            };

            form.Controls.AddRange(new Control[] { label, list, btnOk, btnCancel });
            form.AcceptButton = btnOk;
            form.CancelButton = btnCancel;

            return form.ShowDialog() == DialogResult.OK ? list.SelectedIndex : -1;
        }

        // â”€â”€ SolidWorks API: export â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        private void ExportSelectedBodiesToStl(IModelDoc2 swDoc, string path, out double[] selectedBodyBox)
        {
            if (!TryGetSelectedBodyBox(swDoc, out selectedBodyBox, out int selectedBodyCount))
                throw new InvalidOperationException(
                    "Lutfen kafes uygulanacak solid body/bodies secin. Secim yoksa komut tum modeli kullanmaz.");

            _swApp.SetUserPreferenceIntegerValue(
                (int)swUserPreferenceIntegerValue_e.swExportStlUnits,
                (int)swLengthUnit_e.swMM);
            _swApp.SetUserPreferenceToggle(
                (int)swUserPreferenceToggle_e.swSTLBinaryFormat, true);
            _swApp.SetUserPreferenceToggle(
                (int)swUserPreferenceToggle_e.swSTLComponentsIntoOneFile, true);

            int errors = 0, warnings = 0;
            bool ok = swDoc.Extension.SaveAs2(
                path,
                (int)swSaveAsVersion_e.swSaveAsCurrentVersion,
                (int)swSaveAsOptions_e.swSaveAsOptions_Silent,
                null, null, false,
                ref errors, ref warnings);

            if (!ok)
                throw new InvalidOperationException(
                    $"STL export baÅŸarÄ±sÄ±z. SolidWorks hata kodu: {errors}");

            Trace($"Selected body export count={selectedBodyCount}, box={FormatBox(selectedBodyBox)}");
        }

        private void ExportSelectionToStl(IModelDoc2 swDoc, string path)
        {
            _swApp!.SetUserPreferenceIntegerValue(
                (int)swUserPreferenceIntegerValue_e.swExportStlUnits,
                (int)swLengthUnit_e.swMM);
            _swApp.SetUserPreferenceToggle(
                (int)swUserPreferenceToggle_e.swSTLBinaryFormat, true);
            _swApp.SetUserPreferenceToggle(
                (int)swUserPreferenceToggle_e.swSTLComponentsIntoOneFile, true);

            int errors = 0, warnings = 0;
            bool ok = swDoc.Extension.SaveAs2(
                path,
                (int)swSaveAsVersion_e.swSaveAsCurrentVersion,
                (int)swSaveAsOptions_e.swSaveAsOptions_Silent,
                null, null, false,
                ref errors, ref warnings);

            if (!ok)
                throw new InvalidOperationException($"Selected body STL export failed. SolidWorks error: {errors}");
        }

        private void ExportBodyToStl(IModelDoc2 swDoc, IBody2 body, string path)
        {
            _swApp!.SetUserPreferenceIntegerValue(
                (int)swUserPreferenceIntegerValue_e.swExportStlUnits,
                (int)swLengthUnit_e.swMM);
            _swApp.SetUserPreferenceToggle(
                (int)swUserPreferenceToggle_e.swSTLBinaryFormat, true);
            _swApp.SetUserPreferenceToggle(
                (int)swUserPreferenceToggle_e.swSTLComponentsIntoOneFile, true);

            if (File.Exists(path))
                File.Delete(path);

            swDoc.ClearSelection2(true);
            var selectData = swDoc.ISelectionManager?.CreateSelectData();
            bool selected = selectData != null
                ? body.Select2(false, selectData)
                : body.Select(false, 0);
            Trace($"ExportBodyToStl selected={selected}: {path}");
            if (!selected)
                throw new InvalidOperationException("Selected body could not be re-selected for STL export.");

            ExportSelectionToStl(swDoc, path);
            if (!IsNonEmptyStl(path))
            {
                Trace("ExportBodyToStl selection export empty; trying hide-other-bodies fallback");
                ExportSingleVisibleBodyToStl(swDoc, body, path);
            }
            if (!IsNonEmptyStl(path))
                throw new InvalidOperationException($"Selected body export produced an empty STL: {path}");
            Trace($"ExportBodyToStl OK: {path}, bytes={new FileInfo(path).Length}");
        }

        private static bool IsNonEmptyStl(string path) =>
            File.Exists(path) && new FileInfo(path).Length > 84;

        private void ExportSingleVisibleBodyToStl(IModelDoc2 swDoc, IBody2 targetBody, string path)
        {
            var part = swDoc as IPartDoc;
            var bodies = (part?.GetBodies2((int)swBodyType_e.swAllBodies, true) as object[])
                ?.OfType<IBody2>()
                .ToList() ?? new List<IBody2>();
            if (bodies.Count == 0)
                throw new InvalidOperationException("No part bodies found for fallback STL export.");

            var visibility = bodies.ToDictionary(b => b, b => b.Visible);
            string targetId = SafeBodyId(targetBody);
            try
            {
                foreach (var body in bodies)
                {
                    bool isTarget = ReferenceEquals(body, targetBody) || SafeBodyId(body) == targetId;
                    body.HideBody(!isTarget);
                }

                swDoc.ClearSelection2(true);
                int errors = 0, warnings = 0;
                bool ok = swDoc.Extension.SaveAs2(
                    path,
                    (int)swSaveAsVersion_e.swSaveAsCurrentVersion,
                    (int)swSaveAsOptions_e.swSaveAsOptions_Silent,
                    null, null, false,
                    ref errors, ref warnings);
                Trace($"ExportSingleVisibleBodyToStl SaveAs2 ok={ok}, errors={errors}, bytes={(File.Exists(path) ? new FileInfo(path).Length : 0)}");
            }
            finally
            {
                foreach (var body in bodies)
                {
                    if (visibility.TryGetValue(body, out bool wasVisible))
                        body.HideBody(!wasVisible);
                }
            }
        }

        private static string SafeBodyId(IBody2 body)
        {
            try
            {
                return body.GetSelectionId();
            }
            catch
            {
                return body.Name ?? "";
            }
        }

        private static List<IBody2> GetSelectedBodies(IModelDoc2 swDoc)
        {
            var result = new List<IBody2>();
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var selMgr = swDoc.ISelectionManager;
            int count = selMgr?.GetSelectedObjectCount2(-1) ?? 0;
            for (int i = 1; i <= count; i++)
            {
                int type = selMgr.GetSelectedObjectType3(i, -1);
                if (type != (int)swSelectType_e.swSelSOLIDBODIES &&
                    type != (int)swSelectType_e.swSelSOLIDBODIESFIRST &&
                    type != (int)swSelectType_e.swSelSURFACEBODIES &&
                    type != (int)swSelectType_e.swSelSURFBODIESFIRST)
                    continue;

                var body = selMgr.GetSelectedObject6(i, -1) as IBody2;
                if (body != null && seen.Add(SafeBodyId(body)))
                    result.Add(body);
            }

            return result;
        }

        private static string BuildRegionProjectJson(
            IReadOnlyList<string> regionFiles,
            string outputPath,
            string docPath,
            string docTitle,
            IReadOnlyList<string> bodyIdsToReplace,
            double[] selectedBodyBox,
            string tempDir)
        {
            var sb = new StringBuilder();
            sb.AppendLine("{");
            sb.AppendLine("  \"regions\": [");
            for (int i = 0; i < regionFiles.Count; i++)
            {
                string comma = i == regionFiles.Count - 1 ? "" : ",";
                string family = i % 2 == 0 ? "tpms" : "lattice";
                string structure = i % 2 == 0 ? "Gyroid" : "Octet Truss";
                sb.AppendLine("    {");
                sb.AppendLine($"      \"name\": \"Region {i + 1}\",");
                sb.AppendLine($"      \"input\": \"{JsonEscape(regionFiles[i])}\",");
                sb.AppendLine($"      \"family\": \"{family}\",");
                sb.AppendLine($"      \"structure\": \"{structure}\",");
                sb.AppendLine("      \"cell\": 5.0,");
                sb.AppendLine("      \"density\": 30.0,");
                sb.AppendLine("      \"mesh\": 48");
                sb.AppendLine($"    }}{comma}");
            }
            sb.AppendLine("  ],");
            sb.AppendLine("  \"transitions\": [");
            for (int i = 0; i < regionFiles.Count - 1; i++)
            {
                string comma = i == regionFiles.Count - 2 ? "" : ",";
                sb.AppendLine("    {");
                sb.AppendLine($"      \"left\": \"Region {i + 1}\",");
                sb.AppendLine($"      \"right\": \"Region {i + 2}\",");
                sb.AppendLine("      \"method\": \"Hermite Interpolation / Smoothstep\",");
                sb.AppendLine("      \"width\": 5.0,");
                sb.AppendLine("      \"strength\": 1.0,");
                sb.AppendLine("      \"center_shift\": 0.0,");
                sb.AppendLine("      \"profile_power\": 1.0");
                sb.AppendLine($"    }}{comma}");
            }
            sb.AppendLine("  ]");
            sb.AppendLine(",");
            sb.AppendLine($"  \"output\": \"{JsonEscape(outputPath)}\",");
            sb.AppendLine("  \"contact_tolerance\": 0.03,");
            sb.AppendLine("  \"solidworks\": {");
            sb.AppendLine($"    \"doc_path\": \"{JsonEscape(docPath)}\",");
            sb.AppendLine($"    \"doc_title\": \"{JsonEscape(docTitle)}\",");
            sb.AppendLine($"    \"temp_dir\": \"{JsonEscape(tempDir)}\",");
            sb.AppendLine($"    \"body_ids\": [{string.Join(", ", bodyIdsToReplace.Select(id => $"\"{JsonEscape(id)}\""))}],");
            sb.AppendLine($"    \"selected_box\": [{string.Join(", ", selectedBodyBox.Select(v => v.ToString(System.Globalization.CultureInfo.InvariantCulture)))}]");
            sb.AppendLine("  }");
            sb.AppendLine("}");
            return sb.ToString();
        }

        private static string LastRegionProjectPath() =>
            Path.Combine(Path.GetTempPath(), "LatticeDesigner", "regions", "solidworks_region_project.json");

        private static List<string> ReadRegionProjectBodyIds(string projectPath)
        {
            var text = File.ReadAllText(projectPath, Encoding.UTF8);
            var match = Regex.Match(text, @"""body_ids""\s*:\s*\[(?<items>[^\]]*)\]");
            if (!match.Success)
                return new List<string>();
            return Regex.Matches(match.Groups["items"].Value, @"""(?<value>(?:\\.|[^""\\])*)""")
                .Cast<Match>()
                .Select(m => JsonUnescape(m.Groups["value"].Value))
                .Where(value => !string.IsNullOrWhiteSpace(value))
                .Distinct(StringComparer.OrdinalIgnoreCase)
                .ToList();
        }

        private static double[] ReadRegionProjectSelectedBox(string projectPath)
        {
            var text = File.ReadAllText(projectPath, Encoding.UTF8);
            var match = Regex.Match(text, @"""selected_box""\s*:\s*\[(?<items>[^\]]*)\]");
            if (!match.Success)
                return Array.Empty<double>();
            return match.Groups["items"].Value
                .Split(',')
                .Select(item => item.Trim())
                .Where(item => item.Length > 0)
                .Select(item =>
                {
                    double.TryParse(item, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double value);
                    return value;
                })
                .ToArray();
        }

        private static void UpdateRegionProjectBodyIds(string projectPath, IReadOnlyList<string> bodyIds)
        {
            if (!File.Exists(projectPath) || bodyIds.Count == 0)
                return;
            var text = File.ReadAllText(projectPath, Encoding.UTF8);
            string replacement = "\"body_ids\": [" + string.Join(", ", bodyIds.Select(id => $"\"{JsonEscape(id)}\"")) + "]";
            string updated = Regex.Replace(
                text,
                @"""body_ids""\s*:\s*\[[^\]]*\]",
                replacement,
                RegexOptions.Multiline);
            File.WriteAllText(projectPath, updated, Encoding.UTF8);
            Trace($"UpdateRegionProjectBodyIds: {string.Join(", ", bodyIds)}");
        }

        private static void TryDeleteFile(string path)
        {
            try
            {
                if (File.Exists(path))
                    File.Delete(path);
            }
            catch
            {
                // Best effort: stale temp files should not break opening the designer.
            }
        }

        private static string JsonEscape(string text) =>
            text.Replace("\\", "\\\\").Replace("\"", "\\\"");

        private static string JsonUnescape(string text) =>
            text.Replace("\\\"", "\"").Replace("\\\\", "\\");

        private static string Quote(string value) =>
            "\"" + value.Replace("\"", "\\\"") + "\"";

        private static bool TryGetSelectedBodyBox(
            IModelDoc2 swDoc,
            out double[] selectedBodyBox,
            out int selectedBodyCount)
        {
            selectedBodyBox = new[]
            {
                double.PositiveInfinity, double.PositiveInfinity, double.PositiveInfinity,
                double.NegativeInfinity, double.NegativeInfinity, double.NegativeInfinity,
            };
            selectedBodyCount = 0;

            var selMgr = swDoc.ISelectionManager;
            int count = selMgr?.GetSelectedObjectCount2(-1) ?? 0;
            for (int i = 1; i <= count; i++)
            {
                int type = selMgr.GetSelectedObjectType3(i, -1);
                if (type != (int)swSelectType_e.swSelSOLIDBODIES &&
                    type != (int)swSelectType_e.swSelSOLIDBODIESFIRST &&
                    type != (int)swSelectType_e.swSelSURFACEBODIES &&
                    type != (int)swSelectType_e.swSelSURFBODIESFIRST)
                    continue;

                var body = selMgr.GetSelectedObject6(i, -1) as IBody2;
                if (body == null)
                    continue;

                if (!TryReadBox(body.GetBodyBox(), out var box))
                    continue;

                MergeBox(selectedBodyBox, box);
                selectedBodyCount++;
            }

            return selectedBodyCount > 0 &&
                   selectedBodyBox.All(v => !double.IsInfinity(v) && !double.IsNaN(v));
        }

        private static void MergeBox(double[] target, double[] source)
        {
            target[0] = Math.Min(target[0], source[0]);
            target[1] = Math.Min(target[1], source[1]);
            target[2] = Math.Min(target[2], source[2]);
            target[3] = Math.Max(target[3], source[3]);
            target[4] = Math.Max(target[4], source[4]);
            target[5] = Math.Max(target[5], source[5]);
        }

        private static string FormatBox(double[] box) =>
            string.Join(", ", box.Select(v => v.ToString("G6")));

        private static bool TryReadBox(object? rawBox, out double[] box)
        {
            box = Array.Empty<double>();
            if (rawBox is double[] direct && direct.Length >= 6)
            {
                box = direct;
                return true;
            }

            if (rawBox is Array values && values.Length >= 6)
            {
                box = values.Cast<object>()
                    .Take(6)
                    .Select(Convert.ToDouble)
                    .ToArray();
                return true;
            }

            return false;
        }

        // â”€â”€ SolidWorks API: insert into active part â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        private List<string> InsertLatticeIntoDoc(
            string stlPath,
            string sldprtPath,
            IModelDoc2 origDoc,
            string origDocPath,
            string origDocTitle,
            double[] selectedBodyBox,
            IReadOnlyList<string>? bodyIdsToReplace = null,
            bool importAsGraphics = true)
        {
            var log = new System.Text.StringBuilder();
            log.AppendLine($"[{DateTime.Now}] InsertLatticeIntoDoc START");
            log.AppendLine($"origDocPath = '{origDocPath}'");
                log.AppendLine($"origDocTitle = '{origDocTitle}'");
                log.AppendLine($"selectedBodyBox = {FormatBox(selectedBodyBox)}");
                log.AppendLine($"bodyIdsToReplace = {(bodyIdsToReplace == null ? "" : string.Join(", ", bodyIdsToReplace))}");
                log.AppendLine($"importAsGraphics = {importAsGraphics}");
                log.AppendLine($"stlPath     = '{stlPath}'");
                log.AppendLine($"sldprtPath  = '{sldprtPath}'");

            try
            {
                int errors = 0, warnings = 0;

                // 1. STL'i gecici SW belgesi olarak ac. Default send path uses
                // Graphics for speed; explicit conversion uses Surface/Solid.
                _swApp!.SetUserPreferenceToggle(
                    (int)swUserPreferenceToggle_e.swImportSolidSurface, !importAsGraphics);
                _swApp.SetUserPreferenceIntegerValue(
                    (int)swUserPreferenceIntegerValue_e.swImportStlVrmlModelType,
                    importAsGraphics
                        ? (int)swImportStlVrmlModelType_e.swImportStlVrmlModelType_Graphics
                        : (int)swImportStlVrmlModelType_e.swImportStlVrmlModelType_Surface);

                object importData = _swApp.GetImportFileData(stlPath);
                var latticeDoc = _swApp.LoadFile4(stlPath, "", importData, ref errors) as IModelDoc2;
                log.AppendLine($"LoadFile4 STL as {(importAsGraphics ? "graphics" : "surface")}: errors={errors}");

                if (latticeDoc == null)
                {
                    _swApp.SetUserPreferenceIntegerValue(
                        (int)swUserPreferenceIntegerValue_e.swImportStlVrmlModelType,
                        importAsGraphics
                            ? (int)swImportStlVrmlModelType_e.swImportStlVrmlModelType_Surface
                            : (int)swImportStlVrmlModelType_e.swImportStlVrmlModelType_Solid);
                    importData = _swApp.GetImportFileData(stlPath);
                    latticeDoc = _swApp.LoadFile4(stlPath, "", importData, ref errors) as IModelDoc2;
                    log.AppendLine($"LoadFile4 STL fallback as {(importAsGraphics ? "surface" : "solid")}: errors={errors}");
                }
                log.AppendLine($"latticeDoc = {(latticeDoc == null ? "NULL" : latticeDoc.GetPathName())}");
                if (latticeDoc == null)
                    throw new InvalidOperationException("Kafes STL dosyasÄ± aÃ§Ä±lamadÄ±.");

                if (string.Equals(latticeDoc.GetPathName(), origDocPath, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("SolidWorks STL import islemi orijinal parcayi dondurdu; kafes STL ayri belge olarak acilamadi.");

                // 2. SLDPRT olarak kaydet
                bool saved = latticeDoc.Extension.SaveAs2(sldprtPath,
                    (int)swSaveAsVersion_e.swSaveAsCurrentVersion,
                    (int)swSaveAsOptions_e.swSaveAsOptions_Silent,
                    null, null, false, ref errors, ref warnings);
                log.AppendLine($"SaveAs SLDPRT: saved={saved} errors={errors}");
                if (!saved)
                    throw new InvalidOperationException($"Kafes SLDPRT olarak kaydedilemedi. SolidWorks hata kodu: {errors}");

                // 3. STL belgesini kapat
                _swApp.CloseDoc(latticeDoc.GetTitle());
                log.AppendLine("Closed lattice doc");

                // 4. Orijinal belge yoksa dur
                if (string.IsNullOrEmpty(origDocPath))
                {
                    log.AppendLine("origDocPath empty â€” stopping here");
                    return new List<string>();
                }

                // 5. Orijinal belgeye geri dÃ¶n
                string activateName = !string.IsNullOrWhiteSpace(origDocTitle)
                    ? origDocTitle
                    : Path.GetFileName(origDocPath);
                _swApp.ActivateDoc3(activateName, true,
                    (int)swRebuildOnActivation_e.swRebuildActiveDoc, ref errors);
                log.AppendLine($"ActivateDoc3: errors={errors}, active='{(_swApp.ActiveDoc as IModelDoc2)?.GetPathName()}'");

                var origPart = origDoc as IPartDoc ?? _swApp.ActiveDoc as IPartDoc;
                log.AppendLine($"origPart = {(origPart == null ? "NULL (not a Part doc)" : "OK")}");
                if (origPart == null)
                    throw new InvalidOperationException(
                        "Aktif belge bir Part belgesi deÄŸil. LÃ¼tfen Ã¶nce .sldprt dosyanÄ±zÄ± aÃ§Ä±n ve kaydedin.");

                // 6. Kafesi body olarak insert et. SolidWorks STL import can rebase
                // the temporary part origin, so align the inserted body back to
                // the originally selected body box before replacing anything.
                var bodyIdsBeforeInsert = GetPartBodyIds(origPart);
                int opts = (int)swInsertPartOptions_e.swInsertPartImportSolids |
                           (int)swInsertPartOptions_e.swInsertPartImportSurfaces;
                var feat = origPart.InsertPart3(sldprtPath, opts, "Default") as IFeature;
                log.AppendLine($"InsertPart3 = {(feat == null ? "NULL (failed)" : "OK â€” " + feat.Name)}");

                if (feat == null)
                    throw new InvalidOperationException(
                        "Kafes parÃ§aya eklenemedi. Belgenin kaydedilmiÅŸ bir .sldprt olduÄŸundan emin olun.");

                var insertedBodies = GetNewPartBodies(origPart, bodyIdsBeforeInsert).ToList();
                if (insertedBodies.Count == 0)
                {
                    var featureBody = feat.GetBody() as IBody2;
                    if (featureBody != null)
                        insertedBodies.Add(featureBody);
                }
                log.AppendLine($"Inserted body count detected={insertedBodies.Count}");
                if (TryGetBodiesBox(insertedBodies, out var insertedBox))
                    log.AppendLine($"Inserted body box after import = {FormatBox(insertedBox)}");
                if (importAsGraphics && insertedBodies.Count == 0)
                {
                    log.AppendLine("Graphics import produced no insertable bodies; retrying as lightweight surface body.");
                    try
                    {
                        if (feat != null)
                        {
                            origDoc.ClearSelection2(true);
                            feat.Select2(false, 0);
                            origDoc.Extension.DeleteSelection2(0);
                            log.AppendLine("Graphics placeholder feature deleted before surface fallback.");
                        }
                    }
                    catch (Exception ex)
                    {
                        log.AppendLine($"Graphics placeholder cleanup skipped: {ex.Message}");
                    }
                    Directory.CreateDirectory(@"C:\ALD");
                    File.WriteAllText(@"C:\ALD\insert_log.txt", log.ToString());
                    return InsertLatticeIntoDoc(
                        stlPath,
                        Path.Combine(Path.GetDirectoryName(sldprtPath) ?? "", Path.GetFileNameWithoutExtension(sldprtPath) + "_surface.sldprt"),
                        origDoc,
                        origDocPath,
                        origDocTitle,
                        selectedBodyBox,
                        bodyIdsToReplace,
                        importAsGraphics: false);
                }
                AlignInsertedBodiesToSelection(origDoc, insertedBodies, selectedBodyBox, log);
                if (insertedBodies.Count > 0)
                    DeleteOriginalBodies(origDoc, bodyIdsToReplace, log);
                else
                    log.AppendLine("Replace: delete skipped because inserted body count is 0");
                origDoc.GraphicsRedraw2();
                log.AppendLine("Done â€” GraphicsRedraw2 called");
                return insertedBodies
                    .Select(SafeBodyId)
                    .Where(id => !string.IsNullOrWhiteSpace(id))
                    .Distinct(StringComparer.OrdinalIgnoreCase)
                    .ToList();
            }
            finally
            {
                Directory.CreateDirectory(@"C:\ALD");
                File.WriteAllText(@"C:\ALD\insert_log.txt", log.ToString());
            }
        }

        private void AlignInsertedBodiesToSelection(
            IModelDoc2 origDoc,
            IReadOnlyList<IBody2> insertedBodies,
            double[] selectedBodyBox,
            System.Text.StringBuilder log)
        {
            if (insertedBodies.Count == 0)
            {
                log.AppendLine("Align: inserted feature bodies not available");
                return;
            }

            if (!TryGetBodiesBox(insertedBodies, out var insertedBox))
            {
                log.AppendLine("Align: inserted body boxes not available");
                return;
            }

            if (!IsUsableBox(selectedBodyBox) || !IsUsableBox(insertedBox))
            {
                log.AppendLine("Align: selected or inserted body box is invalid");
                return;
            }

            var targetCenter = BoxCenter(selectedBodyBox);
            var insertedCenter = BoxCenter(insertedBox);
            double scale = EstimateUniformScale(selectedBodyBox, insertedBox, log);
            double dx = targetCenter[0] - insertedCenter[0] * scale;
            double dy = targetCenter[1] - insertedCenter[1] * scale;
            double dz = targetCenter[2] - insertedCenter[2] * scale;
            log.AppendLine(
                $"Align: selectedBox={FormatBox(selectedBodyBox)}, insertedBox={FormatBox(insertedBox)}, " +
                $"scale={scale:G6}, centerDelta=({dx:G6}, {dy:G6}, {dz:G6})");

            const double tolerance = 1e-9;
            if (Math.Abs(scale - 1.0) < 1e-9 &&
                Math.Abs(dx) < tolerance && Math.Abs(dy) < tolerance && Math.Abs(dz) < tolerance)
            {
                log.AppendLine("Align: no move needed");
                return;
            }

            if (Math.Abs(scale - 1.0) < 1e-9)
            {
                int selected = SelectBodies(origDoc, insertedBodies, log, "Align");
                if (selected > 0)
                {
                    try
                    {
                        var moveFeature = origDoc.FeatureManager?.InsertMoveCopyBody2(
                            dx, dy, dz,
                            0.0,
                            0.0, 0.0, 0.0,
                            0.0, 0.0, 0.0,
                            false,
                            0) as IFeature;
                        log.AppendLine($"Align: InsertMoveCopyBody2 selected={selected}, result={(moveFeature == null ? "NULL" : "OK - " + moveFeature.Name)}");
                        origDoc.ClearSelection2(true);
                        origDoc.ForceRebuild3(false);
                        if (TryGetBodiesBox(insertedBodies, out var movedBox))
                            log.AppendLine($"Align: insertedBox after move feature = {FormatBox(movedBox)}");
                        return;
                    }
                    catch (Exception ex)
                    {
                        log.AppendLine($"Align: InsertMoveCopyBody2 failed: {ex.Message}");
                        origDoc.ClearSelection2(true);
                    }
                }
            }

            var mathUtil = _swApp!.GetMathUtility() as IMathUtility;
            if (mathUtil == null)
            {
                log.AppendLine("Align: MathUtility not available");
                return;
            }

            double[] transformData =
            {
                1.0, 0.0, 0.0,
                0.0, 1.0, 0.0,
                0.0, 0.0, 1.0,
                dx, dy, dz,
                scale,
                0.0, 0.0, 0.0,
            };
            var transform = mathUtil.CreateTransform(transformData) as MathTransform;
            int movedCount = 0;
            if (transform != null)
            {
                foreach (var body in insertedBodies)
                {
                    try
                    {
                        if (body.ApplyTransform(transform))
                            movedCount++;
                    }
                    catch (Exception ex)
                    {
                        log.AppendLine($"Align: body transform failed: {ex.Message}");
                    }
                }
            }
            origDoc.ForceRebuild3(false);
            if (TryGetBodiesBox(insertedBodies, out var transformedBox))
                log.AppendLine($"Align: insertedBox after transform = {FormatBox(transformedBox)}");
            log.AppendLine($"Align: ApplyTransform fallback movedBodies={movedCount}/{insertedBodies.Count}");
        }

        private static bool IsUsableBox(double[] box) =>
            box.Length >= 6 &&
            box.Take(6).All(v => !double.IsInfinity(v) && !double.IsNaN(v)) &&
            BoxExtents(box).All(v => v > 1e-12);

        private static double[] BoxCenter(double[] box) =>
            new[]
            {
                (box[0] + box[3]) * 0.5,
                (box[1] + box[4]) * 0.5,
                (box[2] + box[5]) * 0.5,
            };

        private static double[] BoxExtents(double[] box) =>
            new[]
            {
                Math.Abs(box[3] - box[0]),
                Math.Abs(box[4] - box[1]),
                Math.Abs(box[5] - box[2]),
            };

        private static double EstimateUniformScale(
            double[] selectedBodyBox,
            double[] insertedBox,
            System.Text.StringBuilder log)
        {
            var target = BoxExtents(selectedBodyBox);
            var source = BoxExtents(insertedBox);
            var ratios = target
                .Zip(source, (t, s) => s > 1e-12 ? t / s : 1.0)
                .Where(v => !double.IsInfinity(v) && !double.IsNaN(v) && v > 1e-12)
                .OrderBy(v => v)
                .ToArray();
            if (ratios.Length == 0)
                return 1.0;
            double median = ratios[ratios.Length / 2];
            double spread = ratios.Last() / Math.Max(ratios.First(), 1e-12);
            log.AppendLine(
                $"Align: extent ratios=({string.Join(", ", ratios.Select(v => v.ToString("G6")))}) spread={spread:G6}");
            if (Math.Abs(median - 1.0) < 1e-6)
                return 1.0;
            if (spread <= 1.08 || median > 100.0 || median < 0.01)
                return median;
            log.AppendLine("Align: non-uniform extent mismatch detected; using translation only to avoid distortion");
            return 1.0;
        }

        private static int SelectBodies(
            IModelDoc2 origDoc,
            IEnumerable<IBody2> bodies,
            System.Text.StringBuilder log,
            string logPrefix)
        {
            origDoc.ClearSelection2(true);
            int selected = 0;
            foreach (var body in bodies)
            {
                try
                {
                    var selectData = origDoc.ISelectionManager?.CreateSelectData();
                    bool ok = selectData != null
                        ? body.Select2(true, selectData)
                        : body.Select(true, 0);
                    if (ok)
                        selected++;
                    else
                        log.AppendLine($"{logPrefix}: body could not be selected: {SafeBodyId(body)}");
                }
                catch (Exception ex)
                {
                    log.AppendLine($"{logPrefix}: body select failed: {ex.Message}");
                }
            }
            return selected;
        }

        private static HashSet<string> GetPartBodyIds(IPartDoc part)
        {
            var ids = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var body in GetPartBodies(part))
            {
                ids.Add(SafeBodyId(body));
            }
            return ids;
        }

        private static IEnumerable<IBody2> GetNewPartBodies(IPartDoc part, HashSet<string> existingBodyIds)
        {
            foreach (var body in GetPartBodies(part))
            {
                if (!existingBodyIds.Contains(SafeBodyId(body)))
                    yield return body;
            }
        }

        private static IEnumerable<IBody2> GetPartBodies(IPartDoc part)
        {
            var rawBodies = part.GetBodies2((int)swBodyType_e.swAllBodies, true) as object[];
            if (rawBodies == null)
                yield break;
            foreach (var item in rawBodies)
            {
                if (item is IBody2 body)
                    yield return body;
            }
        }

        private static bool TryGetBodiesBox(IEnumerable<IBody2> bodies, out double[] bodyBox)
        {
            bodyBox = new[]
            {
                double.PositiveInfinity, double.PositiveInfinity, double.PositiveInfinity,
                double.NegativeInfinity, double.NegativeInfinity, double.NegativeInfinity,
            };
            int count = 0;
            foreach (var body in bodies)
            {
                if (!TryReadBox(body.GetBodyBox(), out var box))
                    continue;
                MergeBox(bodyBox, box);
                count++;
            }
            return count > 0 && bodyBox.All(v => !double.IsInfinity(v) && !double.IsNaN(v));
        }

        private void DeleteOriginalBodies(
            IModelDoc2 origDoc,
            IReadOnlyList<string>? bodyIdsToReplace,
            System.Text.StringBuilder log)
        {
            if (bodyIdsToReplace == null || bodyIdsToReplace.Count == 0)
            {
                log.AppendLine("Replace: no original body IDs provided for deletion");
                return;
            }

            var replaceIds = new HashSet<string>(
                bodyIdsToReplace.Where(id => !string.IsNullOrWhiteSpace(id)),
                StringComparer.OrdinalIgnoreCase);
            if (replaceIds.Count == 0)
            {
                log.AppendLine("Replace: original body IDs unavailable; delete skipped");
                return;
            }

            var part = origDoc as IPartDoc ?? _swApp?.ActiveDoc as IPartDoc;
            if (part == null)
            {
                log.AppendLine("Replace: active document is not a part; delete skipped");
                return;
            }

            var currentIds = GetPartBodies(part).Select(SafeBodyId).ToList();
            log.AppendLine($"Replace: requested IDs={string.Join(", ", replaceIds)}");
            log.AppendLine($"Replace: current body IDs={string.Join(", ", currentIds)}");

            int selected = SelectBodiesByIds(origDoc, part, replaceIds, log);
            if (selected == 0)
            {
                log.AppendLine("Replace: no original bodies selected; delete skipped");
                return;
            }

            bool removed = false;
            try
            {
                var deleteFeature = origDoc.FeatureManager?.InsertDeleteBody2(false) as IFeature;
                removed = deleteFeature != null;
                log.AppendLine($"Replace: InsertDeleteBody2 selected={selected}, result={(deleteFeature == null ? "NULL" : "OK - " + deleteFeature.Name)}");
            }
            catch (Exception ex)
            {
                log.AppendLine($"Replace: InsertDeleteBody2 failed: {ex.Message}");
            }

            if (!removed)
            {
                selected = SelectBodiesByIds(origDoc, part, replaceIds, log);
                try
                {
                    bool deleted = origDoc.Extension.DeleteSelection2(0);
                    removed = deleted;
                    log.AppendLine($"Replace: DeleteSelection2 fallback selected={selected}, deleted={deleted}");
                }
                catch (Exception ex)
                {
                    log.AppendLine($"Replace: DeleteSelection2 fallback failed: {ex.Message}");
                }
            }

            origDoc.ClearSelection2(true);
            try
            {
                origDoc.ForceRebuild3(false);
            }
            catch (Exception ex)
            {
                log.AppendLine($"Replace: ForceRebuild3 failed: {ex.Message}");
            }
            var remainingIds = GetPartBodies(part).Select(SafeBodyId).ToList();
            int remainingReplaceBodies = remainingIds.Count(id => replaceIds.Contains(id));
            log.AppendLine($"Replace: removed={removed}, remaining replace bodies={remainingReplaceBodies}");
            log.AppendLine($"Replace: bodies after delete={string.Join(", ", remainingIds)}");
            if (remainingReplaceBodies > 0)
                log.AppendLine("Replace: WARNING original bodies still exist after delete attempt");
        }

        private static int SelectBodiesByIds(
            IModelDoc2 origDoc,
            IPartDoc part,
            HashSet<string> replaceIds,
            System.Text.StringBuilder log)
        {
            origDoc.ClearSelection2(true);
            int selected = 0;
            foreach (var body in GetPartBodies(part))
            {
                string bodyId = SafeBodyId(body);
                if (!replaceIds.Contains(bodyId))
                    continue;
                try
                {
                    var selectData = origDoc.ISelectionManager?.CreateSelectData();
                    bool ok = selectData != null
                        ? body.Select2(true, selectData)
                        : body.Select(true, 0);
                    if (ok)
                        selected++;
                    else
                        log.AppendLine($"Replace: original body could not be selected for delete: {bodyId}");
                }
                catch (Exception ex)
                {
                    log.AppendLine($"Replace: select original body failed: {ex.Message}");
                }
            }
            log.AppendLine($"Replace: selected body count={selected}");
            return selected;
        }

        // â”€â”€ Settings â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        private static AddinSettings BuildSettings()
        {
            using var regKey = Registry.CurrentUser.OpenSubKey(@"SOFTWARE\LatticeDesigner")
                ?? Registry.CurrentUser.OpenSubKey(@"SOFTWARE\AdvancedLatticeDesigner");
            string? appExe = regKey?.GetValue("AppExe") as string
                ?? regKey?.GetValue("LatticeDesignerExe") as string
                ?? regKey?.GetValue("ALDExe") as string;
            string? pythonExe    = regKey?.GetValue("PythonExe")    as string;
            string? bridgeScript = regKey?.GetValue("BridgeScript") as string;

            if (!string.IsNullOrEmpty(appExe) &&
                !appExe.EndsWith(".exe", StringComparison.OrdinalIgnoreCase))
            {
                appExe = "";
            }

            string addinDir = Path.GetDirectoryName(
                Assembly.GetExecutingAssembly().Location) ?? "";

            if (string.IsNullOrEmpty(appExe) || !File.Exists(appExe))
            {
                appExe = FindUpwards(addinDir, "LatticeDesigner.exe")
                    ?? FindUpwards(addinDir, "ALD.exe")
                    ?? Path.Combine(
                        System.Environment.GetFolderPath(System.Environment.SpecialFolder.ProgramFiles),
                        "LatticeDesigner",
                        "LatticeDesigner.exe");
            }

            if (string.IsNullOrEmpty(bridgeScript) || !File.Exists(bridgeScript))
            {
                bridgeScript = FindUpwards(addinDir, "ald_solidworks_bridge.py")
                    ?? Path.Combine(addinDir, "ald_solidworks_bridge.py");
            }

            if (string.IsNullOrEmpty(pythonExe) || !File.Exists(pythonExe))
            {
                string bridgeDir = Path.GetDirectoryName(bridgeScript) ?? addinDir;
                pythonExe = Path.Combine(bridgeDir, ".venv", "Scripts", "python.exe");
            }

            if (!File.Exists(appExe) && !File.Exists(pythonExe))
                throw new FileNotFoundException(
                    "LatticeDesigner calistirilamadi. Kurulumu kontrol edin.\n\n" +
                    "EXE: " + appExe + "\nPython: " + pythonExe);

            return new AddinSettings
            {
                AppExe = File.Exists(appExe) ? appExe : "",
                PythonExe = pythonExe,
                BridgeScript = bridgeScript,
            };
        }

        private static ProcessStartInfo BuildDesignerStartInfo(AddinSettings settings, string projectPath)
        {
            if (!string.IsNullOrEmpty(settings.AppExe) && File.Exists(settings.AppExe))
            {
                return new ProcessStartInfo
                {
                    FileName = settings.AppExe,
                    Arguments = $"--region-project {Quote(projectPath)} --solidworks-return",
                    UseShellExecute = false,
                    CreateNoWindow = false,
                };
            }

            string mainUi = Path.Combine(Path.GetDirectoryName(settings.BridgeScript) ?? "", "main_ui.py");
            if (!File.Exists(mainUi))
                throw new FileNotFoundException("main_ui.py bulunamadi.", mainUi);
            if (!File.Exists(settings.PythonExe))
                throw new FileNotFoundException("Python bulunamadi.", settings.PythonExe);

            return new ProcessStartInfo
            {
                FileName = settings.PythonExe,
                Arguments = $"{Quote(mainUi)} --region-project {Quote(projectPath)} --solidworks-return",
                UseShellExecute = false,
                CreateNoWindow = false,
            };
        }

        private static string? FindUpwards(string startDir, string fileName)
        {
            var dir = new DirectoryInfo(startDir);
            while (dir != null)
            {
                string candidate = Path.Combine(dir.FullName, fileName);
                if (File.Exists(candidate))
                    return candidate;
                dir = dir.Parent;
            }
            return null;
        }
    }
}


