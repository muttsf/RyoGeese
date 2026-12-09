using System.Text.Json;
using System.Text.RegularExpressions;

namespace GpuDash;

// Runtime calibration belongs to a particular visual profile. A source-derived
// layout is useful offline, but must not inherit another profile's calibration.
internal sealed record ReaderCalibration(
    string Variant,int Width,int Height,double MinimumScale,double MaximumScale,
    double MarkerMinimum,double BorderMinimum,double DividerMinimum,
    double CellMargin,double CaptionHeight,double TemplateMinimum,double TemplateMargin,
    double OcrMinimum,double IconPresentMinimum,double IconAbsentMaximum,double NameAbsentMaximum);

internal sealed partial class ReaderProfile
{
    internal const string ShadowId="SHADOW-25-LEGACY",DemoId="DEMO-L5-BUFFS",ShadowSuppliesId="SHADOW-L17-BUFFS",
        ShadowSourcesId="SHADOW-L18-SOURCES",DemoSourcesId="DEMO-L6-SOURCES";
    internal static readonly string[] SourceFieldNames=Enumerable.Range(1,3)
        .SelectMany(i=>new[]{"current_id","k_current","usable","no_power"}.Select(s=>$"S{i}.{s}")).ToArray();
    internal static ReaderProfile Legacy { get; }=new(ShadowId,"priest.shadow.voidweaver.single",
        new[]{"A1.display","A3.display","A4.display","A5.display","A6.display","A2.charges","A2.recharge_display","A7.uses","A7.ready",
            "C1.hp_percent","C1.target_context","C2.current","C2.maximum","B1.presence","B1.seconds","B2.presence","B2.seconds","B3.presence","B3.seconds",
            "D1.presence","D1.seconds","D2.presence","D2.seconds","D3.presence","D3.seconds"},
        new[]{"B1","B2","B3","D1","D2","D3"},null,
        new("D_VISIBLE",578,306,1.3,1.46,.8,.82,.82,1.5,22,.965,.04,.85,.15,.01,3));
    // Main D4/D5 are a new visual layout. Legacy calibration never transfers.
    internal static ReaderProfile ShadowSupplies { get; }=new(ShadowSuppliesId,Legacy.Template,
        Legacy.FieldNames.Concat(new[]{"D4.presence","D4.seconds","D5.presence","D5.seconds"}).ToArray(),
        Legacy.EffectRows.Concat(new[]{"D4","D5"}).ToArray(),null,null);
    internal static ReaderProfile Demonology { get; }=new(DemoId,"warlock.demonology.diabolist.single",
        Enumerable.Range(1,7).Select(i=>$"A{i}.own_cd").Concat(new[]{"C1.hp_percent","C1.target_context","C2.current","C2.maximum","D1.stacks","D3.count"})
            .Concat(Enumerable.Range(1,5).Select(i=>$"D{i}.presence")).ToArray(),
        new[]{"D1","D2","D3","D4","D5"},
        Enumerable.Range(1,7).Select(i=>$"A{i}_value").Concat(new[]{"C1value","C2current","C2max"})
            .Concat(Enumerable.Range(1,5).Select(i=>$"D{i}_value")).ToArray(),null);
    internal static ReaderProfile ShadowSources { get; }=new(ShadowSourcesId,Legacy.Template,
        ShadowSupplies.FieldNames.Concat(SourceFieldNames).ToArray(),ShadowSupplies.EffectRows.ToArray(),null,null);
    internal static ReaderProfile DemonologySources { get; }=new(DemoSourcesId,Demonology.Template,
        Demonology.FieldNames.Concat(SourceFieldNames).ToArray(),Demonology.EffectRows.ToArray(),
        Demonology.explicitCells!.Concat(SourceFieldNames.Select(s=>s.Replace('.','_'))).ToArray(),null);

    internal string Id { get; }
    internal string Template { get; }
    internal string LayoutId=>Id==ShadowId?"L15":Id;
    internal bool IsShadowFamily=>Id is ShadowId or ShadowSuppliesId or ShadowSourcesId;
    internal bool IsDemoFamily=>Id is DemoId or DemoSourcesId;
    internal bool HasSources=>Id is ShadowSourcesId or DemoSourcesId;
    internal IReadOnlyList<int> SourceBaseSpellIds=>!HasSources?Array.Empty<int>():
        IsShadowFamily?Array.AsReadOnly(new[]{10060,228260,335467}):Array.AsReadOnly(new[]{1276452,105174,265187});
    internal bool IsSourceField(string name)=>HasSources&&SourceFieldNames.Contains(name);
    internal bool IsSourceRow(string row)=>HasSources&&(row is "S1" or "S2" or "S3");
    internal IReadOnlyList<string> FieldNames { get; }
    internal IReadOnlyList<string> EffectRows { get; }
    internal ReaderCalibration? Calibration { get; }
    readonly string[]? explicitCells;
    ReaderProfile(string id,string template,string[] fields,string[] effectRows,string[]? cells,ReaderCalibration? calibration) {
        Id=id;Template=template;FieldNames=Array.AsReadOnly(fields);EffectRows=Array.AsReadOnly(effectRows);
        explicitCells=cells;Calibration=calibration;
    }
    internal static ReaderProfile Select(string id)=>id switch {
        ShadowId=>Legacy,DemoId=>Demonology,ShadowSuppliesId=>ShadowSupplies,
        ShadowSourcesId=>ShadowSources,DemoSourcesId=>DemonologySources,
        _=>throw new ArgumentException("UNKNOWN_READER_PROFILE",nameof(id))
    };
    // Fixed desktop-trial parameters only. The catalog above stays null; no
    // caller supplies scale/origin, and Locate still measures current geometry.
    internal static ReaderProfile CreateSourceTrial(string id,string preset) {
        if(!IsSourceTrialPreset(preset))throw new InvalidOperationException("SOURCE_READER_TRIAL_PRESET_REQUIRED");
        if(id is not (DemoSourcesId or ShadowSourcesId))throw new InvalidOperationException("SOURCE_READER_TRIAL_PROFILE_REQUIRED");
        // R64 is an explicitly selected trial geometry domain, consistent with
        // the current UI geometry gate and fixed edge=3 prepare policy. It is
        // not inherited CAL and does not relax any title/ID/OCR/image guard.
        (double minimum,double maximum)=preset switch {
            "r64-source-geometry-r2"=>(1.3,1.46),
            _=>id==DemoSourcesId?(1.3699383387833668,1.370160313291108):
                                (1.3710073219879095,1.3710575189058845)
        };
        var source=Select(id);
        var parameters=new ReaderCalibration("D_VISIBLE",578,306,minimum,maximum,
            .8,.82,.82,1.5,22,.965,.04,.85,.15,.01,3);
        return new ReaderProfile(source.Id,source.Template,source.FieldNames.ToArray(),
            source.EffectRows.ToArray(),source.explicitCells is null?null:(string[])source.explicitCells.Clone(),parameters);
    }
    internal static bool IsSourceTrialPreset(string preset)=>preset is "r60-source-geometry-r1" or "r64-source-geometry-r2";
    internal void RequireRuntimeCalibration() {
        if(Calibration is null)throw new InvalidOperationException("READER_PROFILE_NOT_CALIBRATED:"+Id);
    }
    internal void ValidateLayout(JsonElement layout) {
        var names=layout.GetProperty("fields").EnumerateObject().Select(x=>x.Name).ToArray();
        if(names.Length!=FieldNames.Count||!names.ToHashSet().SetEquals(FieldNames))
            throw new InvalidOperationException("READER_PROFILE_FIELD_MISMATCH:"+Id);
        foreach(var cell in ReadCells(layout))if(!layout.GetProperty("cells").TryGetProperty(cell,out _))
            throw new InvalidOperationException("READER_PROFILE_CELL_MISSING:"+cell);
        if(HasSources) {
            var rows=layout.GetProperty("sourceRows");
            if(rows.EnumerateObject().Count()!=3)throw new InvalidOperationException("SOURCE_ROW_SHAPE_MISMATCH");
            for(int i=1;i<=3;i++) {
                string row="S"+i;var spec=rows.GetProperty(row);
                if(spec.GetProperty("baseSpellID").GetInt32()!=SourceBaseSpellIds[i-1]||
                    spec.GetProperty("fixedSlot").GetInt32()!=i||
                    spec.GetProperty("identityPolicy").GetString()!="PROFILE_LAYOUT_FIXED_SLOT_BORDER")
                    throw new InvalidOperationException("SOURCE_ROW_IDENTITY_MISMATCH:"+row);
                foreach(string suffix in new[]{"current_id","k_current","usable","no_power"}) {
                    string field=row+"."+suffix,cell=row+"_"+suffix;
                    if(layout.GetProperty("fields").GetProperty(field).GetProperty("cell").GetString()!=cell||
                        !layout.GetProperty("cells").TryGetProperty(spec.GetProperty("fullCells").GetProperty(suffix).GetString()!,out _))
                        throw new InvalidOperationException("SOURCE_ROW_CELL_BINDING_MISMATCH:"+field);
                }
            }
        }
    }
    internal string[] ReadCells(JsonElement layout)=>explicitCells is not null?(string[])explicitCells.Clone():
        layout.GetProperty("fields").EnumerateObject().Select(x=>x.Value.TryGetProperty("cell",out var c)?c.GetString():null)
            .Where(x=>x!=null).Cast<string>().Distinct().ToArray();
    internal HashSet<string> CaptionCells(JsonElement layout)=>IsShadowFamily?
        layout.GetProperty("captionCells").EnumerateObject().Select(x=>x.Name).ToHashSet():new();
    internal string CellForField(string name,JsonElement field)=>field.TryGetProperty("cell",out var cell)?cell.GetString()!:
        IsDemoFamily&&name.EndsWith(".presence")?name.Split('.')[0]+"_value":field.GetProperty("iconCell").GetString()!;
    internal bool IsDegradedField(string name)=>IsSourceField(name)|| (IsShadowFamily?(name=="A7.uses"||name.EndsWith(".seconds")):
        name is "D1.stacks" or "D3.count");
    internal bool IsAbsentValue(string name)=>IsShadowFamily?name.EndsWith(".seconds"):name is "D1.stacks" or "D3.count";

    internal bool NativeRetryCandidate(int mode,ReadToken token,int[] meta,int index)=>Id==ShadowId&&mode==0&&token.Confidence<.85&&
        Regex.IsMatch(token.Text,@"^[0-9]+$")&&meta[index*12+3]==token.Text.Length&&meta[index*12+4]==0;
    internal bool MaskCandidate(string cell,int mode,ReadToken token,ReadToken? native,int[] meta,int index) {
        if(Id!=ShadowId)return false; // No retry policy has been calibrated for Demo.
        int o=index*12;
        bool a5=cell=="A5_value"&&Regex.IsMatch(token.Text,@"^[0-9]{2}$");
        if(token.Confidence>=.85||meta[o]!=0||meta[o+1]!=0||meta[o+3]!=(a5?2:1)||meta[o+4]!=0)return false;
        bool allowed=a5||(cell=="A2_chg"?token.Text is "0" or "1" or "2":EffectRows.Any(row=>cell==row+"_value")&&token.Text=="0");
        if(!allowed)return false;
        return mode==1?cell!="A2_chg":mode==0&&meta[o+2]==0&&native is not null&&native.Text==token.Text&&native.Confidence<.85;
    }
    internal string MaskMethod(string cell)=>cell=="A2_chg"?"GPU_A2_MASK_AGREEMENT_RETRY":cell=="A5_value"?"GPU_A5_MASK_AGREEMENT_RETRY":"GPU_ZERO_MASK_AGREEMENT_RETRY";
    // Legacy keeps its exact confidence/retry policy. The source Demo catalog
    // stays offline-only until a nonnull calibration passes its runtime guards.
    // Source fields retain their separately checked same-frame reading route.
    internal (string,object?,string) Parse(string key,ReadToken token)=>Id==ShadowId?ParseShadow(key,token):
        Id==DemoId?("unknown",null,"READER_PROFILE_NOT_CALIBRATED"):
        HasSources&&!IsSourceField(key)&&Calibration is not null?ParseSourceDisplay(key,token):
        Id==DemoSourcesId&&!IsSourceField(key)?("unknown",null,"OFFLINE_LEXICAL_ONLY"):ParseOffline(key,token.Text);
    internal (string,object?,string) ParseOffline(string key,string text) {
        if(!FieldNames.Contains(key))return("unknown",null,"PROFILE_FIELD_UNSUPPORTED");
        if(IsSourceField(key)) {
            if(key.EndsWith(".current_id"))return Regex.IsMatch(text,@"^[1-9][0-9]*$")&&int.TryParse(text,out int id)&&id>0?
                ("known",id,"SOURCE_CURRENT_ID_LEXICAL_ONLY"):("unknown",null,"SOURCE_CURRENT_ID_UNAVAILABLE_OR_INVALID");
            return text switch {"0"=>("known",false,"SOURCE_FLAG_LEXICAL_ONLY"),"1"=>("known",true,"SOURCE_FLAG_LEXICAL_ONLY"),
                _=>("unknown",null,"SOURCE_FLAG_UNAVAILABLE_OR_INVALID")};
        }
        if(key.EndsWith(".presence"))return("unknown",null,"PRESENCE_REQUIRES_VISUAL_REGIONS");
        return IsShadowFamily?ParseShadow(key,new ReadToken(text,1,"OFFLINE_LEXICAL_NOT_OCR")):ParseDemoLexical(key,text);
    }

    // Explicit parser candidate: catalog CAL stays null. The Reader caller
    // must still prove current row health, geometry and numeric guards.
    // This method neither approves CAL nor changes the original token text.
    internal (string,object?,string) ParseDemoRuntime(string key,ReadToken token) {
        if(!HasSources||!IsDemoFamily)return("unknown",null,"DEMO_RUNTIME_SOURCE_PROFILE_REQUIRED");
        if(!FieldNames.Contains(key))return("unknown",null,"PROFILE_FIELD_UNSUPPORTED");
        if(IsSourceField(key))return("unknown",null,"DEMO_RUNTIME_ORDINARY_FIELD_REQUIRED");
        return ParseSourceDisplay(key,token);
    }
    // Both fixed source layouts use the same visible-value admission. These
    // candidate parameters do not approve catalog CAL or permit live binding.
    internal bool SupportsSourceDisplayRead=>HasSources&&
        Calibration is {} cal&&DemoRuntimeCalibrationValid(cal);
    internal (string,object?,string) ParseSourceDisplay(string key,ReadToken? token) {
        if(!HasSources)return("unknown",null,"SOURCE_PROFILE_REQUIRED");
        if(!FieldNames.Contains(key))return("unknown",null,"PROFILE_FIELD_UNSUPPORTED");
        if(IsSourceField(key))return("unknown",null,"SOURCE_ORDINARY_FIELD_REQUIRED");
        if(Calibration is not {} cal)return("unknown",null,"READER_PROFILE_NOT_CALIBRATED");
        if(!SupportsSourceDisplayRead)return("unknown",null,IsDemoFamily?"DEMO_RUNTIME_CALIBRATION_INVALID":"SOURCE_RUNTIME_PARAMETERS_INVALID");
        if(token is null||!double.IsFinite(token.Confidence)||token.Confidence<0||token.Confidence>1)
            return("unknown",null,"PROFILE_OCR_INVALID_CONFIDENCE");
        if(token.Confidence<Math.Max(.85,cal.OcrMinimum))return("unknown",null,"PROFILE_OCR_LOW_CONFIDENCE");
        if(token.Text is null)return("unknown",null,"VISIBLE_ERROR_OR_UNAVAILABLE_TOKEN");
        if(AllowsSourceDurationUnit(key)&&IsSourceDurationToken(token.Text))
            return("known",token.Text,"VISIBLE_DURATION_TOKEN");
        // Match the exact displayed spelling before the old lexical parser;
        // no whitespace/newline, Unicode digit or confidence-1 wrapper bridge.
        if(token.Text.Length!=0&&!token.Text.All(c=>c is >= '0' and <= '9')&&
            token.Text is not ("OK" or "NA" or "RPL" or "替换" or "—" or "-" or "NT" or "?" or "!" or "~" or "待绑" or "待显"))
            return("unknown",null,"OCR_UNSUPPORTED_OR_EMPTY_TOKEN");
        var parsed=IsDemoFamily?ParseDemoLexical(key,token.Text):ParseShadow(key,token);
        if(IsDemoFamily&&parsed.Item1=="known"&&parsed.Item2 is int number) {
            if(key=="C2.maximum"&&(number<1||number>5))return("unknown",null,"RESOURCE_MAXIMUM_OUT_OF_RANGE");
            if(key=="C2.current"&&(number<0||number>5))return("unknown",null,"RESOURCE_CURRENT_OUT_OF_RANGE");
        }
        return IsDemoFamily&&parsed.Item1=="known"?(parsed.Item1,parsed.Item2,"DEMO_RUNTIME_"+parsed.Item3):parsed;
    }
    // Only these fixed Shadow rows draw the old independent health stripe.
    // Missing a required declaration is a fault; rows that never draw one do
    // not invent a measurement or promote mask_probe regions to authority.
    internal bool RequiresSourceHealthRegion(string row)=>Id==ShadowSourcesId&&
        row is "A2" or "A3" or "A4" or "A5" or "A6" or "A7" or "B1" or "B2" or "B3" or "D1" or "D2" or "D3";
    internal bool AllowsSourceDurationUnit(string field)=>Id==ShadowSourcesId&&
        field is "B1.seconds" or "B2.seconds" or "B3.seconds";
    // Preserve the literal unit; a floor-displayed minute/hour is an interval,
    // not an exact second count. Only the existing B slots draw this format.
    internal static bool IsSourceDurationToken(string? text)=>text is {Length:>1}&&
        text[^1] is 'm' or 'h'&&text[0]!='0'&&text[..^1].All(c=>c is >= '0' and <= '9')&&
        int.TryParse(text[..^1],out int number)&&number>0;
    // Only a source profile with structurally legal candidate parameters may
    // distinguish readable C1 context. This does not establish target identity.
    internal bool SupportsSourceTargetContextObservation=>SupportsSourceDisplayRead;
    // Source-only candidate policy, pending N1/N2 pixel controls. prepare_cells
    // counts connected ink components, not characters. Never use this for the
    // Legacy equality guard or as proof that OCR/row health is correct.
    internal const int SourceComponentCountFactor=2;
    internal static string? SourceComponentCountFault(string? text,int components) {
        if(string.IsNullOrEmpty(text))return "NUMERIC_GLYPH_UNAVAILABLE";
        if(components<text.Length)return "NUMERIC_COMPONENTS_BELOW_TEXT";
        return (long)components>(long)SourceComponentCountFactor*text.Length?
            "NUMERIC_COMPONENTS_ABOVE_TEXT":null;
    }
    // Historical name retained: this structural parameter check is deliberately
    // reused by both source families' narrow candidates; it is not CAL.
    static bool DemoRuntimeCalibrationValid(ReaderCalibration cal)=>
        cal.Variant=="D_VISIBLE"&&cal.Width==578&&cal.Height==306&&
        double.IsFinite(cal.MinimumScale)&&double.IsFinite(cal.MaximumScale)&&
        cal.MinimumScale>0&&cal.MaximumScale>=cal.MinimumScale&&cal.CellMargin==1.5&&
        double.IsFinite(cal.CaptionHeight)&&cal.CaptionHeight>0&&cal.CaptionHeight<=cal.Height&&
        double.IsFinite(cal.MarkerMinimum)&&cal.MarkerMinimum>0&&cal.MarkerMinimum<=1&&
        double.IsFinite(cal.BorderMinimum)&&cal.BorderMinimum>0&&cal.BorderMinimum<=1&&
        double.IsFinite(cal.DividerMinimum)&&cal.DividerMinimum>0&&cal.DividerMinimum<=1&&
        double.IsFinite(cal.TemplateMinimum)&&cal.TemplateMinimum>0&&cal.TemplateMinimum<=1&&
        double.IsFinite(cal.TemplateMargin)&&cal.TemplateMargin>0&&cal.TemplateMargin<=1&&
        double.IsFinite(cal.OcrMinimum)&&cal.OcrMinimum>0&&cal.OcrMinimum<=1&&
        double.IsFinite(cal.IconPresentMinimum)&&cal.IconPresentMinimum>0&&cal.IconPresentMinimum<=1&&
        double.IsFinite(cal.IconAbsentMaximum)&&cal.IconAbsentMaximum>=0&&cal.IconAbsentMaximum<cal.IconPresentMinimum&&
        double.IsFinite(cal.NameAbsentMaximum)&&cal.NameAbsentMaximum>0;

    // Exact legacy lexical policy; compatibility wrappers in Reader use this.
    static (string,object?,string) ParseShadow(string key,ReadToken token) {
        string text=token.Text;if(token.Confidence<.85)return("unknown",null,"OCR_LOW_CONFIDENCE");
        if(text is "?" or "!" or "~")return("unknown",null,"VISIBLE_ERROR_TOKEN");
        if(key=="C1.target_context")return text=="NT"?("known","no_target","VISIBLE_NT"):("unknown",null,"TARGET_IDENTITY_NOT_PROVIDED");
        if(key=="C1.hp_percent"&&text=="NT")return("unknown",null,"NOT_APPLICABLE_NO_TARGET");
        string[] allowed=key.EndsWith(".display")||key=="A2.recharge_display"?new[]{"OK","NA","—","-"}:key=="A2.charges"?new[]{"NA","-"}:key=="A7.ready"?new[]{"OK","—","-"}:key=="A7.uses"?new[]{"—","-"}:Array.Empty<string>();
        if(allowed.Contains(text))return("known",text,"VISIBLE_TOKEN");
        if(Regex.IsMatch(text,@"^[0-9]+$")&&int.TryParse(text,out int n)){
            if(key=="A7.ready")return("unknown",null,"UNSUPPORTED_RDY_TOKEN");
            if(key=="C1.hp_percent"&&n>100)return("unknown",null,"PERCENT_OUT_OF_RANGE");
            if(key=="A2.charges"&&n>2)return("unknown",null,"CHARGES_OUT_OF_RANGE");
            return("known",n,"VISIBLE_INTEGER");
        }return("unknown",null,"OCR_UNSUPPORTED_OR_EMPTY_TOKEN");
    }
    // Offline lexical contract. Runtime source values use the finite-confidence
    // wrapper above; a visible literal does not establish action eligibility.
    internal (string,object?,string) ParseDemoLexical(string key,string text) {
        if(!IsDemoFamily)throw new InvalidOperationException("DEMO_LEXICAL_PROFILE_REQUIRED");
        if(!FieldNames.Contains(key))return("unknown",null,"PROFILE_FIELD_UNSUPPORTED");
        if(key.EndsWith(".presence"))return("unknown",null,"PRESENCE_REQUIRES_VISUAL_REGIONS");
        if(text is "?" or "!" or "~" or "待绑" or "待显" or "")return("unknown",null,"VISIBLE_ERROR_OR_UNAVAILABLE_TOKEN");
        if(key=="C1.target_context")return text=="NT"?("known","no_target","VISIBLE_NT"):("unknown",null,"TARGET_IDENTITY_NOT_PROVIDED");
        if(key=="C1.hp_percent"&&text=="NT")return("unknown",null,"NOT_APPLICABLE_NO_TARGET");
        bool cd=key.EndsWith(".own_cd");
        if(cd&&text is "OK" or "NA" or "替换" or "—")return("known",text,"VISIBLE_TOKEN");
        if(key=="A3.own_cd"&&text=="RPL")return("known",text,"VISIBLE_TOKEN");
        if(Regex.IsMatch(text,@"^[0-9]+$")&&int.TryParse(text,out int n)) {
            if(cd&&n==0)return("unknown",null,"LITERAL_CD_ZERO_NOT_OK");
            if(key=="C1.hp_percent"&&n>100)return("unknown",null,"PERCENT_OUT_OF_RANGE");
            return("known",n,"VISIBLE_INTEGER");
        }
        return("unknown",null,"OCR_UNSUPPORTED_OR_EMPTY_TOKEN");
    }
}
