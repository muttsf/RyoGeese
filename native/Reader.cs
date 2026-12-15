using System.Text.Json;

namespace GpuDash;

internal record Fact(string name,string scope,string status,object? value,string reason,string raw_text,double? confidence);
internal record RetryTrace(string cell,ReadToken first,ReadToken? native,ReadToken mask,bool accepted);
// Bounded failure evidence only. Never interpreted as a Fact or an identity receipt.
internal sealed record SourceIdFailure(string cell,string rawText,bool truncated,double? confidence,int[] metadata);
internal sealed record EffectPresenceFailure(string field,double?[] icon,double?[] name,int[] metadata,
    string rawText,bool truncated,double? confidence,double iconPresentMinimum,double iconAbsentMaximum,double nameAbsentMaximum,double ocrMinimum);
internal sealed record ReaderFailureEvidence(string schema,SourceIdFailure[] sourceIds,EffectPresenceFailure[] effects);
internal record ReadResult(Fact[] facts,Geometry geometry,string[] faults,double milliseconds,RetryTrace[]? retries=null,
    ReaderFailureEvidence? failureEvidence=null, TimingRead? timing=null, bool trinket13Ready=false);
internal sealed record TimingRead(string schema,string? meleeHaste,string? spellHaste,string? seconds);
internal sealed partial class Reader:IDisposable
{
    readonly JsonElement layout;
    readonly KernelModule kernels;
    readonly Ocr ocr;
    readonly string[] cells;
    readonly string[] cellRows;
    readonly HashSet<string> captions;
    readonly ReaderProfile profile;
    readonly string? sourceAssetSha256;
    readonly ReaderCalibration calibration;
    readonly SourceFlagMatcher? sourceFlagMatcher;
    readonly SourceTitleMatcher? sourceTitleMatcher;
    readonly SourcePanelIdentityMatcher? sourceIdentityMatcher;
    internal static readonly string[] EffectRows=ReaderProfile.Legacy.EffectRows.ToArray();
    readonly Dictionary<string,int> indices;
    readonly string[] refNames;
    readonly DeviceBuffer jobs,regionOutput;
    readonly DeviceBuffer band,scratch,images,metadata,refPixels,refSpecs,templateOutput;
    internal Reader(JsonElement assets,KernelModule kernels,int device,string profileRoot,ReaderProfile? profile=null,ReaderBinding? binding=null,byte[]? actualAssetBytes=null) {
        this.profile=profile??ReaderProfile.Legacy;
        // No instance field initializer may allocate GPU/OCR resources before
        // this gate, including jobs/regionOutput. Demo remains offline only.
        this.profile.RequireRuntimeCalibration();calibration=this.profile.Calibration!;
        if(binding is not null&&binding.Profile.Id!=this.profile.Id)throw new InvalidOperationException("READER_CONSTRUCTOR_BINDING_MISMATCH");
        byte[]? sourceBytes=null;
        if(this.profile.HasSources) {
            var source=BindSourceAssets(actualAssetBytes,this.profile,binding);
            sourceBytes=source.Bytes;assets=source.Assets;
        }
        sourceAssetSha256=binding?.AssetsSha256;
        layout=assets.GetProperty("layout");this.kernels=kernels;
        this.profile.ValidateLayout(layout);
        cells=this.profile.ReadCells(layout);
        if(this.profile.HasSources)cells=cells.Concat(new[]{"timing_id","timing_melee","timing_spell","timing_seconds"}).ToArray();
        cellRows=cells.Select(x=>x.Split('_')[0]).ToArray();
        captions=this.profile.CaptionCells(layout);
        indices=cells.Select((name,i)=>(name,i)).ToDictionary(x=>x.name,x=>x.i);
        if(this.profile.HasSources)SourceFlagMatcher.ValidateBinding(this.profile,sourceAssetSha256,layout);
        try {
        jobs=new(128*6*4);regionOutput=new(128*4*4,true);
        band=new(cells.Length*80*80*3);scratch=new(cells.Length*80*80*2*4);images=new(cells.Length*3*160*160*3);metadata=new(cells.Length*12*4,true);
        var refs=assets.GetProperty("tokens").GetProperty("samples").EnumerateArray().Concat(assets.GetProperty("fontTokens").GetProperty("samples").EnumerateArray()).ToArray();
        refNames=refs.Select(x=>x.GetProperty("token").GetString()!).ToArray();
        var pixels=new List<byte>();var sizes=new List<int>();
        foreach(var r in refs) {
            var mask=r.GetProperty("mask").EnumerateArray().Select(x=>x.GetString()!).ToArray();
            sizes.AddRange(new[]{pixels.Count,mask[0].Length,mask.Length});pixels.AddRange(string.Concat(mask).Select(x=>(byte)(x=='1'?1:0)));
        }
        refPixels=new(pixels.Count);refPixels.Upload(pixels.ToArray());refSpecs=new(sizes.Count*4);refSpecs.Upload(sizes.ToArray());templateOutput=new(cells.Length*refs.Length*4,true);
        ocr=new Ocr(assets,kernels,device,profileRoot);
        if(this.profile.HasSources) {
            sourceFlagMatcher=new(this.profile,sourceAssetSha256,layout);
            sourceTitleMatcher=new(this.profile);
            sourceIdentityMatcher=new(sourceBytes!,this.profile,kernels,ocr,sourceTitleMatcher);
        }
        } catch(Exception original) {
            var errors=ReleaseResources();
            if(errors.Count!=0)throw new AggregateException("READER_CONSTRUCTION_AND_CLEANUP_FAILED",new[]{original}.Concat(errors));
            throw;
        }
    }
    // Pure configuration binding, not runtime or CAL admission. The clone is
    // the sole source of layout, token references and OCR assets for this Reader.
    internal static (byte[] Bytes,JsonElement Assets) BindSourceAssets(byte[]? actualAssetBytes,ReaderProfile profile,ReaderBinding? binding) {
        if(!profile.HasSources||binding is null||binding.Profile.Id!=profile.Id||actualAssetBytes is null)
            throw new InvalidOperationException("SOURCE_READER_ORIGINAL_ASSETS_REQUIRED");
        var owned=(byte[])actualAssetBytes.Clone();
        SourcePanelIdentityMatcher.ValidateBinding(owned,profile);
        binding.ValidateOfflineAssets(owned);
        using var document=JsonDocument.Parse(owned);
        return(owned,document.RootElement.Clone());
    }
    internal double Warm()=>ocr.Warm();
    double[] Rect(string key)=>key switch {
        "timing_id"=>new double[]{368,96,56,24}, "timing_melee"=>new double[]{368,152,56,24},
        "timing_spell"=>new double[]{368,124,56,24},
        "timing_seconds"=>new double[]{368,40,56,24},
        _=>layout.GetProperty("cells").GetProperty(key).EnumerateArray().Select(x=>x.GetDouble()).ToArray()
    };
    static double[] ArrayRect(JsonElement e)=>e.EnumerateArray().Select(x=>x.GetDouble()).ToArray();
    internal ReadResult Read(DeviceBuffer image,int w,int h,Geometry geometry,ReaderFrameRef? frame) {
        if(!profile.HasSources)return ReadCore(image,w,h,geometry);
        var timer=System.Diagnostics.Stopwatch.StartNew();
        if(frame is null||string.IsNullOrWhiteSpace(frame.session)||frame.revision<0||frame.generation<0||frame.ordinal<1)
            return Failed(geometry,"SOURCE_CURRENT_FRAME_REQUIRED",timer.Elapsed.TotalMilliseconds);
        if(sourceIdentityMatcher is null)
            return Failed(geometry,"SOURCE_IDENTITY_MATCHER_REQUIRED",timer.Elapsed.TotalMilliseconds);
        if(image is null||image.Pointer==0)throw new ObjectDisposedException(nameof(image),"SOURCE_IMAGE_UNAVAILABLE");
        ReadResult? result=null;
        bool consumeEntered=false;
        try {
        sourceIdentityMatcher.ReadScoped(image,w,h,geometry,frame,observation=> {
            consumeEntered=true;
            if(!sourceIdentityMatcher.ValidateCurrent(observation,image,w,h,geometry,frame)) {
                result=Failed(geometry,"SOURCE_PANEL_IDENTITY_UNVERIFIED",timer.Elapsed.TotalMilliseconds,observation.Faults)
                    with{failureEvidence=SourceIdFailureEvidence(observation.Ids,observation.Faults)};
                return;
            }
            result=ReadCore(image,w,h,geometry,observation);
            if(!sourceIdentityMatcher.ValidateCurrent(observation,image,w,h,geometry,frame))
                result=Failed(geometry,"SOURCE_PANEL_IDENTITY_SCOPE_LOST",timer.Elapsed.TotalMilliseconds);
        });
        } catch(ArgumentException error) when(!consumeEntered&&error.GetType()==typeof(ArgumentException)&&(error.Message is
            "SOURCE_PANEL_IMAGE_GEOMETRY_OR_FRAME_INVALID" or "SOURCE_PANEL_PROJECTED_RECT_OUTSIDE_IMAGE" or
            "SOURCE_PANEL_ID_BAND_OUTSIDE_ORIGINAL_PREPARE_BOUND")) {
            return Failed(geometry,"SOURCE_PANEL_SCOPE_REJECTED",timer.Elapsed.TotalMilliseconds,new[]{error.Message});
        }
        return (result??Failed(geometry,"SOURCE_PANEL_IDENTITY_NOT_CONSUMED",timer.Elapsed.TotalMilliseconds))
            with{milliseconds=timer.Elapsed.TotalMilliseconds};
    }
    ReadResult ReadCore(DeviceBuffer image,int w,int h,Geometry geometry,SourcePanelIdentityMatcher.Observation? sourceIdentity=null) {
        var timer=System.Diagnostics.Stopwatch.StartNew();var global=new List<string>();var rowFault=new Dictionary<string,string>();
        if(geometry.Variant!=calibration.Variant)global.Add("PROFILE_MISMATCH_D_HIDDEN");
        if(geometry.Scale<calibration.MinimumScale||geometry.Scale>calibration.MaximumScale)global.Add("SCALE_OUT_OF_CAL_RANGE");
        if(geometry.Left<0||geometry.Top<0||geometry.Left+calibration.Width*geometry.Scale>w||geometry.Top+calibration.Height*geometry.Scale>h)global.Add("DASH_CLIPPED");
        if(global.Count!=0)return Failed(geometry,string.Join(';',global),timer.Elapsed.TotalMilliseconds);
        var checks=new List<(string key,int kind,int[] rect,int extra)>();
        foreach(var r in new (string,double[])[]{("TL",new double[]{8,292,8,8}),("L_vertical",new double[]{403,261,3,10}),("L_bottom",new double[]{403,261,10,3}),("BR1",new double[]{561,12,10,3}),("BR2",new double[]{561,6,10,3})})
            checks.Add((r.Item1,0,geometry.Pixels(r.Item2),0));
        foreach(var row in layout.GetProperty("rows").EnumerateObject().Where(x=>!x.Name.StartsWith('C')))
            checks.Add((row.Name,1,geometry.Pixels(ArrayRect(row.Value)),0));
        if(profile.HasSources)foreach(var row in layout.GetProperty("sourceRows").EnumerateObject())
            foreach(var cell in row.Value.GetProperty("fullCells").EnumerateObject())
                checks.Add((row.Name+":"+cell.Name,1,geometry.Pixels(Rect(cell.Value.GetString()!)),0));
        if(profile.HasSources)foreach(var key in new[]{"timing_id","timing_melee","timing_spell","timing_seconds"})
            checks.Add((key,1,geometry.Pixels(Rect(key)),0));
        foreach(var key in new[]{"C1label","C1value","C1locator","C2label","C2current","C2max"})checks.Add((key,1,geometry.Pixels(Rect(key)),0));
        foreach(var col in new (string,int)[]{("AB",145),("BC",287),("CD",431)}){
            int y=(int)Math.Round(geometry.Top+geometry.Scale*20),end=(int)Math.Round(geometry.Top+geometry.Scale*288);
            checks.Add((col.Item1,2,new[]{(int)Math.Round(geometry.Left+geometry.Scale*col.Item2),y,1,end-y},0));
        }
        if(!profile.HasSources) {
            foreach(var row in layout.GetProperty("healthSearchRegions").EnumerateObject())
                checks.Add(("health:"+row.Name,3,geometry.Pixels(ArrayRect(row.Value.GetProperty("searchRect"))),Math.Max(1,(int)Math.Round(4*geometry.Scale))));
        } else if(layout.TryGetProperty("healthSearchRegions",out var healthRegions)&&healthRegions.ValueKind==JsonValueKind.Object) {
            foreach(var row in healthRegions.EnumerateObject())if(TrySourceHealthRect(row.Value,out var rect))
                checks.Add(("health:"+row.Name,3,geometry.Pixels(rect),Math.Max(1,(int)Math.Round(4*geometry.Scale))));
        }
        foreach(var row in profile.EffectRows) {
            checks.Add(("icon:"+row,5,geometry.Pixels(Rect(row+"_icon")),0));
            checks.Add(("name:"+row,4,geometry.Pixels(ArrayRect(layout.GetProperty("nameSearchRegions").GetProperty(row).GetProperty("searchRect"))),0));
        }
        var ints=checks.SelectMany(j=>new[]{j.kind,j.rect[0],j.rect[1],j.rect[2],j.rect[3],j.extra}).ToArray();jobs.Upload(ints);
        kernels.Run("regions",checks.Count,Cuda.Ptr(image.Pointer),(ulong)w,(ulong)h,Cuda.Ptr(jobs.Pointer),(ulong)checks.Count,Cuda.Ptr(regionOutput.Pointer));
        var values=regionOutput.Metadata<float>(checks.Count*4);var measures=new Dictionary<string,float[]>();
        for(int i=0;i<checks.Count;i++){
            var check=checks[i];float[] v=values.Skip(4*i).Take(4).ToArray();measures[check.key]=v;
            if(check.kind==0&&v[0]<calibration.MarkerMinimum)global.Add("MARKER_MISMATCH_"+check.key);
            if(check.kind==1&&v.Any(x=>x<calibration.BorderMinimum))rowFault[check.key]="ROW_BORDER_MISSING_OR_OCCLUDED";
            if(check.kind==2&&v[0]<calibration.DividerMinimum)global.Add("COLUMN_DIVIDER_MISMATCH_"+check.key);
        }
        if(global.Count!=0)return Failed(geometry,string.Join(';',global),timer.Elapsed.TotalMilliseconds);
        int margin=Math.Max(2,(int)Math.Round(calibration.CellMargin*geometry.Scale));
        jobs.Upload(cells.SelectMany(c=>geometry.Pixels(Rect(c)).Concat(new[]{margin,captions.Contains(c)?Math.Max(1,(int)Math.Round(calibration.CaptionHeight*geometry.Scale))-margin:0})).ToArray());
        kernels.Run("prepare_cells",cells.Length,Cuda.Ptr(image.Pointer),(ulong)w,(ulong)h,Cuda.Ptr(jobs.Pointer),(ulong)cells.Length,Cuda.Ptr(band.Pointer),Cuda.Ptr(scratch.Pointer),Cuda.Ptr(images.Pointer),Cuda.Ptr(metadata.Pointer));
        var meta=metadata.Metadata<int>(cells.Length*12);
        kernels.Run("template_scores",cells.Length*refNames.Length,Cuda.Ptr(images.Pointer),Cuda.Ptr(metadata.Pointer),(ulong)cells.Length,Cuda.Ptr(refPixels.Pointer),Cuda.Ptr(refSpecs.Pointer),(ulong)refNames.Length,Cuda.Ptr(templateOutput.Pointer));
        var match=templateOutput.Metadata<float>(cells.Length*refNames.Length);
        var presence=new Dictionary<string,bool?>();var presenceReason=new Dictionary<string,string>();
        foreach(var row in profile.EffectRows){
            float frac=measures["icon:"+row][0],bright=measures["name:"+row][0];bool empty=meta[indices[row+"_value"]*12]!=0;
            presence[row]=frac>calibration.IconPresentMinimum?true:frac<calibration.IconAbsentMaximum&&bright<calibration.NameAbsentMaximum&&empty?false:null;
            presenceReason[row]=presence[row]==true?"ICON_CONTENT":presence[row]==false?"NORMAL_COMPLETE_BLANK":"CONTENT_OR_BLANK_CONFLICT";
        }
        var sourceFlags=sourceFlagMatcher?.Match(image,w,h,geometry).ToDictionary(x=>x.cell_id);
        var sourceFlagCells=profile.HasSources?ReaderProfile.SourceFieldNames.Where(x=>!x.EndsWith(".current_id"))
            .Select(x=>x.Replace('.','_')).ToHashSet():new HashSet<string>();
        var tokens=new Dictionary<int,ReadToken>();var need=new List<(int cell,int mode)>();
        var sourceIds=sourceIdentity?.Ids.ToDictionary(x=>x.Cell);
        for(int i=0;i<cells.Length;i++){
            // Reuse the IDs read by the current joint matcher. Reading them a
            // second time could disagree about a base/replacement identity.
            if(sourceIds is not null&&sourceIds.TryGetValue(cells[i],out var sourceId)) {
                tokens[i]=new(sourceId.RawText,sourceId.Confidence,"GPU_JOINT_SOURCE_IDENTITY_CANDIDATE");
                continue;
            }
            // These nine fields use the scoped original-pixel matcher only.
            // A failed match never enters token templates, OCR or its retries.
            if(sourceFlagCells.Contains(cells[i])) {
                if(sourceFlags is not null&&sourceFlags.TryGetValue(cells[i],out var flag)&&flag.token is not null)
                    tokens[i]=new(flag.token,1,"GPU_SOURCE_BINARY_EXACT_CANDIDATE");
                continue;
            }
            string row=cellRows[i];if(presence.GetValueOrDefault(row)==false||meta[i*12]!=0)continue;
            var ranked=Enumerable.Range(0,refNames.Length).GroupBy(j=>refNames[j]).Select(g=>(token:g.Key,score:g.Max(j=>match[i*refNames.Length+j]))).OrderByDescending(x=>x.score).ToArray();
            if(ranked[0].score>=calibration.TemplateMinimum&&ranked[0].score-(ranked.Length>1?ranked[1].score:0)>=calibration.TemplateMargin)tokens[i]=new(ranked[0].token,ranked[0].score,"GPU_CAL_TOKEN_TEMPLATE");
            else if(meta[i*12+1]==0)need.Add((i,meta[i*12+2]==0?0:1));
        }
        foreach(var t in ocr.Read(images,meta,need))tokens[t.Key]=t.Value;
        var retry=need.Where(x=>profile.NativeRetryCandidate(x.mode,tokens[x.cell],meta,x.cell)).Select(x=>(x.cell,1)).ToList();
        var secondary=ocr.Read(images,meta,retry);
        foreach(var t in secondary)if(t.Value.Text==tokens[t.Key].Text&&t.Value.Confidence>=calibration.OcrMinimum)tokens[t.Key]=t.Value with{Method="GPU_NUMERIC_CONFIRMED_RETRY"};
        // Bounded same-image agreement: A2 charges, effect zeros, A5 two-digit CD.
        // The numeric result must agree; never infer values from prior facts.
        var masked=need.Where(x=>profile.MaskCandidate(cells[x.cell],x.mode,tokens[x.cell],secondary.GetValueOrDefault(x.cell),meta,x.cell)).Select(x=>(x.cell,2)).ToList();
        var traces=new List<RetryTrace>();
        foreach(var t in ocr.Read(images,meta,masked)) {
            var first=tokens[t.Key];bool accepted=t.Value.Text==first.Text&&t.Value.Confidence>=calibration.OcrMinimum;
            traces.Add(new(cells[t.Key],first,secondary.GetValueOrDefault(t.Key),t.Value,accepted));
            if(accepted)tokens[t.Key]=t.Value with{Method=profile.MaskMethod(cells[t.Key])};
        }
        // New source panels can display an initialization/error mask in an
        // aura row. Its label can look like icon content. Require the current
        // current value rendering too, independently of historical health
        // calibration metadata. B rows retain their displayed m/h units.
        ReaderFailureEvidence? failureEvidence=null;
        if(profile.HasSources)foreach(string row in profile.EffectRows) {
            int index=indices[row+"_value"];
            (presence[row],presenceReason[row])=SourceEffectPresence(
                measures.GetValueOrDefault("icon:"+row),measures.GetValueOrDefault("name:"+row),
                meta.Skip(index*12).Take(12).ToArray(),tokens.GetValueOrDefault(index),calibration,profile.AllowsSourceDurationUnit(row+".seconds"));
            if(profile.Id==ReaderProfile.DemoSourcesId&&row=="D2"&&presenceReason[row]=="CONTENT_OR_BLANK_CONFLICT")
                failureEvidence=EffectFailureEvidence(measures.GetValueOrDefault("icon:"+row),measures.GetValueOrDefault("name:"+row),
                    meta.Skip(index*12).Take(12).ToArray(),tokens.GetValueOrDefault(index),calibration);
        }
        var facts=new List<Fact>();
        foreach(var field in layout.GetProperty("fields").EnumerateObject()){
            string name=field.Name,row=name.Split('.')[0],cell=profile.CellForField(name,field.Value);
            string scope=field.Value.GetProperty("scope").GetString()!;
            ReadToken token=indices.TryGetValue(cell,out int index)?tokens.GetValueOrDefault(index,new("",0,"UNREAD")):new("",0,"UNREAD");
            string? fault=row.StartsWith('C')?rowFault.GetValueOrDefault(cell)??rowFault.GetValueOrDefault(row+"label"):rowFault.GetValueOrDefault(row);
            if(profile.IsSourceRow(row)) {
                fault??=rowFault.FirstOrDefault(x=>x.Key.StartsWith(row+":",StringComparison.Ordinal)).Value;
            }
            // Preserve the Legacy contract. Source rows never inherit its
            // missing-measurement zero. Fixed source drawing types determine
            // whether a real independent health region is required below.
            float health=profile.HasSources?float.NaN:measures.GetValueOrDefault("health:"+row,new float[4])[0];
            string? healthFault=profile.HasSources?SourceHealthFault(profile,layout,measures,name,sourceIdentity?.IsMatched==true):null;
            object? value=null;string reason,status="unknown";
            if(fault!=null)reason=fault;
            // A verified visible NT is a negative-only context signal. Do not
            // hide it behind an undrawn C1 stripe. The HP field separately
            // records its visible percentage; it does not establish identity.
            else if(name=="C1.target_context"&&SourceNoTargetExclusion(profile,token,meta,index*12,sourceIdentity?.IsMatched==true)) {
                status="known";value="no_target";reason="VISIBLE_NT_NEGATIVE_ONLY";
            }
            // A current, guarded percentage spelling can distinguish readable
            // context from failed observation. Target identity remains UNKNOWN;
            // the separate visible HP value carries no identity permission.
            else if(name=="C1.target_context"&&SourceTargetContextObservation(profile,token,meta,index*12,sourceIdentity?.IsMatched==true))
                reason="TARGET_IDENTITY_NOT_PROVIDED";
            // Failed context observation never falls through to Shadow's old
            // permissive non-NT lexical reason. A percent is not an identity.
            else if(profile.HasSources&&name=="C1.target_context")reason="SOURCE_CONTEXT_NOT_OBSERVED";
            else if(healthFault is not null)reason=healthFault;
            else if(!profile.HasSources&&(health is 2 or 3))reason="PLUGIN_HEALTH_ERROR_OR_UNREADABLE";
            else if(!profile.HasSources&&health==1&&profile.IsDegradedField(name))reason="PLUGIN_FIELD_DEGRADED";
            else if(sourceFlagCells.Contains(cell)&&
                (sourceFlags is null||!sourceFlags.TryGetValue(cell,out var sourceFlag)||sourceFlag.token is null))
                reason=sourceFlags?.GetValueOrDefault(cell)?.reason??"SOURCE_BINARY_RESULT_MISSING";
            else if(name.EndsWith(".presence")){value=presence[row];status=value is null?"unknown":"known";reason=presenceReason[row];}
            else if(profile.IsAbsentValue(name)&&presence[row]==false)reason="NOT_APPLICABLE_ABSENT";
            else {
                (status,value,reason)=profile.HasSources&&(!double.IsFinite(token.Confidence)||token.Confidence<0||token.Confidence>1)?
                    ("unknown",null,"PROFILE_OCR_INVALID_CONFIDENCE"):
                    profile.Id!=ReaderProfile.ShadowId&&token.Confidence<(profile.HasSources?Math.Max(.85,calibration.OcrMinimum):calibration.OcrMinimum)?
                    ("unknown",null,"PROFILE_OCR_LOW_CONFIDENCE"):profile.Parse(name,token);
                if(status=="known"&&(value is int||profile.IsSourceField(name)&&value is bool||profile.HasSources&&value is string)){
                    string? glyphFault=ValueGlyphFault(token.Text,meta,index*12,profile.HasSources);
                    if(glyphFault is not null)(status,value,reason)=("unknown",null,glyphFault);
                }
            }
            if(status=="known"&&sourceIds is not null&&sourceIds.ContainsKey(cell)&&name.EndsWith(".current_id"))
                reason="GPU_JOINT_SOURCE_CURRENT_ID";
            facts.Add(new(name,scope,status,status=="known"?value:null,reason,token.Text,token.Confidence));
        }
        TimingRead? timing=null;
        if(profile.HasSources && sourceIdentity?.IsMatched==true) {
            string? ReadTiming(string key) {
                int index=indices[key];
                var token=tokens.GetValueOrDefault(index);
                if(rowFault.ContainsKey(key)||token is null||!double.IsFinite(token.Confidence)||
                    token.Confidence<calibration.OcrMinimum)return null;
                int offset=index*12;
                // A decimal point can have fewer than the six pixels needed to
                // count as a component. Its literal must still be read by OCR.
                int required=token.Text.Count(char.IsAsciiDigit);
                if(meta[offset+1]!=0||meta[offset+4]!=0||required==0||meta[offset+3]<required||
                    meta[offset+3]>2*token.Text.Length)return null;
                return token.Text;
            }
            if(ReadTiming("timing_id")=="217") {
                string? DecimalCell(string key) {
                    var v=ReadTiming(key);
                    return v!=null&&System.Text.RegularExpressions.Regex.IsMatch(v,@"\A-?(?:0|[1-9][0-9]{0,2})\.[0-9]{2}\z")?v:null;
                }
                timing=new("dash-timing/1",DecimalCell("timing_melee"),DecimalCell("timing_spell"),DecimalCell("timing_seconds"));
            }
        }
        bool ready=global.Count==0 && ReadTrinket13(image,w,h,geometry,kernels,ocr,jobs,band,scratch,images,metadata);
        return new(facts.ToArray(),geometry,global.ToArray(),timer.Elapsed.TotalMilliseconds,traces.ToArray(),failureEvidence,timing,ready);
    }
    // All panels reserve the same borderless header cell (454,1,42,18 from top left).
    // Reuse scratch only after the panel's own OCR and retries have completed, so
    // this optional token cannot change batching, field order or panel admission.
    internal static bool ReadTrinket13(DeviceBuffer image,int width,int height,Geometry geometry,
        KernelModule kernel,Ocr ocr,DeviceBuffer jobs,DeviceBuffer band,DeviceBuffer scratch,
        DeviceBuffer images,DeviceBuffer metadata) {
        var r=geometry.Pixels(new double[]{454,306-1-18,42,18});
        if(r[0]<0||r[1]<0||r[0]+r[2]>width||r[1]+r[3]>height||
           r[2] is <5 or >82||r[3] is <5 or >82)return false;
        jobs.Upload(new[]{r[0],r[1],r[2],r[3],1,0});
        kernel.Run("prepare_cells",1,Cuda.Ptr(image.Pointer),(ulong)width,(ulong)height,Cuda.Ptr(jobs.Pointer),
                   1UL,Cuda.Ptr(band.Pointer),Cuda.Ptr(scratch.Pointer),Cuda.Ptr(images.Pointer),Cuda.Ptr(metadata.Pointer));
        var meta=metadata.Metadata<int>(12);
        if(meta[0]!=0||ValueGlyphFault("13",meta,0)!=null)return false;
        var token=ocr.Read(images,meta,new(){(0,meta[2]==0?0:1)}).GetValueOrDefault(0);
        return token is {Text:"13", Confidence: >=.96 and <=1};
    }
    internal static ReaderFailureEvidence? SourceIdFailureEvidence(
        IReadOnlyList<SourcePanelIdentityMatcher.IdObservation> ids,IReadOnlyList<string> faults) {
        var samples=new List<SourceIdFailure>();
        for(int slot=1;slot<=3;slot++) {
            string cell=$"S{slot}_current_id";
            if(!faults.Contains($"S{slot}:SOURCE_PANEL_ID_LITERAL_INVALID"))continue;
            var id=ids.FirstOrDefault(x=>x.Cell==cell);if(id is null)continue;
            string text=id.RawText??"";
            samples.Add(new(cell,text[..Math.Min(text.Length,32)],text.Length>32,
                double.IsFinite(id.Confidence)?id.Confidence:null,id.Metadata?.Take(12).ToArray()??Array.Empty<int>()));
        }
        return samples.Count==0?null:new("reader-failure-evidence/1",samples.ToArray(),Array.Empty<EffectPresenceFailure>());
    }
    internal static ReaderFailureEvidence EffectFailureEvidence(float[]? icon,float[]? name,int[] meta,ReadToken? token,ReaderCalibration cal) {
        static double?[] Safe(float[]? values)=>(values??Array.Empty<float>()).Take(4)
            .Select(x=>float.IsFinite(x)?(double?)x:null).ToArray();
        string text=token?.Text??"";double confidence=token?.Confidence??double.NaN;
        return new("reader-failure-evidence/1",Array.Empty<SourceIdFailure>(),new[]{new EffectPresenceFailure(
            "D2.presence",Safe(icon),Safe(name),meta.Take(12).ToArray(),text[..Math.Min(text.Length,32)],text.Length>32,
            double.IsFinite(confidence)?confidence:null,cal.IconPresentMinimum,cal.IconAbsentMaximum,cal.NameAbsentMaximum,cal.OcrMinimum)});
    }
    // The original numeric guard also applies to source visible strings
    // (OK/NA/RPL/dash); a recognized word still needs a complete glyph.
    internal static string? ValueGlyphFault(string? text,int[]? metadata,int offset,bool sourceComponents=false) {
        if(text is null||metadata is null||offset<0||offset>metadata.Length-12||metadata[offset+1]!=0)
            return "NUMERIC_GLYPH_UNAVAILABLE";
        if(metadata[offset+4]!=0)return "NUMERIC_GLYPH_TOUCHES_BOUNDARY";
        if(sourceComponents)return ReaderProfile.SourceComponentCountFault(text,metadata[offset+3]);
        return metadata[offset+3]!=text.Length?"NUMERIC_CHARACTER_COUNT_MISMATCH":null;
    }
    internal static bool SourceNoTargetExclusion(ReaderProfile profile,ReadToken? token,int[]? metadata,int offset,bool activeJointIdentity) {
        if(!profile.SupportsSourceDisplayRead||!activeJointIdentity||token?.Text!="NT"||
            !double.IsFinite(token.Confidence)||token.Confidence<Math.Max(.85,profile.Calibration!.OcrMinimum)||token.Confidence>1||
            ValueGlyphFault(token.Text,metadata,offset,true) is not null||metadata![offset]!=0)return false;
        var parsed=profile.Parse("C1.target_context",token);
        return parsed.Item1=="known"&&Equals(parsed.Item2,"no_target")&&
            parsed.Item3==(profile.IsDemoFamily?"DEMO_RUNTIME_VISIBLE_NT":"VISIBLE_NT");
    }
    internal static bool SourceTargetContextObservation(ReaderProfile profile,ReadToken? token,int[]? metadata,int offset,bool activeJointIdentity) {
        if(!profile.SupportsSourceTargetContextObservation||!activeJointIdentity||token?.Text is not {Length:>0 and <=3} text||
            !double.IsFinite(token.Confidence)||token.Confidence<profile.Calibration!.OcrMinimum||token.Confidence>1||
            text[0]=='0'||!text.All(c=>c is >= '0' and <= '9')||!int.TryParse(text,out int number)||number is <1 or >100||
            ValueGlyphFault(text,metadata,offset,true) is not null||metadata![offset]!=0)return false;
        // Keep the original token confidence gate above: Shadow's offline
        // lexical wrapper constructs a token at confidence 1. Parse still
        // checks the integer, not its permissive old non-NT context reason.
        var parsed=profile.Parse("C1.hp_percent",token);
        return parsed.Item1=="known"&&parsed.Item2 is int value&&value==number&&
            parsed.Item3==(profile.Id==ReaderProfile.DemoSourcesId?"DEMO_RUNTIME_VISIBLE_INTEGER":"VISIBLE_INTEGER");
    }
    // Stateless interpretation of one image's existing region/prepare/OCR
    // outputs. Neither a caller's arrays nor a successful result authorize a
    // profile, health exemption, identity receipt or runtime asset.
    internal static (bool?,string) SourceEffectPresence(float[]? icon,float[]? name,int[]? meta,ReadToken? token,ReaderCalibration cal,bool durationUnits=false) {
        if(!double.IsFinite(cal.IconAbsentMaximum)||!double.IsFinite(cal.IconPresentMinimum)||
            !double.IsFinite(cal.NameAbsentMaximum)||!double.IsFinite(cal.OcrMinimum)||
            cal.IconAbsentMaximum<0||cal.IconAbsentMaximum>=cal.IconPresentMinimum||cal.IconPresentMinimum>1||
            cal.NameAbsentMaximum<=0||cal.OcrMinimum<=0||cal.OcrMinimum>1)
            return(null,"SOURCE_PRESENCE_THRESHOLDS_UNAVAILABLE");
        if(icon is null||name is null||icon.Length!=4||name.Length!=4||
            icon.Any(x=>!float.IsFinite(x))||name.Any(x=>!float.IsFinite(x))||
            icon[0]<0||icon[0]>1||name[0]<0||meta is null||meta.Length!=12||meta.Any(x=>x<0)||
            meta[0]>1||meta[1]>2||meta[2]>1||meta[4]>1)
            return(null,"SOURCE_PRESENCE_MEASUREMENT_UNAVAILABLE");
        bool empty=meta[0]==1&&meta[1]==0&&meta[2]==0&&meta[3]==0&&meta[4]==0;
        // prepare_cells retains the original x2+20 dimensions after removing
        // an edge, then returns m1=1 when the cleaned band has fewer than two
        // ink pixels. Only this complete producer state is another blank path.
        bool cleanedEmpty=meta[0]==0&&meta[1]==1&&meta[2]==1&&meta[3]==0&&meta[4]==0&&
            meta[5]>=22&&meta[5]<=160&&meta[5]%2==0&&meta[6]>=22&&meta[6]<=160&&meta[6]%2==0&&
            meta[7]==0&&meta[8]==0&&meta[9]==0&&meta[10]==0&&meta[11]==0;
        empty|=cleanedEmpty;
        if(empty&&!string.IsNullOrEmpty(token?.Text))return(null,"CONTENT_OR_BLANK_CONFLICT");
        if(icon[0]<cal.IconAbsentMaximum&&name[0]<cal.NameAbsentMaximum&&empty)
            return(false,"NORMAL_COMPLETE_BLANK");
        bool number=token is not null&&double.IsFinite(token.Confidence)&&token.Confidence>=cal.OcrMinimum&&
            token.Confidence<=1&&token.Text is {Length:>0}&&
            (token.Text.All(c=>c is >= '0' and <= '9')&&int.TryParse(token.Text,out _)||durationUnits&&ReaderProfile.IsSourceDurationToken(token.Text))&&
            meta[0]==0&&meta[1]==0&&meta[4]==0;
        // meta[2] selects the existing OCR cleanup channel; it is not a health
        // bit and does not independently establish presence for a number.
        if(icon[0]>cal.IconPresentMinimum&&name[0]>=cal.NameAbsentMaximum&&number) {
            string? countFault=ReaderProfile.SourceComponentCountFault(token!.Text,meta[3]);
            return countFault is null?(true,durationUnits&&ReaderProfile.IsSourceDurationToken(token!.Text)?
                "ICON_NAME_AND_CURRENT_DURATION":"ICON_NAME_AND_CURRENT_INTEGER"):(null,countFault);
        }
        return(null,"CONTENT_OR_BLANK_CONFLICT");
    }
    internal static bool TrySourceHealthRect(JsonElement declaration,out double[] rect) {
        rect=Array.Empty<double>();
        if(declaration.ValueKind!=JsonValueKind.Object||!declaration.TryGetProperty("searchRect",out var value)||
            value.ValueKind!=JsonValueKind.Array||value.GetArrayLength()!=4)return false;
        var values=new List<double>();
        foreach(var item in value.EnumerateArray()) {
            if(item.ValueKind!=JsonValueKind.Number||!item.TryGetDouble(out double number)||!double.IsFinite(number))return false;
            values.Add(number);
        }
        if(values[0]<0||values[1]<0||values[2]<=0||values[3]<=0||values[0]+values[2]>578||values[1]+values[3]>306)return false;
        rect=values.ToArray();return true;
    }
    // Pure measurement semantics only. Returning null is not CAL or admission.
    internal static string? SourceHealthMeasurementFault(float[]? measurement,bool degradedField) {
        if(measurement is null||measurement.Length!=4)return "SOURCE_HEALTH_MEASUREMENT_MISSING";
        if(measurement.Any(value=>!float.IsFinite(value)))return "SOURCE_HEALTH_MEASUREMENT_NONFINITE";
        float state=measurement[0];
        if(state!=0&&state!=1&&state!=2&&state!=3)return "SOURCE_HEALTH_MEASUREMENT_ILLEGAL";
        if(state is 2 or 3)return "PLUGIN_HEALTH_ERROR_OR_UNREADABLE";
        if(state==1&&degradedField)return "PLUGIN_FIELD_DEGRADED";
        return null;
    }
    internal static string? SourceHealthFault(ReaderProfile profile,JsonElement currentLayout,
        IReadOnlyDictionary<string,float[]> measures,string field,bool activeJointIdentity) {
        if(!profile.HasSources)return null;
        if(!profile.FieldNames.Contains(field))return "PROFILE_FIELD_UNSUPPORTED";
        string row=field.Split('.')[0];
        // S1-S3 do not use the old health stripe. Their exemption exists only
        // inside the active joint receipt (title/IDs/12 white borders); the
        // original exact flag/glyph and numeric guards still run afterwards.
        if(profile.IsSourceRow(row))return activeJointIdentity?null:"SOURCE_HEALTH_JOINT_IDENTITY_REQUIRED";
        if(!profile.SupportsSourceDisplayRead)return "SOURCE_RUNTIME_PARAMETERS_REQUIRED";
        if(!activeJointIdentity)return "SOURCE_HEALTH_JOINT_IDENTITY_REQUIRED";
        // Trust the fixed layout's visible output. A row which never draws an
        // independent stripe needs no invented stripe or CAL metadata receipt.
        if(!profile.RequiresSourceHealthRegion(row))return null;
        if(!currentLayout.TryGetProperty("healthSearchRegions",out var regions)||regions.ValueKind!=JsonValueKind.Object||
            !regions.TryGetProperty(row,out var declaration)||!TrySourceHealthRect(declaration,out _))
            return "SOURCE_HEALTH_REGION_UNDECLARED";
        float[]? measurement=measures.GetValueOrDefault("health:"+row);
        if(measurement is null)return "SOURCE_HEALTH_MEASUREMENT_MISSING";
        string? fault=SourceHealthMeasurementFault(measurement,profile.IsDegradedField(field));
        if(fault is not null)return fault;
        if(measurement[1]<0||measurement[2]!=0||measurement[3]!=0)return "SOURCE_HEALTH_MEASUREMENT_ILLEGAL";
        // Preserve the original degraded-field distinction. State 0 with a
        // nonzero color count still is not a clean measurement.
        return measurement[0]==0&&measurement[1]>0?"SOURCE_HEALTH_COLOR_PRESENT":null;
    }
    internal static bool MaskCandidate(string cell,int mode,ReadToken token,ReadToken? native,int[] meta,int index)=>
        ReaderProfile.Legacy.MaskCandidate(cell,mode,token,native,meta,index);
    ReadResult Failed(Geometry g,string reason,double ms,IEnumerable<string>? details=null) {
        // Semantic consumers cap fact.reason at 240. Keep complete diagnostics
        // separately, even when many identity borders fail in the same frame.
        string factReason=reason.Length<=200?reason:reason[..200];
        return new(layout.GetProperty("fields").EnumerateObject().Select(f=>new Fact(f.Name,
            f.Value.GetProperty("scope").GetString()!,"unknown",null,factReason,"",null)).ToArray(),g,
            new[]{reason}.Concat(details??Array.Empty<string>()).ToArray(),ms);
    }
    internal static (string,object?,string) Parse(string key,ReadToken token)=>ReaderProfile.Legacy.Parse(key,token);
    List<Exception> ReleaseResources() {
        var errors=new List<Exception>();
        foreach(var resource in new IDisposable?[]{sourceIdentityMatcher,sourceTitleMatcher,sourceFlagMatcher,ocr,jobs,regionOutput,band,scratch,images,metadata,refPixels,refSpecs,templateOutput}) {
            try{resource?.Dispose();}catch(Exception error){errors.Add(error);}
        }
        return errors;
    }
    public void Dispose(){var errors=ReleaseResources();if(errors.Count!=0)throw new AggregateException("READER_CLEANUP_FAILED",errors);}
}
