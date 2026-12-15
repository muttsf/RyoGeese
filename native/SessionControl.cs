using System.Text.Json;
using System.Diagnostics;

namespace GpuDash;
internal sealed class SessionControl:IDisposable
{
    internal readonly ManualResetEventSlim Stop=new(false);
    long revision;
    int recommendationsRequested;
    internal long Revision=>Interlocked.Read(ref revision);
    internal bool RecommendationsRequested=>Volatile.Read(ref recommendationsRequested)!=0;
    internal SessionControl() {
        new Thread(()=>{
            try {
                for(string? line;(line=Console.ReadLine())!=null;) {
                    if(line.Length>4096){Stop.Set();return;}
                    using var doc=JsonDocument.Parse(line);string cmd=doc.RootElement.GetProperty("command").GetString()!;
                    if(cmd=="stop"){Stop.Set();return;}
                    if(cmd=="begin_recommendations")Interlocked.Exchange(ref recommendationsRequested,1);
                    if(cmd=="relocate") {
                        long next=doc.RootElement.GetProperty("revision").GetInt64();
                        if(next>Revision)Interlocked.Exchange(ref revision,next);
                    }
                }
            } catch { } finally {Stop.Set();}
        }){IsBackground=true,Name="bounded-control"}.Start();
    }
    // The background read may still finish during shutdown; keep its managed event valid.
    public void Dispose()=>Stop.Set();
}
// Time belongs to the capture supervisor, never the recommendation or display.
internal sealed class RunBudget
{
    internal const int SetupWaitSeconds=600;
    readonly long captureStarted;readonly int seconds;
    internal long RecommendationStarted {get;private set;}
    internal RunBudget(long captureStarted,int seconds){this.captureStarted=captureStarted;this.seconds=seconds;}
    internal string? Observe(long now,bool requested) {
        if(requested&&RecommendationStarted==0)RecommendationStarted=now;
        if(RecommendationStarted!=0&&seconds==0)return null;
        long origin=RecommendationStarted==0?captureStarted:RecommendationStarted;
        double limit=RecommendationStarted==0?SetupWaitSeconds:seconds;
        if((double)(now-origin)/Stopwatch.Frequency<limit)return null;
        return RecommendationStarted==0?"SETUP_WAIT_TIMEOUT":"DURATION_COMPLETE";
    }
}
internal enum Panel { Standard, Havoc, Augmentation, Devastation, Vengeance, Destruction, Affliction }
internal static class SessionAssets
{
    internal static JsonDocument Load(string root,ReaderBinding? binding,out byte[] actualAssetBytes) {
        binding?.Profile.RequireRuntimeCalibration();
        var assetBytes=File.ReadAllBytes(Path.Combine(root,binding?.RuntimeAssetFileName??"assets_v2.json"));
        actualAssetBytes=assetBytes;
        var doc=JsonDocument.Parse(assetBytes);
        try {
            binding?.ValidateAssets(assetBytes);
            foreach(var pin in doc.RootElement.GetProperty("upstreamPins").EnumerateArray()) {
                var bytes=File.ReadAllBytes(PackagePaths.FileIn(root,pin.GetProperty("path").GetString()!));
                string hash=Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(bytes)).ToLowerInvariant();
                if(hash!=pin.GetProperty("SHA256").GetString())throw new InvalidOperationException("UPSTREAM_ASSET_CHANGED");
            }
            return doc;
        }catch{doc.Dispose();throw;}
    }
    internal static ReaderBinding? ConsumeReady(string file,string root,int interval,int seconds,Panel panel=Panel.Standard) {
        if(interval!=500||(seconds!=0&&seconds<5)||seconds>3600)throw new ArgumentOutOfRangeException("LIVE_CONFIG_BOUNDS");
        using var ready=JsonDocument.Parse(File.ReadAllText(file));var r=ready.RootElement;
        if(r.GetProperty("candidateRoot").GetString()!=root||r.GetProperty("intervalMs").GetInt32()!=interval||r.GetProperty("seconds").GetInt32()!=seconds||r.GetProperty("humanReady").GetBoolean()!=true)
            throw new InvalidOperationException("READY_BINDING_MISMATCH");
        bool hasHavoc=r.TryGetProperty("havocLayout",out var layout);
        foreach(var (key,kind) in new[]{("affliction",Panel.Affliction),("destruction",Panel.Destruction)}) {
            bool present=r.TryGetProperty(key+"Layout",out var warlock);
            if(present!=(panel==kind) || (present && (warlock.ValueKind!=JsonValueKind.String ||
                warlock.GetString()!=key+"-visual/1" || r.TryGetProperty("readerProfile",out _) ||
                r.TryGetProperty("sourceReaderTrial",out _))))
                throw new InvalidOperationException("WARLOCK_READY_BINDING_MISMATCH");
        }
        bool hasVengeance=r.TryGetProperty("vengeanceLayout",out var vengeance);
        if(hasVengeance!=(panel==Panel.Vengeance) || (hasVengeance && (vengeance.ValueKind!=JsonValueKind.String || vengeance.GetString()!="vengeance-visual/1" ||
            r.TryGetProperty("readerProfile",out _) || r.TryGetProperty("sourceReaderTrial",out _))))
            throw new InvalidOperationException("VENGEANCE_READY_BINDING_MISMATCH");
        bool hasDev=r.TryGetProperty("devastationLayout",out var dev);
        if(hasDev!=(panel==Panel.Devastation) || (hasDev && (dev.ValueKind!=JsonValueKind.String || dev.GetString()!="flameshaper-visual/1" ||
            r.TryGetProperty("readerProfile",out _) || r.TryGetProperty("sourceReaderTrial",out _))))
            throw new InvalidOperationException("DEVASTATION_READY_BINDING_MISMATCH");
        bool hasAug=r.TryGetProperty("augmentationLayout",out var aug);
        if(hasAug!=(panel==Panel.Augmentation) || (hasAug && (aug.ValueKind!=JsonValueKind.String || aug.GetString()!="augmentation-visual/1" ||
            r.TryGetProperty("readerProfile",out _) || r.TryGetProperty("sourceReaderTrial",out _))))
            throw new InvalidOperationException("AUGMENTATION_READY_BINDING_MISMATCH");
        if(hasHavoc!=(panel==Panel.Havoc) || (hasHavoc && (layout.ValueKind!=JsonValueKind.String || layout.GetString()!="havoc-visual/1" ||
            r.TryGetProperty("readerProfile",out _) || r.TryGetProperty("sourceReaderTrial",out _))))
            throw new InvalidOperationException("HAVOC_READY_BINDING_MISMATCH");
        var age=DateTimeOffset.UtcNow-DateTimeOffset.Parse(r.GetProperty("readyUTC").GetString()!,System.Globalization.CultureInfo.InvariantCulture);
        if(age<TimeSpan.Zero||age>TimeSpan.FromMinutes(3))throw new InvalidOperationException("READY_NOT_CURRENT");
        // CreateNew consumes exactly once, including a later startup failure; no automatic retry.
        using var marker=new FileStream(file+".consumed",FileMode.CreateNew,FileAccess.Write,FileShare.Read);
        using var writer=new StreamWriter(marker);writer.Write(DateTimeOffset.UtcNow.ToString("O"));
        if(!r.TryGetProperty("readerProfile",out var selection)) {
            if(r.TryGetProperty("sourceReaderTrial",out _))throw new InvalidOperationException("SOURCE_READER_TRIAL_BINDING_REQUIRED");
            return null;
        }
        var binding=ReaderBinding.Parse(selection);
        if(r.TryGetProperty("sourceReaderTrial",out var trial))binding=binding.WithSourceTrial(trial);
        binding.Profile.RequireRuntimeCalibration();
        binding.ValidateAssets(File.ReadAllBytes(Path.Combine(root,binding.RuntimeAssetFileName)));
        return binding;
    }
}
