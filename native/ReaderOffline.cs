using System.Text.Json;

namespace GpuDash;

internal sealed record ReaderFrameRef(string session,long revision,long generation,long ordinal);
internal sealed record ReaderOfflineSourceRow(ReaderFrameRef frame,string profile_identity,string layout_id,
    string assets_sha256,int base_spell_id,int fixed_slot,bool border_complete,string identity_fingerprint);
internal sealed record ReaderOfflineInput(string source,ReaderFrameRef frame,string profile_identity,string layout_id,
    string template_id,string assets_sha256,Dictionary<string,string> tokens,
    Dictionary<string,ReaderOfflineSourceRow> source_rows,Dictionary<string,bool?> effect_presence);
internal sealed record ReaderOfflineResult(string schema,string source,bool source_approved,bool live,object readerProfile,
    ReaderFrameRef frame,Fact[] facts,string[] faults);

// Historical manual-context rejection tests only. Runtime Reader no longer
// accepts this caller-constructible context; it consumes its own scoped matcher.
internal sealed record ReaderSourceVisualContext(string origin,string profile_id,string layout_id,
    string profile_identity,string assets_sha256,ReaderFrameRef frame,ReaderFrameRef expected_frame,
    Dictionary<string,ReaderOfflineSourceRow> rows);

internal sealed partial class Reader
{
    internal static string? SourceVisualFault(ReaderProfile profile,JsonElement layout,string row,ReaderSourceVisualContext? context,string? boundAssetSha256=null) {
        if(context is null||context.origin!="CALIBRATED_SAME_IMAGE_SOURCE_MATCH")return "SOURCE_VISUAL_IDENTITY_UNVERIFIED";
        if(string.IsNullOrWhiteSpace(context.profile_identity)||context.profile_id!=profile.Id||context.layout_id!=profile.LayoutId||context.frame!=context.expected_frame)
            return "SOURCE_VISUAL_FRAME_OR_PROFILE_MISMATCH";
        if(boundAssetSha256 is null||context.assets_sha256!=boundAssetSha256)return "SOURCE_VISUAL_ASSET_BINDING_MISMATCH";
        // Calibration is deliberately null for every new profile. This branch
        // cannot authorize a manual observation or inherit the old CAL.
        if(profile.Calibration is null)return "SOURCE_PROFILE_NOT_CALIBRATED";
        if(!ValidFrame(context.frame))return "SOURCE_VISUAL_FRAME_INVALID";
        return SourceRowFault(profile,layout,row,context.rows,context.frame,context.profile_identity,context.assets_sha256);
    }
    static bool ValidFrame(ReaderFrameRef frame)=>!string.IsNullOrWhiteSpace(frame.session)&&frame.revision>=0&&frame.generation>=0&&frame.ordinal>=1;
    static string? SourceRowFault(ReaderProfile profile,JsonElement layout,string row,
        IReadOnlyDictionary<string,ReaderOfflineSourceRow> rows,ReaderFrameRef frame,string identity,string assetSha) {
        if(!rows.TryGetValue(row,out var proof))return "SOURCE_ROW_PROOF_MISSING";
        var spec=layout.GetProperty("sourceRows").GetProperty(row);
        if(proof.frame!=frame||proof.profile_identity!=identity||proof.layout_id!=profile.LayoutId||proof.assets_sha256!=assetSha)
            return "SOURCE_ROW_FRAME_PROFILE_OR_ASSET_MISMATCH";
        if(proof.fixed_slot!=spec.GetProperty("fixedSlot").GetInt32()||proof.base_spell_id!=spec.GetProperty("baseSpellID").GetInt32()||
            proof.identity_fingerprint!=spec.GetProperty("identityFingerprint").GetString())return "SOURCE_ROW_IDENTITY_MISMATCH";
        return proof.border_complete?null:"SOURCE_ROW_BORDER_INCOMPLETE";
    }
    internal static ReaderOfflineResult ReadOfflineFacts(byte[] assets,ReaderBinding binding,ReaderOfflineInput input,
        ReaderFrameRef expectedFrame,string expectedProfileIdentity) {
        binding.ValidateOfflineAssets(assets);var profile=binding.Profile;
        if(!profile.HasSources)throw new InvalidOperationException("SOURCE_OFFLINE_PROFILE_REQUIRED");
        if(input.source!="OFFLINE_MANUAL_READER_FIXTURE")throw new InvalidOperationException("OFFLINE_SOURCE_KIND_REQUIRED");
        if(!ValidFrame(input.frame)||!ValidFrame(expectedFrame)||string.IsNullOrWhiteSpace(expectedProfileIdentity)||
            input.frame!=expectedFrame||input.profile_identity!=expectedProfileIdentity||
            input.layout_id!=profile.LayoutId||input.template_id!=profile.Template||input.assets_sha256!=binding.AssetsSha256)
            throw new InvalidOperationException("OFFLINE_FRAME_PROFILE_OR_ASSET_MISMATCH");
        using var document=JsonDocument.Parse(assets);var layout=document.RootElement.GetProperty("layout");
        var fields=layout.GetProperty("fields");var facts=new List<Fact>();var faults=new HashSet<string>();
        foreach(var field in fields.EnumerateObject()) {
            string name=field.Name,row=name.Split('.')[0],cell=profile.CellForField(name,field.Value);
            string text=input.tokens.GetValueOrDefault(cell,"");string status="unknown",reason;object? value=null;
            string? fault=profile.IsSourceRow(row)?SourceRowFault(profile,layout,row,input.source_rows,expectedFrame,expectedProfileIdentity,binding.AssetsSha256):null;
            if(fault!=null){reason=fault;faults.Add(row+":"+fault);}
            else if(name.EndsWith(".presence")) {
                value=input.effect_presence.GetValueOrDefault(row);status=value is null?"unknown":"known";
                reason=value is null?"OFFLINE_PRESENCE_NOT_TRANSCRIBED":"OFFLINE_MANUAL_PRESENCE_ONLY";
            }
            else if(profile.IsAbsentValue(name)&&input.effect_presence.GetValueOrDefault(row)==false)reason="NOT_APPLICABLE_ABSENT";
            else (status,value,reason)=profile.ParseOffline(name,text);
            facts.Add(new(name,field.Value.GetProperty("scope").GetString()!,status,status=="known"?value:null,reason,text,null));
        }
        return new("reader-offline-facts/1",input.source,false,false,binding.Wire,expectedFrame,facts.ToArray(),faults.OrderBy(x=>x,StringComparer.Ordinal).ToArray());
    }
}
