// SPDX-License-Identifier: GPL-3.0-only
namespace GpuDash;

// CPU implementation of the locator and BGRA utility kernels in dash.cu.
// Arguments and temporary storage are owned by the same callers as on CUDA.
internal static unsafe class HostLocator
{
    const int MaxWidth = 4096, MaxHeight = 2304;
    const int SolidCap = 32, RingCap = 128, BarCap = 256, FitCap = 16;
    const int Bars = SolidCap + RingCap;

    static Span<T> Buffer<T>(ulong address, int length) where T : unmanaged
    {
        if (address == 0) throw new ArgumentException("HOST_LOCATOR_NULL_BUFFER");
        return new Span<T>((void*)address, length);
    }

    static void Require(bool valid)
    {
        if (!valid) throw new ArgumentException("HOST_LOCATOR_INPUT_BOUNDS");
    }

    static int Pixels(ulong width, ulong height)
    {
        Require(width is > 0 and <= MaxWidth && height is > 0 and <= MaxHeight);
        return (int)(width * height);
    }

    internal static void Run(string name, int count, ulong[] a)
    {
        Require(count > 0);
        switch (name)
        {
            case "checksum":
                Require(a.Length == 3 && a[1] == (ulong)count && count <= MaxWidth * MaxHeight);
                Checksum(Buffer<byte>(a[0], count * 4), Buffer<uint>(a[2], 4));
                break;
            case "white_init":
                Require(a.Length == 4 && a[1] == (ulong)count && count <= MaxWidth * MaxHeight);
                Init(Buffer<byte>(a[0], count * 4), Buffer<int>(a[2], count), Buffer<int>(a[3], count * 5));
                break;
            case "white_join":
                Require(a.Length == 3 && Pixels(a[0], a[1]) == count);
                Join((int)a[0], Buffer<int>(a[2], count));
                break;
            case "white_stats":
                Require(a.Length == 4 && Pixels(a[0], a[1]) == count);
                Stats((int)a[0], Buffer<int>(a[2], count), Buffer<int>(a[3], count * 5));
                break;
            case "marker_candidates":
                Require(a.Length == 4 && a[0] == (ulong)count && count <= MaxWidth * MaxHeight);
                Candidates(Buffer<int>(a[1], count * 5), Buffer<int>(a[2], 3), Buffer<double>(a[3], (Bars + BarCap) * 5));
                break;
            case "locate":
                Require(a.Length == 6 && count == SolidCap * RingCap);
                Pixels(a[2], a[3]);
                Locate(Buffer<int>(a[0], 3), Buffer<double>(a[1], (Bars + BarCap) * 5),
                    (int)a[2], (int)a[3], Buffer<int>(a[4], 2), Buffer<double>(a[5], FitCap * 5));
                break;
            case "crop_gpu":
                Require(a.Length == 8 && Pixels(a[5], a[6]) * 4 == count);
                int bytes = Pixels(a[1], a[2]) * 4;
                Require(a[5] <= a[1] && a[6] <= a[2] && a[3] <= a[1] - a[5] && a[4] <= a[2] - a[6]);
                var image = Buffer<byte>(a[0], bytes);
                var tile = Buffer<byte>(a[7], count);
                int pitch = (int)a[1] * 4, row = (int)a[5] * 4, start = (int)a[4] * pitch + (int)a[3] * 4;
                for (int y = 0; y < (int)a[6]; y++)
                    image.Slice(start + y * pitch, row).CopyTo(tile.Slice(y * row, row));
                break;
            default:
                throw new ArgumentException("HOST_LOCATOR_UNKNOWN_KERNEL:" + name);
        }
    }

    static void Checksum(ReadOnlySpan<byte> image, Span<uint> sums)
    {
        for (int i = 0; i < image.Length; i += 4)
            for (int channel = 0; channel < 4; channel++)
                sums[channel] = unchecked(sums[channel] + image[i + channel]);
    }

    static void Init(ReadOnlySpan<byte> p, Span<int> parent, Span<int> stats)
    {
        for (int i = 0; i < parent.Length; i++)
        {
            int k = i * 4, s = i * 5;
            parent[i] = p[k] >= 225 && p[k + 1] >= 225 && p[k + 2] >= 225 ? i : -1;
            stats[s] = stats[s + 1] = int.MaxValue;
            stats[s + 2] = stats[s + 3] = -1;
            stats[s + 4] = 0;
        }
    }

    static int Root(Span<int> parent, int i)
    {
        while (parent[i] != i)
        {
            parent[i] = parent[parent[i]];
            i = parent[i];
        }
        return i;
    }

    // Serial union preserves the CUDA rule that the lowest pixel index wins.
    static void Join(int width, Span<int> parent)
    {
        for (int i = 0; i < parent.Length; i++)
        {
            if (parent[i] < 0) continue;
            int above = i - width;
            // Row-major order: when the upper neighbour is white, it is
            // already connected to all the other visited white neighbours.
            if (above >= 0 && parent[above] >= 0)
            {
                parent[i] = parent[above];
                continue;
            }
            int x = i % width;
            if (x > 0 && parent[i - 1] >= 0) parent[i] = parent[i - 1];
            else if (x > 0 && above >= 0 && parent[above - 1] >= 0) parent[i] = parent[above - 1];
            if (above < 0 || x + 1 == width || parent[above + 1] < 0) continue;
            // Only an upper-right diagonal can bridge two disjoint sets here.
            int a = Root(parent, i), b = Root(parent, above + 1);
            parent[Math.Max(a, b)] = Math.Min(a, b);
        }
    }

    static void Stats(int width, Span<int> parent, Span<int> stats)
    {
        for (int i = 0; i < parent.Length; i++)
        {
            if (parent[i] < 0) continue;
            // Parents only point backwards; earlier pixels are compressed.
            int root = parent[parent[i]];
            parent[i] = root;
            int s = root * 5, x = i % width, y = i / width;
            stats[s] = Math.Min(stats[s], x);
            stats[s + 1] = Math.Min(stats[s + 1], y);
            stats[s + 2] = Math.Max(stats[s + 2], x);
            stats[s + 3] = Math.Max(stats[s + 3], y);
            stats[s + 4]++;
        }
    }

    static void Candidates(ReadOnlySpan<int> stats, Span<int> counts, Span<double> candidates)
    {
        for (int s = 0; s < stats.Length; s += 5)
        {
            if (stats[s + 4] < 8) continue;
            int w = stats[s + 2] - stats[s] + 1, h = stats[s + 3] - stats[s + 1] + 1;
            if (w < 2 || h < 2 || w > 50 || h > 50) continue;
            double fill = (double)stats[s + 4] / (w * h);
            int type, offset, cap;
            if (w >= 5 && w <= 32 && Math.Abs(w - h) <= 1 && fill > .95)
                (type, offset, cap) = (0, 0, SolidCap);
            else if (Math.Abs(w - h) <= 2 && fill > .3 && fill < .7)
                (type, offset, cap) = (1, SolidCap, RingCap);
            else if (w > h * 2 && fill > .9)
                (type, offset, cap) = (2, Bars, BarCap);
            else continue;
            // Keep counting overflow so Locate rejects the entire frame.
            int index = counts[type]++;
            if ((uint)index >= (uint)cap) continue;
            int c = (offset + index) * 5;
            candidates[c] = stats[s] + (w - 1) / 2.0;
            candidates[c + 1] = stats[s + 1] + (h - 1) / 2.0;
            candidates[c + 2] = w;
            candidates[c + 3] = h;
            candidates[c + 4] = fill;
        }
    }

    static void Locate(ReadOnlySpan<int> counts, ReadOnlySpan<double> c, int width, int height,
                       Span<int> results, Span<double> output)
    {
        if ((uint)counts[0] > SolidCap || (uint)counts[1] > RingCap || (uint)counts[2] > BarCap)
        {
            results[1] = 1;
            return;
        }
        for (int i = 0; i < counts[0] * counts[1]; i++)
        {
            int a = 5 * (i / counts[1]), b = 5 * (SolidCap + i % counts[1]);
            double guess = c[a + 2] / 8.0;
            double l = c[a] - 12 * guess, t = c[a + 1] - 10 * guess;
            if (Math.Abs(c[b] - (l + 408 * guess)) > 14 || Math.Abs(c[b + 1] - (t + 40 * guess)) > 14) continue;
            double s0 = (c[b] - c[a]) / 396;
            if (s0 < .5 || s0 > 4) continue;
            l = c[a] - 12 * s0;
            t = c[a + 1] - 10 * s0;
            for (int variant = 0; variant < 2; variant++)
            {
                double bx = variant == 0 ? 566 : 424;
                for (int j = 0; j < counts[2]; j++)
                {
                    int d = 5 * (Bars + j);
                    if (Math.Abs(c[d] - (l + bx * s0)) > 14 || Math.Abs(c[d + 1] - (t + 292.5 * s0)) > 14) continue;
                    for (int k = 0; k < counts[2]; k++)
                    {
                        int e = 5 * (Bars + k);
                        if (k == j || Math.Abs(c[e] - (l + bx * s0)) > 14 || Math.Abs(c[e + 1] - (t + 298.5 * s0)) > 14) continue;
                        Fit(c, a, b, d, e, variant, bx, width, height, results, output);
                    }
                }
            }
        }
    }

    static void Fit(ReadOnlySpan<double> c, int a, int b, int d, int e, int variant, double bx,
                    int width, int height, Span<int> results, Span<double> output)
    {
        ReadOnlySpan<double> xx = stackalloc double[] { 12, 408, bx, bx };
        ReadOnlySpan<double> yy = stackalloc double[] { 10, 40, 292.5, 298.5 };
        ReadOnlySpan<double> ox = stackalloc double[] { c[a], c[b], c[d], c[e] };
        ReadOnlySpan<double> oy = stackalloc double[] { c[a + 1], c[b + 1], c[d + 1], c[e + 1] };
        double mx = (12 + 408 + bx + bx) / 4, my = (10 + 40 + 292.5 + 298.5) / 4;
        double mo = (ox[0] + ox[1] + ox[2] + ox[3]) / 4, mp = (oy[0] + oy[1] + oy[2] + oy[3]) / 4;
        double num = 0, den = 0;
        for (int q = 0; q < 4; q++)
        {
            double x = xx[q] - mx, y = yy[q] - my;
            num += x * (ox[q] - mo) + y * (oy[q] - mp);
            den += x * x + y * y;
        }
        double scale = num / den, left = mo - scale * mx, top = mp - scale * my, residual = 0;
        for (int q = 0; q < 4; q++)
            residual = Math.Max(residual, Math.Max(Math.Abs(left + scale * xx[q] - ox[q]),
                                                  Math.Abs(top + scale * yy[q] - oy[q])));
        double panelWidth = variant == 0 ? 578 : 436;
        if (residual > 2 || left < 0 || top < 0 || left + panelWidth * scale > width || top + 306 * scale > height) return;
        int index = results[0]++;
        if ((uint)index >= FitCap) { results[1] = 1; return; }
        int start = index * 5;
        output[start] = scale;
        output[start + 1] = left;
        output[start + 2] = top;
        output[start + 3] = variant;
        output[start + 4] = residual;
    }
}
