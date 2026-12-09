using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace GpuDash;

// Configuration identity only. It never certifies the template actually drawn
// by the game, aura absence, a calibrated new layout, or action eligibility.
internal sealed class ReaderBinding
{
    internal const string Schema="reader-profile-binding/1";
    internal const string LegacyAssetsSha256="3ad3be357c462479eea8c215ea05291c7b49a81797885a6ef31dfe1c69f6d5c8";
    static readonly HashSet<string> Keys=new(StringComparer.Ordinal) {
        "schema","profileId","templateId","layoutId","assetsSha256","configurationSha256"
    };
    internal ReaderProfile Profile { get; }
    internal string AssetsSha256 { get; }
    internal string ConfigurationSha256 { get; }
    readonly JsonElement? sourceReaderTrial;
    internal bool IsSourceTrial=>sourceReaderTrial.HasValue;
    internal JsonElement? SourceReaderTrial=>sourceReaderTrial;
    // Fixed profile catalog only; never a caller-supplied arbitrary path.
    internal string RuntimeAssetFileName=>Profile.Id switch {
        ReaderProfile.ShadowSourcesId=>"shadow_l18_sources.json",
        ReaderProfile.DemoSourcesId=>"demo_l6_sources.json",
        _=>"assets_v2.json"
    };
    internal object Wire=>new {schema=Schema,profileId=Profile.Id,templateId=Profile.Template,
        layoutId=Profile.LayoutId,assetsSha256=AssetsSha256,configurationSha256=ConfigurationSha256};

    ReaderBinding(ReaderProfile profile,string assetsSha256,JsonElement? sourceReaderTrial=null) {
        Profile=profile;AssetsSha256=assetsSha256;this.sourceReaderTrial=sourceReaderTrial;
        string descriptor=string.Join("\n",new[]{Schema,profile.Id,profile.Template,profile.LayoutId,assetsSha256}
            .Concat(profile.FieldNames.OrderBy(x=>x,StringComparer.Ordinal)));
        ConfigurationSha256=Hash(Encoding.UTF8.GetBytes(descriptor));
    }
    static string Hash(byte[] bytes)=>Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
    static bool Digest(string value)=>value.Length==64&&value.All(c=>c is >= '0' and <= '9' or >= 'a' and <= 'f');
    internal static ReaderBinding Create(string profileId,string assetsSha256) {
        if(!Digest(assetsSha256))throw new InvalidOperationException("INVALID_READER_ASSET_DIGEST");
        return new(ReaderProfile.Select(profileId),assetsSha256);
    }
    internal static ReaderBinding Parse(JsonElement value) {
        if(value.ValueKind!=JsonValueKind.Object)throw new InvalidOperationException("READER_BINDING_OBJECT_REQUIRED");
        var properties=value.EnumerateObject().ToArray();
        if(properties.Length!=Keys.Count||!properties.Select(x=>x.Name).ToHashSet(StringComparer.Ordinal).SetEquals(Keys)||
            properties.Any(x=>x.Value.ValueKind!=JsonValueKind.String))
            throw new InvalidOperationException("READER_BINDING_SHAPE_MISMATCH");
        if(value.GetProperty("schema").GetString()!=Schema)throw new InvalidOperationException("READER_BINDING_SCHEMA_MISMATCH");
        var binding=Create(value.GetProperty("profileId").GetString()!,value.GetProperty("assetsSha256").GetString()!);
        if(value.GetProperty("templateId").GetString()!=binding.Profile.Template||
            value.GetProperty("layoutId").GetString()!=binding.Profile.LayoutId||
            value.GetProperty("configurationSha256").GetString()!=binding.ConfigurationSha256)
            throw new InvalidOperationException("READER_BINDING_IDENTITY_MISMATCH");
        return binding;
    }
    // Independent expected configuration from the one-use ready file. Its fixed
    // preset is a desktop trial, never a calibration embedded in candidate JSON.
    internal ReaderBinding WithSourceTrial(JsonElement value) {
        string[] keys={"schema","version","binding","preset","calibrated"};
        if(value.ValueKind!=JsonValueKind.Object)throw new InvalidOperationException("SOURCE_READER_TRIAL_OBJECT_REQUIRED");
        var props=value.EnumerateObject().ToArray();
        if(props.Length!=keys.Length||!props.Select(x=>x.Name).ToHashSet(StringComparer.Ordinal).SetEquals(keys)||
            value.GetProperty("schema").ValueKind!=JsonValueKind.String||value.GetProperty("schema").GetString()!="source-reader-trial/1"||
            value.GetProperty("version").ValueKind!=JsonValueKind.String||value.GetProperty("version").GetString()!="source-desktop-r1"||
            value.GetProperty("preset").ValueKind!=JsonValueKind.String||!ReaderProfile.IsSourceTrialPreset(value.GetProperty("preset").GetString()!)||
            value.GetProperty("calibrated").ValueKind!=JsonValueKind.False)
            throw new InvalidOperationException("SOURCE_READER_TRIAL_CONTRACT_MISMATCH");
        var declared=Parse(value.GetProperty("binding"));
        string? expected=Profile.Id switch {
            ReaderProfile.ShadowSourcesId=>"f8320778816cd7f91b615285470649f62976ece26029563c5c5a3fbc4d6c57f4",
            ReaderProfile.DemoSourcesId=>"f37e8fb1d357afc8ef881dcaf5e3fb85df1d8f67138ab823a22d4970d276ecf0",
            _=>null
        };
        if(expected is null||AssetsSha256!=expected||declared.Profile.Id!=Profile.Id||
            declared.AssetsSha256!=AssetsSha256||declared.ConfigurationSha256!=ConfigurationSha256)
            throw new InvalidOperationException("SOURCE_READER_TRIAL_BINDING_MISMATCH");
        return new(ReaderProfile.CreateSourceTrial(Profile.Id,value.GetProperty("preset").GetString()!),
                   AssetsSha256,value.Clone());
    }
    internal void ValidateAssets(byte[] bytes) {
        if(sourceReaderTrial is {} trial) {
            WithSourceTrial(trial); // Recheck exact fixed record before any GPU initialization.
            SourcePanelIdentityMatcher.ValidateBinding(bytes,Profile);
            ValidateOfflineAssets(bytes);
            return;
        }
        // This guard precedes all GPU/model initialization. A new hash supplied
        // by the caller cannot authorize another layout with old calibration.
        Profile.RequireRuntimeCalibration();
        if(Profile.Id!=ReaderProfile.ShadowId||AssetsSha256!=LegacyAssetsSha256)
            throw new InvalidOperationException("READER_ASSETS_NOT_CALIBRATED");
        if(Hash(bytes)!=AssetsSha256)throw new InvalidOperationException("READER_ASSET_IDENTITY_MISMATCH");
        using var document=JsonDocument.Parse(bytes);
        var layout=document.RootElement.GetProperty("layout");
        if(layout.GetProperty("templateID").GetString()!=Profile.Template+".01"||
            layout.GetProperty("binding").GetProperty("layout").GetString()!=Profile.LayoutId||
            layout.GetProperty("binding").GetProperty("specID").GetInt32()!=258)
            throw new InvalidOperationException("READER_ASSET_LAYOUT_MISMATCH");
        Profile.ValidateLayout(layout);
    }
    // An explicit replay contract, never an alternate route into live Reader.
    internal void ValidateOfflineAssets(byte[] bytes) {
        if(Hash(bytes)!=AssetsSha256)throw new InvalidOperationException("READER_ASSET_IDENTITY_MISMATCH");
        using var document=JsonDocument.Parse(bytes);var root=document.RootElement;
        if(root.GetProperty("candidateSchema").GetString()!="reader-source-assets-candidate/1"||
            root.GetProperty("liveEnabled").GetBoolean()||root.GetProperty("calibration").ValueKind!=JsonValueKind.Null)
            throw new InvalidOperationException("OFFLINE_CANDIDATE_CONTRACT_MISMATCH");
        var layout=root.GetProperty("layout");
        if(layout.GetProperty("templateID").GetString()!=Profile.Template+".01"||
            layout.GetProperty("binding").GetProperty("layout").GetString()!=Profile.LayoutId||
            layout.GetProperty("binding").GetProperty("specID").GetInt32()!=(Profile.IsShadowFamily?258:266))
            throw new InvalidOperationException("READER_ASSET_LAYOUT_MISMATCH");
        Profile.ValidateLayout(layout);
    }
}
