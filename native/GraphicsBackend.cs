// SPDX-License-Identifier: GPL-3.0-only
namespace GpuDash;

// A reader process owns exactly one DXGI device, native ORT library and memory domain.
internal static class GraphicsBackend
{
    internal const uint Nvidia=0x10de, Amd=0x1002;
    internal enum Mode { Cuda, DirectML }
    internal readonly record struct Adapter(int Index,uint Vendor,ulong Dedicated);
    internal readonly record struct Selection(Adapter Adapter, Mode Mode);
    static Selection? selected;
    internal static Selection Current => selected ?? throw new InvalidOperationException("GRAPHICS_NOT_INITIALIZED");
    internal static bool Host => Current.Mode!=Mode.Cuda;
    internal static bool DirectML => Current.Mode==Mode.DirectML;
    internal static string Name => Current.Mode.ToString();
    internal static string DmlRoot => Path.Combine(PackagePaths.Root,"runtime","directml");
    internal static Selection Choose(IEnumerable<Adapter> devices,string? requested,bool dmlPresent,bool cudaPresent) {
        var cards=devices.Where(x=>x.Vendor is Nvidia or Amd).ToArray();
        string mode=(requested??"").Trim().ToLowerInvariant();
        if(mode is not ("" or "auto" or "cuda" or "directml"))
            throw new InvalidOperationException("UNKNOWN_GRAPHICS_BACKEND");
        // Keep the NVIDIA route on systems with a Radeon iGPU. A missing
        // provider is a packaging error, never permission to use CPU inference.
        if(mode!="directml") {
            foreach(var card in cards)
                if(card.Vendor==Nvidia) {
                    if(!cudaPresent)throw new InvalidOperationException("CUDA_RUNTIME_MISSING");
                    return new(card,Mode.Cuda);
                }
            if(mode=="cuda")throw new InvalidOperationException("NVIDIA_ADAPTER_NOT_FOUND");
        }
        foreach(var card in cards.OrderByDescending(c=>c.Vendor==Amd).ThenByDescending(c=>c.Dedicated)) {
            // Allow explicit DirectML on a physical NVIDIA adapter for parity checks.
            if(!dmlPresent)throw new InvalidOperationException("DIRECTML_RUNTIME_MISSING");
            return new(card,Mode.DirectML);
        }
        throw new InvalidOperationException("NVIDIA_OR_AMD_ADAPTER_NOT_FOUND");
    }
    internal static void Configure(IEnumerable<Adapter> devices) {
        if(selected!=null)throw new InvalidOperationException("GRAPHICS_ALREADY_INITIALIZED");
        bool dml=File.Exists(Path.Combine(DmlRoot,"onnxruntime.dll"))&&File.Exists(Path.Combine(DmlRoot,"DirectML.dll"));
        bool cuda=File.Exists(Path.Combine(Cuda.Packages,"nvidia","cuda_runtime","bin","cudart64_12.dll"));
        selected=Choose(devices,Environment.GetEnvironmentVariable("RYOGEESE_BACKEND"),dml,cuda);
        if(!Host) {
            Environment.SetEnvironmentVariable("CUDA_MODULE_LOADING","LAZY");
            Environment.SetEnvironmentVariable("CUDA_CACHE_PATH",Path.Combine(PackagePaths.UserCache,"cuda-cache"));
            Environment.SetEnvironmentVariable("CUDNN_LIB_CONFIG","FULL");
        }
        Cuda.InitializeLoader();
    }
}
