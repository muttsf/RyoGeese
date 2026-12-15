using Vortice.Direct3D;
using Vortice.Direct3D11;
using Vortice.DXGI;
using static Vortice.Direct3D11.D3D11;
using static Vortice.DXGI.DXGI;

namespace GpuDash;

internal sealed class TextureBridge:IDisposable
{
    internal readonly ID3D11Device Device;
    internal readonly ID3D11DeviceContext Context;
    internal readonly int DeviceIndex;
    ID3D11Texture2D? staging;
    internal readonly string AdapterName;
    internal TextureBridge() {
        using var factory=CreateDXGIFactory1<IDXGIFactory1>();
        var devices=new List<GraphicsBackend.Adapter>();
        for(uint i=0;factory.EnumAdapters1(i,out var a).Success;i++) {
            using(a) {
                var d=a.Description1;
                if((d.Flags&AdapterFlags.Software)==0)
                    devices.Add(new((int)i,d.VendorId,(ulong)d.DedicatedVideoMemory));
            }
        }
        GraphicsBackend.Configure(devices);
        int index=GraphicsBackend.Current.Adapter.Index;
        factory.EnumAdapters1((uint)index,out var adapter).CheckError();
        using(adapter) {
            AdapterName=adapter.Description1.Description;
            if(GraphicsBackend.Host)DeviceIndex=index;
            else {
                Cuda.Check(Cuda.cudaD3D11GetDevice(out DeviceIndex,adapter.NativePointer));
                Cuda.Check(Cuda.cudaSetDevice(DeviceIndex));
            }
            D3D11CreateDevice(adapter,DriverType.Unknown,DeviceCreationFlags.BgraSupport,
                new[]{FeatureLevel.Level_11_1,FeatureLevel.Level_11_0},out Device,out _,out Context).CheckError();
            using var multithread=Context.QueryInterface<ID3D11Multithread>();
            multithread.SetMultithreadProtected(true);
        }
    }
    internal ID3D11Texture2D Texture(int width,int height)=>Device.CreateTexture2D(new Texture2DDescription {
        Width=(uint)width,Height=(uint)height,MipLevels=1,ArraySize=1,Format=Format.B8G8R8A8_UNorm,
        SampleDescription=new SampleDescription(1,0),Usage=ResourceUsage.Default,
        BindFlags=BindFlags.RenderTarget | BindFlags.ShaderResource,CPUAccessFlags=CpuAccessFlags.None });
    // Register once for a reusable owned texture. WGC surfaces are borrowed and never registered.
    internal RegisteredTexture Register(ID3D11Texture2D texture)=>new(this,texture);
    // Only the lease owner calls this. Once located, the bank supplies just the panel.
    // Staging is shared by the three slots, and is never mapped by the WGC callback.
    internal unsafe void Readback(ID3D11Texture2D source,DeviceBuffer pixels,int width,int height) {
        var desc=source.Description;
        if(desc.Width!=width||desc.Height!=height||desc.Format!=Format.B8G8R8A8_UNorm)
            throw new ArgumentException("READBACK_TEXTURE_SHAPE");
        if(staging==null||staging.Description.Width!=width||staging.Description.Height!=height) {
            desc.Usage=ResourceUsage.Staging;
            desc.BindFlags=BindFlags.None;
            desc.CPUAccessFlags=CpuAccessFlags.Read;
            var next=Device.CreateTexture2D(desc);
            staging?.Dispose();staging=next;
        }
        Context.CopyResource(staging,source);
        Context.Map(staging,0,MapMode.Read,Vortice.Direct3D11.MapFlags.None,out var mapped).CheckError();
        try {
            int row=checked(width*4);
            if(mapped.DataPointer==0||mapped.RowPitch<row)throw new InvalidOperationException("READBACK_PITCH");
            for(int y=0;y<height;y++)
                Buffer.MemoryCopy((byte*)mapped.DataPointer+(long)y*mapped.RowPitch,
                                  (byte*)pixels.Pointer+y*row,row,row);
        } finally {Context.Unmap(staging,0);}
    }
    public void Dispose() {staging?.Dispose();Context.Dispose();Device.Dispose();}
}
internal sealed class RegisteredTexture:IDisposable
{
    readonly ID3D11Texture2D texture;
    nint resource;
    readonly TextureBridge bridge;
    internal RegisteredTexture(TextureBridge bridge,ID3D11Texture2D texture) {
        this.bridge=bridge;this.texture=texture;
        if(!GraphicsBackend.Host)Cuda.Check(Cuda.cudaGraphicsD3D11RegisterResource(out resource,texture.NativePointer,0));
    }
    internal void CopyTo(DeviceBuffer pixels,int width,int height) {
        if(width<=0 || height<=0 || pixels.Bytes<(nuint)(width*height*4L))throw new ArgumentException("GPU_TEXTURE_BOUNDS");
        if(GraphicsBackend.Host){bridge.Readback(texture,pixels,width,height);return;}
        Cuda.Check(Cuda.cudaGraphicsMapResources(1,ref resource,0));
        try {
            Cuda.Check(Cuda.cudaGraphicsSubResourceGetMappedArray(out nint array,resource,0,0));
            Cuda.Check(Cuda.cudaMemcpy2DFromArray(pixels.Pointer,(nuint)(width*4),array,0,0,(nuint)(width*4),(nuint)height,3));
        } finally {Cuda.Check(Cuda.cudaGraphicsUnmapResources(1,ref resource,0));}
    }
    public void Dispose() {if(resource!=0) {nint r=resource;resource=0;Cuda.Check(Cuda.cudaGraphicsUnregisterResource(r));} }
}
