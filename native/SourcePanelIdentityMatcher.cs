using System.Globalization;
using System.Security.Cryptography;
using System.Text.Json;

namespace GpuDash;

// Development-only joint visual identity. This does not create Reader facts,
// ReaderSourceVisualContext, a calibration, or a live/configuration authority.
internal sealed class SourcePanelIdentityMatcher:IDisposable
{
    const string ShadowAsset="f8320778816cd7f91b615285470649f62976ece26029563c5c5a3fbc4d6c57f4";
    const string DemoAsset="f37e8fb1d357afc8ef881dcaf5e3fb85df1d8f67138ab823a22d4970d276ecf0";
    internal const double CandidateOcrMinimum=.85; // Candidate predicate, never a CAL transfer.
    internal const double CandidateCellMargin=1.5;
    readonly ReaderProfile profile;
    readonly string assetSha256;
    readonly KernelModule kernels;
    readonly Ocr ocr;
    readonly SourceTitleMatcher titleMatcher;
    readonly double[][] idRects,borderRects;
    readonly string[] borderNames;
    readonly object authority=new();
    readonly DeviceBuffer? regionJobs,regionOutput,prepareJobs,band,scratch,images,metadata;
    Observation? current;
    bool disposed,scopeActive;

    internal sealed record IdObservation(string Cell,int BaseId,string RawText,double Confidence,
        int? CurrentId,bool Matched,string Reason,IReadOnlyList<int> Metadata);
    internal sealed record BorderObservation(string Cell,float Top,float Bottom,float Left,float Right,bool Matched);

    // Callers can construct a negative/foreign object for rejection tests, but
    // cannot register it as current or obtain this matcher's private authority.
    // IsMatched exists only during the owner's synchronous consume callback.
    // Returning, failing, the next read or Dispose invalidates the receipt.
    internal sealed class Observation
    {
        readonly SourcePanelIdentityMatcher owner;
        readonly object seal;
        readonly bool matched;
        internal string ProfileId {get;}
        internal string AssetsSha256 {get;}
        internal ReaderFrameRef Frame {get;}
        internal Geometry Geometry {get;}
        internal DeviceBuffer Image {get;}
        internal nint ImageHandle {get;}
        internal int ImageWidth {get;}
        internal int ImageHeight {get;}
        internal SourceTitleMatch Title {get;}
        internal IReadOnlyList<IdObservation> Ids {get;}
        internal IReadOnlyList<BorderObservation> Borders {get;}
        internal IReadOnlyList<string> Faults {get;}
        internal string Reason=>matched?"GPU_JOINT_SOURCE_IDENTITY_CANDIDATE":string.Join(';',Faults);
        internal bool IsMatched=>matched&&owner.IsCurrent(this);
        internal bool IsCalibrated=>false;
        internal bool SourceApproved=>false;
        internal bool LiveEnabled=>false;
        internal Observation(SourcePanelIdentityMatcher owner,object seal,bool matched,string profileId,string assetSha,
            ReaderFrameRef frame,Geometry geometry,DeviceBuffer image,int width,int height,SourceTitleMatch title,
            IdObservation[] ids,BorderObservation[] borders,string[] faults)
        {
            this.owner=owner;this.seal=seal;this.matched=matched;
            ProfileId=profileId;AssetsSha256=assetSha;Frame=frame;Geometry=geometry;
            Image=image;ImageHandle=image.Pointer;ImageWidth=width;ImageHeight=height;Title=title;
            Ids=Array.AsReadOnly((IdObservation[])ids.Clone());
            Borders=Array.AsReadOnly((BorderObservation[])borders.Clone());
            Faults=Array.AsReadOnly((string[])faults.Clone());
        }
        internal bool HasAuthority(object expected)=>ReferenceEquals(seal,expected);
    }

    internal SourcePanelIdentityMatcher(byte[] actualAssetBytes,ReaderProfile profile,KernelModule kernels,Ocr ocr,SourceTitleMatcher titleMatcher)
    {
        ArgumentNullException.ThrowIfNull(actualAssetBytes);ArgumentNullException.ThrowIfNull(profile);
        ArgumentNullException.ThrowIfNull(kernels);ArgumentNullException.ThrowIfNull(ocr);ArgumentNullException.ThrowIfNull(titleMatcher);
        assetSha256=ValidateBinding(actualAssetBytes,profile);
        if(titleMatcher.ProfileId!=profile.Id)
            throw new InvalidOperationException("SOURCE_PANEL_PROFILE_ASSET_OR_TITLE_BINDING_MISMATCH");
        using var document=JsonDocument.Parse(actualAssetBytes);var root=document.RootElement;
        if(root.GetProperty("candidateSchema").GetString()!="reader-source-assets-candidate/1"||
            root.GetProperty("liveEnabled").GetBoolean()||root.GetProperty("calibration").ValueKind!=JsonValueKind.Null)
            throw new InvalidOperationException("SOURCE_PANEL_CANDIDATE_CONTRACT_MISMATCH");
        var layout=root.GetProperty("layout");profile.ValidateLayout(layout);
        if(layout.GetProperty("templateID").GetString()!=profile.Template+".01"||
            layout.GetProperty("binding").GetProperty("layout").GetString()!=profile.LayoutId||
            layout.GetProperty("binding").GetProperty("specID").GetInt32()!=(profile.IsShadowFamily?258:266)||
            layout.GetProperty("width").GetInt32()!=578||layout.GetProperty("height").GetInt32()!=306)
            throw new InvalidOperationException("SOURCE_PANEL_LAYOUT_BINDING_MISMATCH");
        var cells=layout.GetProperty("cells");var fields=layout.GetProperty("fields");var rows=layout.GetProperty("sourceRows");
        var ids=new List<double[]>();var borders=new List<double[]>();var names=new List<string>();
        string[] suffixes={"current_id","k_current","usable","no_power"};
        for(int i=1;i<=3;i++) {
            string row="S"+i;int y=i==1?66:i==2?38:10;
            string idCell=row+"_current_id";
            if(fields.GetProperty(row+".current_id").GetProperty("cell").GetString()!=idCell||
                fields.GetProperty(row+".current_id").GetProperty("scope").GetString()!="player"||
                !Exact(cells.GetProperty(idCell),new double[]{440,y,56,24}))
                throw new InvalidOperationException("SOURCE_PANEL_ID_CELL_BINDING_MISMATCH:"+row);
            ids.Add(new double[]{440,y,56,24});
            for(int j=0;j<suffixes.Length;j++) {
                string name=row+"_"+suffixes[j]+"_border";
                double[] rect=j==0?new double[]{436,y,64,24}:new double[]{480+20*j,y,20,24};
                if(rows.GetProperty(row).GetProperty("fullCells").GetProperty(suffixes[j]).GetString()!=name||
                    !Exact(cells.GetProperty(name),rect))
                    throw new InvalidOperationException("SOURCE_PANEL_BORDER_BINDING_MISMATCH:"+name);
                names.Add(name);borders.Add(rect);
            }
        }
        this.profile=profile;this.kernels=kernels;this.ocr=ocr;this.titleMatcher=titleMatcher;
        idRects=ids.ToArray();borderRects=borders.ToArray();borderNames=names.ToArray();
        try {
            regionJobs=new(12*6*4);regionOutput=new(12*4*4,true);prepareJobs=new(3*6*4);
            band=new(3*80*80*3);scratch=new(3*80*80*2*4);images=new(3*3*160*160*3);metadata=new(3*12*4,true);
        }catch(Exception original) {
            var errors=ReleaseResources();
            if(errors.Count!=0)throw new AggregateException("SOURCE_PANEL_CONSTRUCTION_AND_CLEANUP_FAILED",new[]{original}.Concat(errors));
            throw;
        }
    }

    // These two prepare/parse passes must agree before a future CAL can be
    // admitted. Null remains a candidate only, never inherited calibration.
    internal static void ValidateCalibration(ReaderCalibration? calibration) {
        if(calibration is {} value&&(value.CellMargin!=CandidateCellMargin||
            !double.IsFinite(value.OcrMinimum)||value.OcrMinimum<0||value.OcrMinimum>CandidateOcrMinimum))
            throw new InvalidOperationException("SOURCE_PANEL_CAL_CONSTANT_CONFLICT");
    }
    internal static string ValidateBinding(byte[] actualAssetBytes,ReaderProfile profile) {
        ArgumentNullException.ThrowIfNull(actualAssetBytes);ArgumentNullException.ThrowIfNull(profile);
        ValidateCalibration(profile.Calibration);
        string? expected=profile.Id switch {ReaderProfile.ShadowSourcesId=>ShadowAsset,ReaderProfile.DemoSourcesId=>DemoAsset,_=>null};
        string actual=Convert.ToHexString(SHA256.HashData(actualAssetBytes)).ToLowerInvariant();
        if(expected is null||actual!=expected)
            throw new InvalidOperationException("SOURCE_PANEL_PROFILE_ASSET_OR_TITLE_BINDING_MISMATCH");
        return actual;
    }

    static bool Exact(JsonElement value,double[] expected)=>value.ValueKind==JsonValueKind.Array&&
        value.GetArrayLength()==4&&value.EnumerateArray().All(x=>x.ValueKind==JsonValueKind.Number)&&
        value.EnumerateArray().Select(x=>x.GetDouble()).SequenceEqual(expected);
    static bool FrameValid(ReaderFrameRef? frame)=>frame is not null&&!string.IsNullOrWhiteSpace(frame.session)&&
        frame.revision>=0&&frame.generation>=0&&frame.ordinal>=1;
    static bool GeometryValid(Geometry? geometry,int width,int height)=>geometry is not null&&geometry.Variant=="D_VISIBLE"&&
        double.IsFinite(geometry.Scale)&&geometry.Scale>0&&double.IsFinite(geometry.Left)&&double.IsFinite(geometry.Top)&&
        double.IsFinite(geometry.Residual)&&geometry.Left>=0&&geometry.Top>=0&&
        geometry.Left+578*geometry.Scale<=width&&geometry.Top+306*geometry.Scale<=height;
    static bool ImageValid(DeviceBuffer? image,int width,int height)=>image is not null&&image.Pointer!=0&&
        width>0&&height>0&&width<=4096&&height<=2304&&(ulong)image.Bytes>=(ulong)width*(ulong)height*4;
    bool IsCurrent(Observation observation)=>!disposed&&scopeActive&&ReferenceEquals(current,observation)&&observation.HasAuthority(authority)&&
        observation.Image.Pointer!=0&&observation.Image.Pointer==observation.ImageHandle;

    internal bool ValidateCurrent(Observation? observation,DeviceBuffer image,int width,int height,Geometry geometry,ReaderFrameRef frame)=>
        observation is not null&&IsCurrent(observation)&&observation.IsMatched&&
        ReferenceEquals(observation.Image,image)&&image.Pointer==observation.ImageHandle&&
        observation.ImageWidth==width&&observation.ImageHeight==height&&ImageValid(image,width,height)&&
        observation.Geometry==geometry&&GeometryValid(geometry,width,height)&&observation.Frame==frame&&FrameValid(frame)&&
        observation.ProfileId==profile.Id&&observation.AssetsSha256==assetSha256;

    // The caller exclusively owns an unmodified original image throughout the
    // synchronous callback. This candidate has no authority over capture leases
    // or concurrent writes. A receipt cannot be accepted after this method ends.
    internal void ReadScoped(DeviceBuffer image,int width,int height,Geometry geometry,ReaderFrameRef frame,Action<Observation> consume)
    {
        current=null;
        if(disposed)throw new ObjectDisposedException(nameof(SourcePanelIdentityMatcher));
        if(scopeActive)throw new InvalidOperationException("SOURCE_PANEL_REENTRANT_READ_FORBIDDEN");
        ArgumentNullException.ThrowIfNull(consume);
        try {
            var observation=ReadCore(image,width,height,geometry,frame);
            scopeActive=true;consume(observation);
        }finally {current=null;scopeActive=false;}
    }

    Observation ReadCore(DeviceBuffer image,int width,int height,Geometry geometry,ReaderFrameRef frame)
    {
        // Invalidate first, even if validation, a borrowed dependency or GPU fails.
        current=null;
        if(disposed)throw new ObjectDisposedException(nameof(SourcePanelIdentityMatcher));
        if(!ImageValid(image,width,height)||!GeometryValid(geometry,width,height)||!FrameValid(frame))
            throw new ArgumentException("SOURCE_PANEL_IMAGE_GEOMETRY_OR_FRAME_INVALID");
        int margin=Math.Max(2,(int)Math.Round(CandidateCellMargin*geometry.Scale));
        var pixelIds=idRects.Select(geometry.Pixels).ToArray();
        var pixelBorders=borderRects.Select(geometry.Pixels).ToArray();
        // Validate complete rectangles before any prepare_cells work.
        foreach(var rect in pixelIds.Concat(pixelBorders))if(rect[0]<0||rect[1]<0||rect[2]<=0||rect[3]<=0||
            rect[0]+rect[2]>width||rect[1]+rect[3]>height)
            throw new ArgumentException("SOURCE_PANEL_PROJECTED_RECT_OUTSIDE_IMAGE");
        if(pixelIds.Any(r=>r[2]-2*margin<=0||r[3]-2*margin<=0||r[2]-2*margin>80||r[3]-2*margin>80))
            throw new ArgumentException("SOURCE_PANEL_ID_BAND_OUTSIDE_ORIGINAL_PREPARE_BOUND");

        regionJobs!.Upload(pixelBorders.SelectMany(r=>new[]{1,r[0],r[1],r[2],r[3],0}).ToArray());
        kernels.Run("regions",12,Cuda.Ptr(image.Pointer),(ulong)width,(ulong)height,Cuda.Ptr(regionJobs!.Pointer),12,Cuda.Ptr(regionOutput!.Pointer));
        float[] rawBorders=regionOutput!.Metadata<float>(48);var borders=new BorderObservation[12];
        for(int i=0;i<12;i++) {
            float[] values=rawBorders.Skip(i*4).Take(4).ToArray();
            // Same original kind1 geometry/white predicate; strict 100% subset.
            borders[i]=new(borderNames[i],values[0],values[1],values[2],values[3],values.All(x=>float.IsFinite(x)&&x==1f));
        }
        prepareJobs!.Upload(pixelIds.SelectMany(r=>r.Concat(new[]{margin,0})).ToArray());
        kernels.Run("prepare_cells",3,Cuda.Ptr(image.Pointer),(ulong)width,(ulong)height,Cuda.Ptr(prepareJobs!.Pointer),3,
            Cuda.Ptr(band!.Pointer),Cuda.Ptr(scratch!.Pointer),Cuda.Ptr(images!.Pointer),Cuda.Ptr(metadata!.Pointer));
        int[] meta=metadata!.Metadata<int>(36);var requested=new List<(int cell,int mode)>();
        for(int i=0;i<3;i++)if(meta[i*12]==0&&meta[i*12+1]==0)requested.Add((i,meta[i*12+2]==0?0:1));
        // Exactly one original Read call. No token templates, width scan/retry,
        // literal correction or fallback. A blank may make requested empty.
        var tokens=ocr.Read(images!,meta,requested);
        var title=titleMatcher.Match(image,width,height,geometry);
        var ids=new IdObservation[3];var faults=new List<string>();
        for(int i=0;i<3;i++) {
            ReadToken token=tokens.GetValueOrDefault(i,new("",0,"UNREAD"));
            string text=token.Text;int offset=i*12;
            string? fault=IdValueFault(profile,i+1,token,meta,offset,out int? currentId);
            ids[i]=new("S"+(i+1)+"_current_id",profile.SourceBaseSpellIds[i],text,token.Confidence,currentId,fault is null,
                fault??"GPU_CURRENT_ID_CATALOG_CANDIDATE",Array.AsReadOnly(meta.Skip(offset).Take(12).ToArray()));
            if(fault is not null)faults.Add("S"+(i+1)+":"+fault);
        }
        if(!title.matched)faults.Add("TITLE:"+title.reason);
        foreach(var border in borders)if(!border.Matched)faults.Add(border.Cell+":SOURCE_PANEL_COMPLETE_WHITE_BORDER_REQUIRED");
        // The receipt is only installed after all actual GPU calls succeeded.
        // Failure of the joint predicate still yields bounded raw observations,
        // never an accepted/live fact or a last-good value.
        var observation=new Observation(this,authority,faults.Count==0,profile.Id,assetSha256,frame,geometry,image,width,height,
            title,ids,borders,faults.ToArray());
        current=observation;return observation;
    }

    // Pure per-cell predicate, also exercised without constructing this GPU
    // owner. A successful predicate alone is never a joint identity receipt.
    internal static string? IdValueFault(ReaderProfile profile,int slot,ReadToken? token,int[]? meta,int offset,out int? currentId) {
        currentId=null;
        if(!profile.HasSources||slot is <1 or >3)return "SOURCE_PANEL_ID_FIXED_SLOT_OR_PROFILE_MISMATCH";
        if(token is null||meta is null||offset<0||offset>meta.Length-12||meta[offset]!=0||meta[offset+1]!=0)
            return "SOURCE_PANEL_ID_GLYPH_UNAVAILABLE";
        if(!double.IsFinite(token.Confidence)||token.Confidence<CandidateOcrMinimum||token.Confidence>1)
            return "SOURCE_PANEL_ID_CANDIDATE_LOW_CONFIDENCE";
        string text=token.Text;
        if(string.IsNullOrEmpty(text)||text[0]=='0'||text.Any(c=>c<'0'||c>'9')||
            !int.TryParse(text,NumberStyles.None,CultureInfo.InvariantCulture,out int parsed)||parsed<=0)
            return "SOURCE_PANEL_ID_LITERAL_INVALID";
        currentId=parsed;
        if(meta[offset+4]!=0)return "SOURCE_PANEL_ID_GLYPH_TOUCHES_BOUNDARY";
        string? fault=ReaderProfile.SourceComponentCountFault(text,meta[offset+3]);
        return fault??(Allowed(profile,slot,parsed)?null:"SOURCE_PANEL_ID_FIXED_SLOT_OR_PROFILE_MISMATCH");
    }
    static bool Allowed(ReaderProfile profile,int slot,int id)=>profile.IsShadowFamily?slot switch {
        1=>id==10060,2=>id is 228260 or 1242173,3=>id==335467,_=>false
    }:slot switch {
        1=>id is 1276452 or 132411,2=>id is 105174 or 434635,3=>id==265187,_=>false
    };

    List<Exception> ReleaseResources()
    {
        var errors=new List<Exception>();
        foreach(var resource in new IDisposable?[]{metadata,images,scratch,band,prepareJobs,regionOutput,regionJobs})
            try{resource?.Dispose();}catch(Exception error){errors.Add(error);}
        // kernels, ocr and titleMatcher are borrowed and owned by the caller.
        return errors;
    }
    public void Dispose()
    {
        current=null;scopeActive=false;if(disposed)return;disposed=true;var errors=ReleaseResources();
        if(errors.Count!=0)throw new AggregateException("SOURCE_PANEL_CLEANUP_FAILED",errors);
    }
}
