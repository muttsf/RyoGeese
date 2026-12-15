// SPDX-License-Identifier: GPL-3.0-only
using System.Numerics;

namespace GpuDash;

// Host implementation of the panel kernels in dash.cu and havoc_zero.cu.
// All pointers are process-local, borrowed for this synchronous call only.
internal static unsafe class HostCells
{
    const int Band=80, Area=Band*Band, Out=160, Image=Out*Out*3, Meta=12;
    static readonly ParallelOptions Workers=new(){MaxDegreeOfParallelism=Math.Min(4,Environment.ProcessorCount)};

    internal static void Run(string name,int count,ulong[] a) {
        switch(name) {
            case "regions" when a.Length==6 && a[4]==(ulong)count:
                for(int i=0;i<count;i++) Region((byte*)a[0],(int)a[1],(int)a[2],(int*)a[3]+6*i,(float*)a[5]+4*i);
                break;
            case "prepare_cells" when a.Length==9 && a[4]==(ulong)count:
                void Prepare(int i)=>PrepareCell((byte*)a[0],(int)a[1],(int)a[2],(int*)a[3]+6*i,
                    (byte*)a[5]+i*Area*3,(int*)a[6]+i*Area*2,(byte*)a[7]+i*Image*3,(int*)a[8]+i*Meta);
                if(count>=8 && Workers.MaxDegreeOfParallelism>1) Parallel.For(0,count,Workers,Prepare);
                else for(int i=0;i<count;i++) Prepare(i);
                break;
            case "template_scores" when a.Length==7 && checked(a[2]*a[5])==(ulong)count:
                for(int i=0;i<(int)a[2];i++) Templates((byte*)a[0]+i*Image*3,(int*)a[1]+i*Meta,
                    (byte*)a[3],(int*)a[4],(int)a[5],(float*)a[6]+i*(int)a[5]);
                break;
            case "normalize" when a.Length==5 && a[2]<=24 && a[3] is >0 and <=1024 && a[2]*3*48*a[3]==(ulong)count:
                for(int i=0;i<(int)a[2];i++) Normalize((byte*)a[0],(int*)a[1]+5*i,(int)a[3],(float*)a[4]+i*3*48*(int)a[3]);
                break;
            case "ctc" when a.Length==7 && a[1]==(ulong)count && count is >=1 and <=24 && a[2]<=int.MaxValue && a[3] is >0 and <=int.MaxValue:
                Decode((float*)a[0],count,(int)a[2],(int)a[3],(int*)a[4],(float*)a[5],(int*)a[6]);
                break;
            case "same_zero" when a.Length==5 && a[3]==(ulong)count && count>=3:
                SameZero((byte*)a[0],(int*)a[1],(int*)a[2],count,(int*)a[4]);
                break;
            case "match_bit_zero" when a.Length==6 && a[4]==(ulong)count && count>=3:
                MatchBitZero((byte*)a[0],(int)a[1],(int*)a[2],(int*)a[3],count,(int*)a[5]);
                break;
            default: throw new InvalidOperationException("HOST_CELL_KERNEL_OR_SHAPE:"+name);
        }
    }

    static bool White(byte* p)=>p[0]>=225 && p[1]>=225 && p[2]>=225;
    static bool Ink(byte* p)=>p[0]>150 || p[1]>150 || p[2]>150;
    static bool Bright(byte* p)=>p[0]>=160 && p[1]>=160 && p[2]>=160;

    // Regions use a different six-int job layout from glyph cells.
    static void Region(byte* frame,int iw,int ih,int* j,float* r) {
        int kind=j[0],x=j[1],y=j[2],w=j[3],h=j[4];
        new Span<float>(r,4).Clear();
        if(x<0 || y<0 || w<=0 || h<=0 || w>iw-x || h>ih-y){r[0]=-1;return;}
        if(kind is 0 or 4 or 5) {
            int margin=kind==0?1:kind==4?3:2,hits=0,total=0;
            for(int yy=y+margin;yy<y+h-margin;yy++)
                for(int xx=x+margin;xx<x+w-margin;xx++) {
                    byte* v=frame+4*(yy*iw+xx);
                    if(kind==0?White(v):kind==4?Ink(v):v[0]>40 || v[1]>40 || v[2]>40) hits++;
                    total++;
                }
            r[0]=kind==4?hits:total>0?(float)hits/total:0;
        } else if(kind==1) {
            for(int side=0;side<4;side++) {
                bool horizontal=side<2;
                int pos=side==0?y:side==1?y+h:side==2?x:x+w;
                int begin=(horizontal?x:y)+3,end=(horizontal?x+w:y+h)-3;
                if(end<=begin) continue;
                for(int d=pos-2;d<=pos+2;d++) {
                    if(d<0 || d>=(horizontal?ih:iw)) continue;
                    int hits=0;
                    for(int z=begin;z<end;z++)
                        if(White(frame+4*(horizontal?d*iw+z:z*iw+d))) hits++;
                    r[side]=Math.Max(r[side],(float)hits/(end-begin));
                }
            }
        } else if(kind==2) {
            for(int d=Math.Max(0,x-1);d<=Math.Min(iw-1,x+2);d++) {
                int hits=0;
                for(int z=y;z<y+h;z++) if(White(frame+4*(z*iw+d))) hits++;
                r[0]=Math.Max(r[0],(float)hits/h);
            }
        } else if(kind==3) {
            var marks=new Bounds(w,h);
            for(int yy=Math.Max(0,j[5]);yy<h;yy++) for(int xx=0;xx<w;xx++) {
                byte* v=frame+4*((yy+y)*iw+xx+x);
                if(v[2]>170 && ((v[2]>1.6*v[1] && v[2]>1.6*v[0]) || (v[1]>140 && v[0]<110))) marks.Add(xx,yy);
            }
            r[0]=marks.Count<4?0:marks.W>1.6*marks.H?1:marks.H>1.2*marks.W?2:3;
            r[1]=marks.Count;
        }
    }

    struct Bounds
    {
        internal int X,Y,Right,Bottom,Count;
        internal readonly int W=>Right-X+1;
        internal readonly int H=>Bottom-Y+1;
        internal Bounds(int w,int h) {X=w;Y=h;Right=Bottom=-1;Count=0;}
        internal void Add(int x,int y) {
            X=Math.Min(X,x);Right=Math.Max(Right,x);
            Y=Math.Min(Y,y);Bottom=Math.Max(Bottom,y);
            Count++;
        }
    }

    // At 2x the source phases are exactly 0.75 and 0.25. These are the
    // four 11-bit weights from cubic_weight in dash.cu for those two phases.
    // No rounding between the horizontal and vertical passes.
    static int Cubic(int a,int b,int c,int d,int position)=>(position&1)==0
        ? -72*a+536*b+1800*c-216*d
        : -216*a+1800*b+536*c-72*d;

    static void Upscale(byte* pixels,Bounds rect,byte* dest,int* tmp,bool monochrome) {
        int w=rect.W,h=rect.H,stride=w*2;
        // w,h <= 70. This uses at most 9800 of the cell's 12800 scratch
        // ints. After the first pass the flood fill reinitializes its flags.
        for(int c=0;c<(monochrome?1:3);c++) {
            for(int y=0;y<h;y++) {
                byte* row=pixels+((rect.Y+y)*Band+rect.X)*3+c;
                for(int x=0;x<stride;x++) {
                    int ix=(x-1)>>1;
                    tmp[y*stride+x]=Cubic(row[Math.Max(0,ix-1)*3],row[Math.Max(0,ix)*3],
                        row[Math.Min(ix+1,w-1)*3],row[Math.Min(ix+2,w-1)*3],x);
                }
            }
            for(int y=0;y<h*2;y++) {
                int iy=(y-1)>>1;
                int* r0=tmp+Math.Max(0,iy-1)*stride;
                int* r1=tmp+Math.Max(0,iy)*stride;
                int* r2=tmp+Math.Min(iy+1,h-1)*stride;
                int* r3=tmp+Math.Min(iy+2,h-1)*stride;
                byte* dst=dest+((y+10)*Out+10)*3+c;
                for(int x=0;x<stride;x++,dst+=3) {
                    // 255 * (72+536+1800+216)^2 fits in a signed int.
                    int result=Cubic(r0[x],r1[x],r2[x],r3[x],y);
                    *dst=(byte)Math.Clamp((result+(1<<21))>>22,0,255);
                    if(monochrome) dst[1]=dst[2]=*dst;
                }
            }
        }
    }

    static bool RemoveEdges(byte* band,int w,int h) {
        bool changed=false;
        int* positions=stackalloc int[3];
        for(int side=0;side<4;side++) {
            bool horizontal=side<2,reverse=(side&1)!=0;
            int lines=horizontal?h:w,axis=horizontal?w:h;
            int step=horizontal?3:3*Band,row=horizontal?3*Band:3;
            int num=0,last=-1;
            for(int z=0;z<Math.Min(3,lines);z++) {
                int pos=reverse?lines-1-z:z,hits=0;
                for(int q=0;q<axis;q++) if(Ink(band+pos*row+q*step)) hits++;
                if(hits>=.9*axis){positions[num++]=pos;last=z;}
            }
            if(num==0 || last+3>lines) continue;
            bool blank=true;
            for(int z=last+1;z<last+3;z++) {
                int pos=reverse?lines-1-z:z;
                for(int q=0;q<axis;q++) if(Ink(band+pos*row+q*step)) blank=false;
            }
            if(!blank) continue;
            changed=true;
            for(int z=0;z<num;z++) for(int q=0;q<axis;q++) {
                byte* p=band+positions[z]*row+q*step;
                p[0]=p[1]=p[2]=0;
            }
        }
        return changed;
    }

    static Bounds Segments(byte* band,int w,int h,int* queue,int* m) {
        int* seen=queue+Area;
        new Span<int>(seen,Area).Clear();
        var box=new Bounds(w,h);
        for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
            int start=y*Band+x;
            if(!Ink(band+start*3)) continue;
            box.Add(x,y);
            if(x==0 || y==0 || x==w-1 || y==h-1) m[4]=1;
            if(seen[start]!=0) continue;
            int end=1;
            queue[0]=start;seen[start]=1;
            for(int head=0;head<end;head++) {
                int q=queue[head],px=q%Band,py=q/Band;
                for(int ny=Math.Max(0,py-1);ny<=Math.Min(py+1,h-1);ny++)
                    for(int nx=Math.Max(0,px-1);nx<=Math.Min(px+1,w-1);nx++) {
                        int index=ny*Band+nx;
                        if(seen[index]==0 && Ink(band+index*3)) {
                            seen[index]=1;
                            queue[end++]=index;
                        }
                    }
            }
            if(end>=6) m[3]++;
        }
        return box;
    }

    static void PrepareCell(byte* frame,int iw,int ih,int* j,byte* b,int* tmp,byte* image,int* m) {
        int x=checked(j[0]+j[4]),y=checked(j[1]+j[4]),w=checked(j[2]-2*j[4]),h=checked(j[3]-2*j[4]);
        if(j[5]>0) h=Math.Min(h,j[5]);
        new Span<int>(m,Meta).Clear();
        new Span<byte>(image,3*Image).Clear();
        if(w<=0 || h<=0 || w>Band || h>Band || x<0 || y<0 || w>iw-x || h>ih-y){m[0]=1;m[1]=2;return;}
        var box=new Bounds(w,h);
        for(int yy=0;yy<h;yy++) for(int xx=0;xx<w;xx++) {
            byte* src=frame+((y+yy)*iw+x+xx)*4;
            byte* dst=b+(yy*Band+xx)*3;
            dst[0]=src[0];dst[1]=src[1];dst[2]=src[2];
            if(Ink(dst)) box.Add(xx,yy);
        }
        if(box.Count<2){m[0]=1;return;}
        m[5]=box.W*2+20;m[6]=box.H*2+20;
        if(m[5]>Out || m[6]>Out){m[1]=2;return;}
        Upscale(b,box,image,tmp,false);
        if(RemoveEdges(b,w,h)) m[2]=1;
        box=Segments(b,w,h,tmp,m);
        if(box.Count<2){m[1]=1;return;}
        m[7]=box.W+10;m[8]=box.H+10;
        m[9]=box.W*2+20;m[10]=box.H*2+20;
        byte* clean=image+Image;
        for(int yy=0;yy<box.H;yy++) {
            byte* src=b+((box.Y+yy)*Band+box.X)*3;
            byte* dst=clean+((yy+5)*Out+5)*3;
            new ReadOnlySpan<byte>(src,box.W*3).CopyTo(new Span<byte>(dst,box.W*3));
            for(int xx=0;xx<box.W;xx++,src+=3)
                src[0]=src[1]=src[2]=Ink(src)?(byte)255:(byte)0;
        }
        Upscale(b,box,image+2*Image,tmp,true);
    }

    static void Templates(byte* img,int* m,byte* refs,int* specs,int count,float* output) {
        new Span<float>(output,count).Clear();
        if(m[0]!=0 || m[1]==2 || m[5]>Out || m[6]>Out) return;
        var box=new Bounds(m[5],m[6]);
        for(int y=0;y<m[6];y++) for(int x=0;x<m[5];x++)
            if(Ink(img+(y*Out+x)*3)) box.Add(x,y);
        if(box.Count==0) return;
        for(int i=0;i<count;i++) {
            int* s=specs+i*3;
            int rw=s[1],rh=s[2];
            if(rw<=0 || rh<=0 || s[0]<0) continue;
            double ratio=(double)rw/rh;
            if(Math.Abs((double)box.W/box.H-ratio)/ratio>.08) continue;
            int both=0,either=0;
            for(int y=0;y<rh;y++) for(int x=0;x<rw;x++) {
                bool a=Ink(img+((box.Y+y*box.H/rh)*Out+box.X+x*box.W/rw)*3);
                bool b=refs[s[0]+y*rw+x]>0;
                if(a&&b) both++;
                if(a||b) either++;
            }
            output[i]=(float)both/Math.Max(1,either);
        }
    }

    readonly record struct Linear(int Left,int Right,int W0,int W1);
    static Linear Weights(int pos,int source,int target,bool horizontal) {
        float f=(pos+.5f)*source/target-.5f;
        int i=(int)MathF.Floor(f);
        float alpha=f-i;
        if(horizontal && (i<0 || i>=source-1)) alpha=0;
        return new Linear(Math.Clamp(i,0,source-1),Math.Clamp(i+1,0,source-1),
            (int)MathF.Round((1-alpha)*2048),(int)MathF.Round(alpha*2048));
    }

    // BGR, channel-first. Retain the half-pixel resize and ties-to-even
    // coefficients used by the trained OCR model, including right padding.
    static void Normalize(byte* images,int* s,int width,float* output) {
        int w=s[2],h=s[3],rw=s[4];
        if(w<=0 || h<=0 || w>Out || h>Out || rw<=0 || rw>width || s[0]<0 || s[1] is <0 or >2)
            throw new InvalidOperationException("HOST_OCR_SHAPE");
        byte* p=images+checked((s[0]*3+s[1])*Image);
        Linear* cols=stackalloc Linear[rw];
        for(int x=0;x<rw;x++) cols[x]=Weights(x,w,rw,true);
        for(int y=0;y<48;y++) {
            var row=Weights(y,h,48,false);
            for(int c=0;c<3;c++) {
                float* dst=output+(c*48+y)*width;
                byte* row0=p+row.Left*Out*3+c;
                byte* row1=p+row.Right*Out*3+c;
                for(int x=0;x<rw;x++) {
                    var col=cols[x];
                    int a=row0[col.Left*3]*col.W0+row0[col.Right*3]*col.W1;
                    int b=row1[col.Left*3]*col.W0+row1[col.Right*3]*col.W1;
                    int value=(a*row.W0+b*row.W1+(1<<21))>>22;
                    dst[x]=(value/255f-.5f)/.5f;
                }
                new Span<float>(dst+rw,width-rw).Clear();
            }
        }
    }

    static double RoundScore(double value)=>Math.Round(value*100000,MidpointRounding.AwayFromZero)/100000;
    static void Decode(float* predictions,int batch,int steps,int chars,int* ids,float* scores,int* lengths) {
        for(int b=0;b<batch;b++) {
            int last=-1,n=0;
            double sum=0;
            for(int t=0;t<steps;t++) {
                float* row=predictions+checked((b*steps+t)*chars);
                int id=0;
                for(int c=1;c<chars;c++) if(row[c]>row[id]) id=c;
                if(id!=0 && id!=last) {
                    if(n>=64){n=-1;break;}
                    ids[64*b+n++]=id;
                    sum+=RoundScore(row[id]);
                }
                last=id;
            }
            lengths[b]=n;
            scores[b]=n>0?(float)RoundScore(sum/n):0;
        }
    }

    // Compare only with this frame's legend. The original and high-contrast
    // views have different contour tests; retain the two separate match bits.
    static bool SingleGlyph(int* m)=>m[0]==0 && m[1]==0 && m[3]==1 && m[4]==0;
    static Bounds BrightBounds(byte* band,int* job) {
        int w=job[2]-2,h=job[3]-2;
        var box=new Bounds(w,h);
        if(w<=0 || h<=0 || w>Band || h>Band) return new Bounds(0,0);
        for(int y=0;y<h;y++) for(int x=0;x<w;x++)
            if(Bright(band+(y*Band+x)*3)) box.Add(x,y);
        return box;
    }
    static bool Sample(byte* band,Bounds box,int x,int y)=>
        Bright(band+((box.Y+(2*y+1)*box.H/64)*Band+box.X+(2*x+1)*box.W/48)*3);

    static bool ZeroContour(byte* b,Bounds box) {
        for(int y=9;y<=22;y+=4) {
            bool left=false,right=false;
            for(int x=0;x<8;x++) {
                left|=Sample(b,box,x,y);
                right|=Sample(b,box,23-x,y);
            }
            if(!left || !right || Sample(b,box,12,y)) return false;
        }
        bool top=false,bottom=false;
        for(int y=0;y<7;y++) for(int x=9;x<=14;x++) {
            top|=Sample(b,box,x,y);
            bottom|=Sample(b,box,x,31-y);
        }
        return top && bottom;
    }

    static void SameZero(byte* bands,int* jobs,int* meta,int n,int* matches) {
        new Span<int>(matches,n).Clear();
        if(!SingleGlyph(meta+2*Meta)) return;
        byte* legend=bands+2*Area*3;
        var a=BrightBounds(legend,jobs+2*6);
        if(a.W<5 || a.H<8 || a.W>a.H || !ZeroContour(legend,a)) return;
        for(int i=0;i<n;i++) {
            if(!SingleGlyph(meta+Meta*i)) continue;
            byte* cell=bands+i*Area*3;
            var b=BrightBounds(cell,jobs+i*6);
            if(Math.Abs(a.W-b.W)>1 || Math.Abs(a.H-b.H)>1 || !ZeroContour(cell,b)) continue;
            int both=0,either=0;
            for(int y=0;y<32;y++) for(int x=0;x<24;x++) {
                bool v=Sample(legend,a,x,y),u=Sample(cell,b,x,y);
                if(v&&u) both++;
                if(v||u) either++;
            }
            if(either>60 && 100*both>=84*either) matches[i]=1;
        }
    }

    static bool Neutral(byte* p) {
        int lo=Math.Min(p[0],Math.Min(p[1],p[2]));
        return lo>=80 && Math.Max(p[0],Math.Max(p[1],p[2]))-lo<50;
    }

    // HavocReader checks each job against the frame height before dispatch.
    static bool Ring(byte* frame,int pitch,int* j,uint* rows,out Bounds box) {
        int w=j[2]-2,h=j[3]-2;
        box=new Bounds(w,h);
        if(w<=0 || h<=0 || w>Band || h>Band || j[0]<0 || j[1]<0 || j[0]>pitch-j[2]) return false;
        byte* img=frame+checked(4*((j[1]+1)*pitch+j[0]+1));
        for(int y=0;y<h;y++) for(int x=0;x<w;x++)
            if(Neutral(img+4*(y*pitch+x))) box.Add(x,y);
        if(box.X<=0 || box.Y<=0 || box.Right>=w-1 || box.Bottom>=h-1 || box.W<5 || box.H<8 ||
           box.H*4<box.W*5 || box.H>box.W*3) return false;
        bool top=false,bottom=false;
        for(int y=0;y<32;y++) {
            uint row=0;
            for(int x=0;x<24;x++)
                if(Neutral(img+4*((box.Y+y*box.H/32)*pitch+box.X+x*box.W/24))) row|=1u<<x;
            rows[y]=row;
            bool center=(row&(1u<<12))!=0;
            if(y>=11 && y<=20 && ((row&0x1ff)==0 || (row&0xff8000)==0 || center)) return false;
            if(center){top|=y<8;bottom|=y>=24;}
        }
        return top && bottom;
    }
    static uint Nearby(uint* rows,int y) {
        uint row=rows[y]|rows[Math.Max(0,y-1)]|rows[Math.Min(31,y+1)]|
                 rows[Math.Max(0,y-2)]|rows[Math.Min(31,y+2)];
        return row|(row>>1)|(row<<1)|(row>>2)|(row<<2)|(row>>3)|(row<<3);
    }

    static void MatchBitZero(byte* frame,int pitch,int* jobs,int* bitCells,int n,int* matches) {
        uint* legend=stackalloc uint[32];
        uint* obs=stackalloc uint[32];
        if(!Ring(frame,pitch,jobs+2*6,legend,out var a)) return;
        for(int i=0;i<n;i++) {
            if(bitCells[i]==0 || !Ring(frame,pitch,jobs+i*6,obs,out var b) ||
               Math.Abs(a.W-b.W)>1 || Math.Abs(a.H-b.H)>2) continue;
            int missedR=0,missedO=0,totalR=0,totalO=0;
            for(int y=0;y<32;y++) {
                totalR+=BitOperations.PopCount(legend[y]);
                totalO+=BitOperations.PopCount(obs[y]);
                missedR+=BitOperations.PopCount(legend[y]&~Nearby(obs,y));
                missedO+=BitOperations.PopCount(obs[y]&~Nearby(legend,y));
            }
            if(100*missedR<=5*totalR && 100*missedO<=5*totalO) matches[i]|=2;
        }
    }
}
