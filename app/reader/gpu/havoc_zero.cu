// SPDX-License-Identifier: GPL-3.0-only
// Compare a single visible glyph with the panel's visible zero in the same frame.
__device__ bool bright(const unsigned char* band, int x, int y) {
    const unsigned char* b=band+3*(80*y+x);
    return min(b[0],min(b[1],b[2]))>=160;
}
struct Bounds {int x,y,w,h;};
__device__ Bounds bounds(const unsigned char* band,int w,int h) {
    int xmin=w,ymin=h,xmax=-1,ymax=-1;
    for(int y=0;y<h;y++) for(int x=0;x<w;x++) if(bright(band,x,y)) {
        xmin=min(xmin,x);ymin=min(ymin,y);xmax=max(xmax,x);ymax=max(ymax,y);
    }
    return {xmin,ymin,xmax-xmin+1,ymax-ymin+1};
}
__device__ bool sample(const unsigned char* b,Bounds r,int x,int y) {
    return bright(b,r.x+((2*x+1)*r.w)/48,r.y+((2*y+1)*r.h)/64);
}
// A narrow, closed counter with ink on both sides of the same empty centre.
__device__ bool zeroContour(const unsigned char* b,Bounds r) {
    for(int y=9;y<=22;y+=4) {
        bool left=false,right=false;
        for(int x=0;x<8;x++){
            left|=sample(b,r,x,y);
            right|=sample(b,r,23-x,y);
        }
        if(!left || !right || sample(b,r,12,y))return false;
    }
    bool top=false,bottom=false;
    for(int y=0;y<7;y++)for(int x=9;x<=14;x++) {
        top|=sample(b,r,x,y);bottom|=sample(b,r,x,31-y);
    }
    return top && bottom;
}
extern "C" __global__ void same_zero(const unsigned char* bands,const int* jobs,const int* meta,int n,int* matches) {
    int i=blockDim.x*blockIdx.x+threadIdx.x;
    if(i>=n)return;
    matches[i]=0;
    const int ref=2;
    if(meta[12*i]||meta[12*i+1]||meta[12*i+3]!=1||meta[12*i+4]||
       meta[12*ref]||meta[12*ref+1]||meta[12*ref+3]!=1||meta[12*ref+4])return;
    const unsigned char* a=bands+3*80*80*ref;
    const unsigned char* b=bands+3*80*80*i;
    Bounds ra=bounds(a,jobs[6*ref+2]-2,jobs[6*ref+3]-2);
    Bounds rb=bounds(b,jobs[6*i+2]-2,jobs[6*i+3]-2);
    if(ra.w<5||ra.h<8||ra.w>ra.h||abs(ra.w-rb.w)>1||abs(ra.h-rb.h)>1)return;
    if(!zeroContour(a,ra)||!zeroContour(b,rb))return;
    int both=0,either=0;
    for(int y=0;y<32;y++)for(int x=0;x<24;x++){
        bool l=sample(a,ra,x,y),r=sample(b,rb,x,y);
        both+=l&&r;either+=l||r;
    }
    // A one-pixel shift in glyph width or height changes the normalized mask.
    matches[i]=either>60 && 100*both>=84*either;
}

// Boolean cells show 0, 1 or ?. Use the original antialiased strokes when the
// high-contrast OCR mask breaks up a thin zero. Compare to this frame's legend.
__device__ bool neutralStroke(const unsigned char* p) {
    int lo=min(p[0],min(p[1],p[2])),hi=max(p[0],max(p[1],p[2]));
    return lo>=80 && hi-lo<50;
}
__device__ bool ringMask(const unsigned char* frame,int pitch,const int* job,
                         unsigned int* rows,int& width,int& height) {
    int w=job[2]-2,h=job[3]-2;
    const unsigned char* tile=frame+4*((job[1]+1)*pitch+job[0]+1);
    int xmin=w,ymin=h,xmax=-1,ymax=-1;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)if(neutralStroke(tile+4*(y*pitch+x))) {
        xmin=min(xmin,x);xmax=max(xmax,x);ymin=min(ymin,y);ymax=max(ymax,y);
    }
    width=xmax-xmin+1;height=ymax-ymin+1;
    if(xmin<=0||ymin<=0||xmax>=w-1||ymax>=h-1||width<5||height<8||
       height*4<width*5||height>width*3)return false;
    bool top=false,bottom=false;
    for(int y=0;y<32;y++) {
        unsigned int row=0;
        for(int x=0;x<24;x++)
            if(neutralStroke(tile+4*((ymin+y*height/32)*pitch+xmin+x*width/24)))row|=1u<<x;
        rows[y]=row;
        if(y>=11&&y<=20 && (!(row&0x1ff)||!(row&0xff8000)||(row&(1u<<12))))return false;
        if(row&(1u<<12)){top|=y<8;bottom|=y>=24;}
    }
    return top&&bottom;
}
__device__ unsigned int nearby(const unsigned int* rows,int y) {
    // About one source pixel on the 10 by 17 pixel retail glyph.
    unsigned int row=rows[y]|rows[max(0,y-1)]|rows[min(31,y+1)]|
                     rows[max(0,y-2)]|rows[min(31,y+2)];
    return row|(row>>1)|(row<<1)|(row>>2)|(row<<2)|(row>>3)|(row<<3);
}
extern "C" __global__ void match_bit_zero(const unsigned char* frame,int pitch,const int* jobs,
                                          const int* bitCells,int n,int* matches) {
    int i=blockDim.x*blockIdx.x+threadIdx.x;
    if(i>=n||!bitCells[i])return;
    unsigned int ref[32],obs[32];int rw,rh,ow,oh;
    if(!ringMask(frame,pitch,jobs+2*6,ref,rw,rh)||
       !ringMask(frame,pitch,jobs+6*i,obs,ow,oh)||abs(rw-ow)>1||abs(rh-oh)>2)return;
    int missedR=0,missedO=0,totalR=0,totalO=0;
    for(int y=0;y<32;y++){
        totalR+=__popc(ref[y]);totalO+=__popc(obs[y]);
        missedR+=__popc(ref[y]&~nearby(obs,y));missedO+=__popc(obs[y]&~nearby(ref,y));
    }
    if(100*missedR<=5*totalR && 100*missedO<=5*totalO)matches[i]|=2;
}
