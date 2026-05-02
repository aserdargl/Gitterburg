namespace AdvancedLatticeSolidWorksAddin
{
    internal sealed class AddinSettings
    {
        public string AppExe { get; set; } = "";
        public string PythonExe { get; set; } = "";
        public string BridgeScript { get; set; } = "";
        public string Family { get; set; } = "tpms";
        public string Structure { get; set; } = "Gyroid";
        public double CellSize { get; set; } = 5.0;
        public double Density { get; set; } = 30.0;
        public int Mesh { get; set; } = 80;
    }
}
