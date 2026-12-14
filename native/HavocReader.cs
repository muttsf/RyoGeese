// SPDX-License-Identifier: GPL-3.0-only
using System.Diagnostics;
using System.Text.Json;
using System.Text.RegularExpressions;
namespace GpuDash;

// The panel uses the original Dash location marks and two visible layout identifiers.
// Only the small numeric/text observations leave the GPU reader.
internal sealed class HavocReader : IDisposable
{
    sealed record Cell(string Key, double[] Rect, bool Bit, bool CompareRing);
    readonly Cell[] cells;
    readonly string scope, expectedSpec, faultPrefix;
    readonly List<IDisposable> owned = new();
    readonly KernelModule kernel,zeroKernel;
    readonly DeviceBuffer jobs, band, scratch, images, metadata,zeroMatches,bitCells;
    readonly Ocr ocr;
    internal HavocReader(JsonElement assets, KernelModule kernels, int device, string root, Panel panel=Panel.Havoc)
    {
        kernel = kernels;
        bool aug=panel==Panel.Augmentation, dev=panel==Panel.Devastation;
        scope=dev ? "flameshaper-visual/1" : aug ? "augmentation-visual/1" : "havoc-visual/1";
        expectedSpec=dev ? "1467" : aug ? "1473" : "577";
        faultPrefix=dev ? "DEVASTATION_" : aug ? "AUGMENTATION_" : "HAVOC_";
        using var layout = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(root,dev ? "flameshaper_st.json" : aug ? "augmentation_st.json" : "havoc_st.json")));
        var doc = layout.RootElement;
        if(doc.GetProperty("schema").GetString() != scope || doc.GetProperty("spec").GetInt32()!=(dev ? 1467 : aug ? 1473 : 577) || doc.GetProperty("version").GetInt32()!=1217) throw new InvalidDataException(faultPrefix+"LAYOUT");
        cells = doc.GetProperty("cells").EnumerateArray().Select(row => {
            var r=row.GetProperty("rect").EnumerateArray().Select(x=>x.GetDouble()).ToArray();
            if(r.Length!=4 || r.Any(x=>!double.IsFinite(x)) || r[0]<0 || r[1]<0 || r[2]<=0 || r[3]<=0 || r[0]+r[2]>578 || r[1]+r[3]>306)
                throw new InvalidDataException(faultPrefix+"CELL_BOUNDS");
            string key=row.GetProperty("key").GetString()!;
            string kind=row.GetProperty("kind").GetString()!;
            if(kind is not ("identity" or "reference")) {
                // The WoW backdrop is drawn inside each cell. Its edge can be as bright
                // as the glyph and gets wider by a pixel depending on UI rounding.
                const double inset=2;
                double horizontal=kind=="bit" ? Math.Max(inset,(r[2]-22)/2) : inset;
                r[0]+=horizontal;r[2]-=2*horizontal;
                r[1]+=inset;r[3]-=2*inset;
            }
            r[1]=306-r[1]-r[3]; // Geometry.Pixels accepts bottom-left layout coordinates.
            // Empty Evoker auras and the idle cast flags are often a lone zero.
            // Use the same-frame zero outline only, never infer zero from a blank cell.
            return new Cell(key,r,kind=="bit",kind=="bit" || ((aug || dev) &&
                kind is "seconds" or "ms" or "stacks" or "charges" or "number"));
        }).ToArray();
        int n=cells.Length;
        bool channelCell=n>=50 && cells[49].Key=="player.channeling" && cells[49].Bit;
        bool supported=aug || dev ? (n>=36 && n<=52 &&
            cells.Any(c=>c.Key==(aug ? "buff.ebon_might_self.remains" : "buff.dragonrage.remains")) &&
            cells.Any(c=>c.Key==(aug ? "ebon_might.available" : "dragonrage.available") && c.Bit) && cells.Any(c=>c.Key=="player.input_context"))
            : n==49 || (channelCell && (n==50 ||
            (n>=51 && cells[50].Key=="metamorphosis.cooling" && cells[50].Bit &&
             (n==51 || (n==52 && cells[51].Key=="player.input_context")))));
        if(!supported || cells[2].Key!="zero_reference" || cells[0].Key!="spec" || cells[1].Key!="version" || cells.Select(c=>c.Key).Distinct().Count()!=n)
            throw new InvalidDataException(faultPrefix+"FIELDS");
        try {
            DeviceBuffer Buffer(long size,bool meta=false) {
                var b=new DeviceBuffer(size,meta);owned.Add(b);return b;
            }
            zeroKernel=new KernelModule(Path.Combine(root,"gpu","havoc_zero.cu"));owned.Add(zeroKernel);
            zeroMatches=Buffer(n*4,true);
            bitCells=Buffer(n*4);bitCells.Upload(cells.Select(c=>c.CompareRing?1:0).ToArray());
            jobs=Buffer(n*6*4);band=Buffer(n*80*80*3);scratch=Buffer(n*80*80*2*4);
            images=Buffer(n*3*160*160*3);metadata=Buffer(n*12*4,true);
            ocr=new Ocr(assets,kernels,device,Path.Combine(root,"证据"));owned.Add(ocr);
        } catch {Dispose();throw;}
    }
    internal double Warm()=>ocr.Warm();
    internal ReadResult Read(DeviceBuffer image,int width,int height,Geometry g)
    {
        var time=Stopwatch.StartNew();
        ReadResult Fail(string cause)=>new(Array.Empty<Fact>(),g,new[]{cause},time.Elapsed.TotalMilliseconds);
        if(g.Variant!="D_VISIBLE" || g.Scale<.5 || !double.IsFinite(g.Scale) || g.Scale>4)
            return Fail(faultPrefix+"PANEL_VARIANT");
        var boxes=cells.Select(c=>g.Pixels(c.Rect)).ToArray();
        if(boxes.Any(r=>r[0]<0 || r[1]<0 || r[0]+r[2]>width || r[1]+r[3]>height ||
                        r[2]<5 || r[3]<5 || r[2]-2>80 || r[3]-2>80))return Fail(faultPrefix+"CELL_OUTSIDE_OCR_BAND");
        jobs.Upload(boxes.SelectMany(r=>r.Concat(new[]{1,0})).ToArray());
        int n=cells.Length;
        kernel.Run("prepare_cells",n,Cuda.Ptr(image.Pointer),(ulong)width,(ulong)height,Cuda.Ptr(jobs.Pointer),
                   (ulong)n,Cuda.Ptr(band.Pointer),Cuda.Ptr(scratch.Pointer),Cuda.Ptr(images.Pointer),Cuda.Ptr(metadata.Pointer));
        var meta=metadata.Metadata<int>(n*12);
        var batch=new List<(int cell,int mode)>();
        for(int i=0;i<n;i++) {
            int off=i*12;
            if(meta[off]==0 && meta[off+1]==0)batch.Add((i,meta[off+2]==0?0:1));
        }
        zeroKernel.Run("same_zero",n,Cuda.Ptr(band.Pointer),Cuda.Ptr(jobs.Pointer),Cuda.Ptr(metadata.Pointer),(ulong)n,Cuda.Ptr(zeroMatches.Pointer));
        zeroKernel.Run("match_bit_zero",n,Cuda.Ptr(image.Pointer),(ulong)width,Cuda.Ptr(jobs.Pointer),
                       Cuda.Ptr(bitCells.Pointer),(ulong)n,Cuda.Ptr(zeroMatches.Pointer));
        var zeros=zeroMatches.Metadata<int>(n);
        var tokens=ocr.Read(images,meta,batch);
        bool ZeroLike(int i)=>tokens.TryGetValue(i,out var glyph) && glyph.Text.Trim() is ("0" or "O" or "o" or "〇") &&
                double.IsFinite(glyph.Confidence) && glyph.Confidence>=(scope=="havoc-visual/1"?.50:.45) && glyph.Confidence<=1;
        bool Good(int i,out string text) {
            text="";
            if(!tokens.TryGetValue(i,out var t)||!double.IsFinite(t.Confidence)||t.Confidence<.94 || t.Confidence>1)return false;
            text=t.Text.Trim();
            int off=i*12;
            // In the retail font the stem and diagonals of K can be separate ink islands.
            if(text=="OK" && cells[i].Key.EndsWith(".cooldown",StringComparison.Ordinal) &&
               meta[off+3]==3 && meta[off+1]==0 && meta[off+4]==0)return true;
            return text.Length>0 && text.Length<=7 && Reader.ValueGlyphFault(text,meta,off)==null;
        }
        if(!Good(0,out var spec)||spec!=expectedSpec||!Good(1,out var version)||version!="1217")
            return Fail(faultPrefix+"PANEL_IDENTITY_UNCONFIRMED");
        var facts=new List<Fact>();
        for(int i=3;i<n;i++) {
            bool good=Good(i,out var t) && Regex.IsMatch(t,@"^(OK|[0-9]{1,4}(?:[ms分秒])?)$",
                                                         RegexOptions.CultureInvariant);
            var token=tokens.GetValueOrDefault(i);
            bool compatible=token is null || string.IsNullOrWhiteSpace(token.Text) || ZeroLike(i);
            bool matchedZero=!good && (((zeros[i]&1)!=0 && ZeroLike(2) && ZeroLike(i)) ||
                                       ((zeros[i]&2)!=0 && cells[i].CompareRing && (cells[i].Bit ? compatible : ZeroLike(i))));
            if(matchedZero){good=true;t="0";}
            facts.Add(new(cells[i].Key,scope,good?"known":"unknown",good?t:null,
                          matchedZero?"VISIBLE_ZERO_MATCH":good?"VISIBLE_TEXT":"UNREADABLE",tokens.GetValueOrDefault(i)?.Text??"",tokens.GetValueOrDefault(i)?.Confidence));
        }
        return new(facts.ToArray(),g,Array.Empty<string>(),time.Elapsed.TotalMilliseconds);
    }
    public void Dispose() { for(int i=owned.Count-1;i>=0;--i)owned[i].Dispose();owned.Clear(); }
}

