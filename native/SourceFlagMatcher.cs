using System.Security.Cryptography;
using System.Text.Json;

namespace GpuDash;

// Raw glyph results only. A match never authenticates profile/frame/CAL and
// never creates a Fact. Reader must retain its existing early CAL/identity gates.
internal sealed record SourceFlagMatch(string cell_id,string? token,string reason);

internal sealed class SourceFlagMatcher:IDisposable
{
    internal const string TrainingOriginSha256="193286b7a1dca802698b2d6175158e30037e63b1ca18b77d422b653b8f633140";
    const string ShadowAsset="f8320778816cd7f91b615285470649f62976ece26029563c5c5a3fbc4d6c57f4";
    const string DemoAsset="f37e8fb1d357afc8ef881dcaf5e3fb85df1d8f67138ab823a22d4970d276ecf0";
    const string ZeroMask="AAABAQEAAAABAQEBAQAAAQAAAAEBAQAAAAAAAQEAAAAAAAEBAAAAAAABAQAAAAAAAQEAAAAAAAEBAAAAAAABAQAAAAAAAQEAAAAAAAEBAQAAAAEBAAEAAAABAAAAAQEBAQA=";
    const string OneMask="AAAAAQAAAAEAAAEBAQEBAQEAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQAAAAE=";
    const string ZeroHash="8057b21ce83c4316388d49dd9028e970e06ec8554661f221a692d1c70017ddbc";
    const string OneHash="89aec9cc54f20b40b431bcdb1e6f2f9529f59cabb44fe624209d22cac4be3831";
    static readonly string[] Suffixes={"k_current","usable","no_power"};
    readonly string[] names;
    readonly double[][] logical;
    readonly nint module,function;
    readonly DeviceBuffer? jobs,output;
    readonly (byte[] Zero,byte[] One)? hostMasks;
    bool disposed;

    internal SourceFlagMatcher(ReaderProfile profile,string? boundAssetSha256,JsonElement layout)
    {
        // Complete all pure scope/layout/template checks before allocating GPU.
        ValidateBinding(profile,boundAssetSha256,layout);
        byte[] zero=DecodeTemplate(ZeroMask,7,14,ZeroHash),one=DecodeTemplate(OneMask,4,14,OneHash);
        if(ZeroHash==OneHash)throw new InvalidOperationException("SOURCE_FLAG_TEMPLATE_AMBIGUOUS");
        names=Enumerable.Range(1,3).SelectMany(i=>Suffixes.Select(s=>$"S{i}_{s}")).ToArray();
        logical=names.Select(name=>layout.GetProperty("cells").GetProperty(name).EnumerateArray().Select(x=>x.GetDouble()).ToArray()).ToArray();
        if(GraphicsBackend.Host) {
            hostMasks=(zero,one);
            return;
        }
        string source=BuildCuda(zero,one);
        nint built=0,found=0;DeviceBuffer? allocatedJobs=null,allocatedOutput=null;
        try {
            // Memory-only NVRTC compilation: no new .cu/.ptx deployment or cache file.
            built=Cuda.Compile(source);
            int result=Cuda.cuModuleGetFunction(out found,built,"source_flag_exact");
            if(result!=0)throw new InvalidOperationException("SOURCE_FLAG_CUDA_FUNCTION:"+result);
            allocatedJobs=new DeviceBuffer(9*5*4);
            allocatedOutput=new DeviceBuffer(9*8*4,true);
            module=built;function=found;jobs=allocatedJobs;output=allocatedOutput;
        } catch(Exception original) {
            var errors=new List<Exception>{original};
            try{allocatedOutput?.Dispose();}catch(Exception e){errors.Add(e);}
            try{allocatedJobs?.Dispose();}catch(Exception e){errors.Add(e);}
            try{if(built!=0){int result=Cuda.cuModuleUnload(built);if(result!=0)errors.Add(new InvalidOperationException("SOURCE_FLAG_CUDA_UNLOAD:"+result));}}
            catch(Exception e){errors.Add(e);}
            if(errors.Count>1)throw new AggregateException("SOURCE_FLAG_CONSTRUCTION_AND_CLEANUP_FAILED",errors);
            throw;
        }
    }

    static byte[] DecodeTemplate(string encoded,int width,int height,string expected)
    {
        byte[] bits=Convert.FromBase64String(encoded);
        if(width<=0||height<=0||width>80||height>80||bits.Length!=checked(width*height)||bits.Any(x=>x>1))
            throw new InvalidOperationException("SOURCE_FLAG_TEMPLATE_SHAPE_OR_BITS");
        byte[] signed=new[]{(byte)width,(byte)height}.Concat(bits).ToArray();
        if(Convert.ToHexString(SHA256.HashData(signed)).ToLowerInvariant()!=expected)
            throw new InvalidOperationException("SOURCE_FLAG_TEMPLATE_SHA_MISMATCH");
        return bits;
    }

    internal static void ValidateBinding(ReaderProfile profile,string? boundAssetSha256,JsonElement layout)
    {
        string? expected=profile.Id switch {ReaderProfile.ShadowSourcesId=>ShadowAsset,ReaderProfile.DemoSourcesId=>DemoAsset,_=>null};
        if(!profile.HasSources||expected is null||boundAssetSha256!=expected)
            throw new InvalidOperationException("SOURCE_FLAG_PROFILE_OR_ASSET_UNSUPPORTED");
        profile.ValidateLayout(layout);
        if(layout.GetProperty("binding").GetProperty("layout").GetString()!=profile.LayoutId||
            layout.GetProperty("width").GetInt32()!=578||layout.GetProperty("height").GetInt32()!=306)
            throw new InvalidOperationException("SOURCE_FLAG_LAYOUT_BINDING_MISMATCH");
        var fields=layout.GetProperty("fields");var cells=layout.GetProperty("cells");var rows=layout.GetProperty("sourceRows");
        int count=0;
        foreach(var field in fields.EnumerateObject())if(field.Value.TryGetProperty("kind",out var kind)&&kind.GetString()=="source_current_action_flag")count++;
        if(count!=9)throw new InvalidOperationException("SOURCE_FLAG_EXACT_NINE_FIELDS_REQUIRED");
        for(int i=1;i<=3;i++) {
            string row="S"+i;int y=i==1?66:i==2?38:10;
            if(!ExactRect(rows.GetProperty(row).GetProperty("rowRect"),new double[]{436,y,124,24}))
                throw new InvalidOperationException("SOURCE_FLAG_ROW_CANONICAL_GEOMETRY_MISMATCH");
            for(int j=0;j<3;j++) {
                string suffix=Suffixes[j],name=row+"_"+suffix,border=name+"_border";
                var field=fields.GetProperty(row+"."+suffix);
                double[] rect={500+20*j,y,20,24};
                if(field.GetProperty("cell").GetString()!=name||field.GetProperty("scope").GetString()!="player"||
                    field.GetProperty("kind").GetString()!="source_current_action_flag"||
                    rows.GetProperty(row).GetProperty("fullCells").GetProperty(suffix).GetString()!=border||
                    !ExactRect(cells.GetProperty(name),rect)||!ExactRect(cells.GetProperty(border),rect))
                    throw new InvalidOperationException("SOURCE_FLAG_FIELD_OR_CANONICAL_CELL_MISMATCH:"+name);
            }
        }
    }

    static bool ExactRect(JsonElement value,double[] expected)=>value.ValueKind==JsonValueKind.Array&&
        value.GetArrayLength()==4&&value.EnumerateArray().All(x=>x.ValueKind==JsonValueKind.Number)&&
        value.EnumerateArray().Select(x=>x.GetDouble()).SequenceEqual(expected);

    SourceFlagMatch[] Unknown(string reason)=>names.Select(name=>new SourceFlagMatch(name,null,reason)).ToArray();

    internal SourceFlagMatch[] Match(DeviceBuffer originalImage,int width,int height,Geometry geometry)
    {
        if(disposed)throw new ObjectDisposedException(nameof(SourceFlagMatcher));
        if(originalImage is null||originalImage.Pointer==0||width<=0||height<=0||width>16384||height>16384||
            (ulong)originalImage.Bytes<(ulong)width*(ulong)height*4)return Unknown("SOURCE_FLAG_IMAGE_BOUNDS_INVALID");
        if(geometry is null||geometry.Variant!="D_VISIBLE"||!double.IsFinite(geometry.Scale)||geometry.Scale<=0||
            !double.IsFinite(geometry.Left)||!double.IsFinite(geometry.Top)||geometry.Left<0||geometry.Top<0||
            geometry.Left+578*geometry.Scale>width||geometry.Top+306*geometry.Scale>height)
            return Unknown("SOURCE_FLAG_GEOMETRY_INVALID");
        int margin=Math.Max(2,(int)Math.Round(1.5*geometry.Scale));
        int[] prepared=logical.SelectMany(rect=>geometry.Pixels(rect).Concat(new[]{margin})).ToArray();
        int[]? raw=null;
        if(hostMasks is null) {
            jobs!.Upload(prepared);
            Cuda.Launch(function,9,Cuda.Ptr(originalImage.Pointer),(ulong)width,(ulong)height,Cuda.Ptr(jobs.Pointer),Cuda.Ptr(output!.Pointer));
            Cuda.Check(Cuda.cudaDeviceSynchronize());
            // Only nine bounded scalar result records cross D2H, never masks/pixels.
            raw=output.Metadata<int>(9*8);
        }
        // The reason strings below are shared protocol values for both paths.
        var result=new SourceFlagMatch[9];
        for(int i=0;i<9;i++) {
            int status=hostMasks is {} masks
                ? HostStatus(originalImage.Pointer,width,height,prepared.AsSpan(i*5,5),masks.Zero,masks.One)
                : raw![i*8];
            string? token=status==1?"0":status==2?"1":null;
            string reason=status switch {1 or 2=>"GPU_SOURCE_FLAG_EXACT_BINARY_MATCH",-1=>"SOURCE_FLAG_RECT_OUTSIDE_IMAGE",
                -2=>"SOURCE_FLAG_COMPLETE_WHITE_BORDER_REQUIRED",-3=>"SOURCE_FLAG_BAND_OR_MARGIN_INVALID",
                -4=>"SOURCE_FLAG_BLANK",-5=>"SOURCE_FLAG_GLYPH_TOUCHES_BOUNDARY",-7=>"SOURCE_FLAG_AMBIGUOUS_MATCH",
                _=>"SOURCE_FLAG_NO_EXACT_BINARY_MATCH"};
            result[i]=new(names[i],token,reason);
        }
        return result;
    }

    // Same predicates as source_flag_exact below. Input is the validated,
    // tightly packed current BGRA frame. No pixel data escapes this call.
    static unsafe int HostStatus(nint address,int width,int height,ReadOnlySpan<int> job,
        ReadOnlySpan<byte> zero,ReadOnlySpan<byte> one)
    {
        var frame=new ReadOnlySpan<byte>((void*)address,checked(width*height*4));
        int x=job[0],y=job[1],w=job[2],h=job[3],margin=job[4];
        if(x<0||y<0||w<=0||h<=0||w>width-x||h>height-y)return -1;
        int bw=w-2*margin,bh=h-2*margin;
        if(margin<2||bw<=0||bh<=0||bw>80||bh>80)return -3;
        for(int side=0;side<4;side++) {
            bool horizontal=side<2;
            int pos=side switch {0=>y,1=>y+h,2=>x,_=>x+w};
            int begin=(horizontal?x:y)+3,end=(horizontal?x+w:y+h)-3;
            if(end<=begin)return -2;
            bool complete=false;
            for(int line=pos-2;line<=pos+2&&!complete;line++) {
                if(line<0||line>=(horizontal?height:width))continue;
                complete=true;
                for(int z=begin;z<end;z++) {
                    int q=(horizontal?line*width+z:z*width+line)*4;
                    if(frame[q]<225||frame[q+1]<225||frame[q+2]<225) {complete=false;break;}
                }
            }
            if(!complete)return -2;
        }
        static bool Ink(ReadOnlySpan<byte> pixels,int q)=>
            pixels[q]>150||pixels[q+1]>150||pixels[q+2]>150;
        int origin=(y+margin)*width+x+margin;
        int xmin=bw,ymin=bh,xmax=-1,ymax=-1;
        for(int row=0;row<bh;row++)for(int col=0;col<bw;col++) {
            if(!Ink(frame,(origin+row*width+col)*4))continue;
            xmin=Math.Min(xmin,col);xmax=Math.Max(xmax,col);
            ymin=Math.Min(ymin,row);ymax=Math.Max(ymax,row);
        }
        if(xmax<0)return -4;
        if(xmin==0||ymin==0||xmax==bw-1||ymax==bh-1)return -5;
        int gw=xmax-xmin+1,gh=ymax-ymin+1;
        if(gh!=14||gw is not (7 or 4))return -6;
        // The two masks have different widths, so at most one can match.
        var mask=gw==7?zero:one;
        for(int row=0;row<gh;row++)for(int col=0;col<gw;col++) {
            int q=(origin+(ymin+row)*width+xmin+col)*4;
            if(Ink(frame,q)!=(mask[row*gw+col]!=0))return -6;
        }
        return gw==7?1:2;
    }

    public void Dispose()
    {
        if(disposed)return;disposed=true;
        if(hostMasks is not null)return;
        var errors=new List<Exception>();
        try{output!.Dispose();}catch(Exception e){errors.Add(e);}
        try{jobs!.Dispose();}catch(Exception e){errors.Add(e);}
        try{int result=Cuda.cuModuleUnload(module);if(result!=0)errors.Add(new InvalidOperationException("SOURCE_FLAG_CUDA_UNLOAD:"+result));}
        catch(Exception e){errors.Add(e);}
        if(errors.Count>0)throw new AggregateException("SOURCE_FLAG_CLEANUP_FAILED",errors);
    }

    static string BuildCuda(byte[] zero,byte[] one)=>
        "__device__ __constant__ unsigned char zero_mask[98]={"+string.Join(",",zero)+"};\n"+
        "__device__ __constant__ unsigned char one_mask[56]={"+string.Join(",",one)+"};\n"+CudaBody;

    const string CudaBody=@"
__device__ bool flag_white(const unsigned char* p,int iw,int x,int y) {
    int q=(y*iw+x)*4;return p[q]>=225&&p[q+1]>=225&&p[q+2]>=225;
}
__device__ bool flag_ink(const unsigned char* p,int iw,int x,int y) {
    int q=(y*iw+x)*4;return p[q]>150||p[q+1]>150||p[q+2]>150;
}
extern ""C"" __global__ void source_flag_exact(const unsigned char* p,int iw,int ih,const int* jobs,int* output) {
    int i=blockIdx.x*blockDim.x+threadIdx.x;if(i>=9)return;
    int* r=output+i*8;for(int k=0;k<8;k++)r[k]=0;
    const int* j=jobs+i*5;int x=j[0],y=j[1],w=j[2],h=j[3],margin=j[4];
    if(x<0||y<0||w<=0||h<=0||x+w>iw||y+h>ih){r[0]=-1;return;}
    int bw=w-2*margin,bh=h-2*margin;
    if(margin<2||bw<=0||bh<=0||bw>80||bh>80){r[0]=-3;return;}
    for(int side=0;side<4;side++) {
        bool hor=side<2;int pos=side==0?y:side==1?y+h:side==2?x:x+w;
        int begin=(hor?x:y)+3,end=(hor?x+w:y+h)-3;bool complete=false;
        if(end<=begin){r[0]=-2;return;}
        for(int d=-2;d<=2;d++) {
            if(pos+d<0||pos+d>=(hor?ih:iw))continue;bool line=true;
            for(int z=begin;z<end;z++)if(!flag_white(p,iw,hor?z:pos+d,hor?pos+d:z)){line=false;break;}
            if(line)complete=true;
        }
        if(!complete){r[0]=-2;return;}
    }
    int xmin=bw,ymin=bh,xmax=-1,ymax=-1,count=0;
    for(int yy=0;yy<bh;yy++)for(int xx=0;xx<bw;xx++)if(flag_ink(p,iw,x+margin+xx,y+margin+yy)) {
        xmin=min(xmin,xx);xmax=max(xmax,xx);ymin=min(ymin,yy);ymax=max(ymax,yy);count++;
    }
    if(count==0){r[0]=-4;return;}
    int gw=xmax-xmin+1,gh=ymax-ymin+1;r[1]=gw;r[2]=gh;r[3]=xmin;r[4]=ymin;r[5]=count;
    if(xmin==0||ymin==0||xmax==bw-1||ymax==bh-1){r[0]=-5;return;}
    bool zero=gw==7&&gh==14,one=gw==4&&gh==14;
    if(zero)for(int yy=0;yy<14;yy++)for(int xx=0;xx<7;xx++)
        if(flag_ink(p,iw,x+margin+xmin+xx,y+margin+ymin+yy)!=(zero_mask[yy*7+xx]!=0))zero=false;
    if(one)for(int yy=0;yy<14;yy++)for(int xx=0;xx<4;xx++)
        if(flag_ink(p,iw,x+margin+xmin+xx,y+margin+ymin+yy)!=(one_mask[yy*4+xx]!=0))one=false;
    r[0]=zero&&one?-7:zero?1:one?2:-6;
}
";
}
