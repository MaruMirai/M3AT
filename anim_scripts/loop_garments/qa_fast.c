/* The QA's inner loops (qa_lib.py builds and calls this): a z-buffer, ray casts and nearest distances, brute force. */
#include <math.h>
#include <stdlib.h>

/* P: n x 3 in screen space (x right, y down, both in pixels; z towards the viewer). Fills, per pixel, the front
   triangle (-1: none), its z, and the point's shares of corners 1 and 2. Both sides are drawn, as in the game. */
void raster(const double *P, const int *T, int nt, int W, int H, int *fid, float *zb, float *b1, float *b2) {
    for (int i = 0; i < W * H; i++) { fid[i] = -1; zb[i] = -1e9f; }
    for (int k = 0; k < nt; k++) {
        const double *a = P + 3 * T[3 * k], *b = P + 3 * T[3 * k + 1], *c = P + 3 * T[3 * k + 2];
        double d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]);
        if (fabs(d) < 1e-9) continue;
        double x0 = fmin(a[0], fmin(b[0], c[0])), x1 = fmax(a[0], fmax(b[0], c[0]));
        double y0 = fmin(a[1], fmin(b[1], c[1])), y1 = fmax(a[1], fmax(b[1], c[1]));
        int ix0 = (int)fmax(0, floor(x0 - .5)), ix1 = (int)fmin(W - 1, ceil(x1)), iy0 = (int)fmax(0, floor(y0 - .5)), iy1 = (int)fmin(H - 1, ceil(y1));
        for (int y = iy0; y <= iy1; y++) for (int x = ix0; x <= ix1; x++) {
            double px = x + .5 - a[0], py = y + .5 - a[1];
            double u = (px * (c[1] - a[1]) - (c[0] - a[0]) * py) / d, v = ((b[0] - a[0]) * py - px * (b[1] - a[1])) / d;
            if (u < -1e-9 || v < -1e-9 || u + v > 1 + 1e-9) continue;
            double z = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2]);
            int i = y * W + x;
            if (z > zb[i]) { zb[i] = (float)z; fid[i] = k; b1[i] = (float)u; b2[i] = (float)v; }
        }
    }
}

/* For each ray (O + s D, s from 0 to len) the first triangle met: hit (-1: none), its s. */
void rays(const double *O, const double *D, const double *len, int n, const double *V, const int *T, int nt, int *hit, double *hs) {
    for (int r = 0; r < n; r++) {
        const double *o = O + 3 * r, *d = D + 3 * r;
        hit[r] = -1; hs[r] = len[r];
        for (int k = 0; k < nt; k++) {
            const double *a = V + 3 * T[3 * k], *b = V + 3 * T[3 * k + 1], *c = V + 3 * T[3 * k + 2];
            double e1[3], e2[3], p[3], t[3], q[3];
            for (int i = 0; i < 3; i++) { e1[i] = b[i] - a[i]; e2[i] = c[i] - a[i]; t[i] = o[i] - a[i]; }
            p[0] = d[1] * e2[2] - d[2] * e2[1]; p[1] = d[2] * e2[0] - d[0] * e2[2]; p[2] = d[0] * e2[1] - d[1] * e2[0];
            double det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2];
            if (fabs(det) < 1e-14) continue;
            double u = (t[0] * p[0] + t[1] * p[1] + t[2] * p[2]) / det;
            if (u < -1e-7 || u > 1 + 1e-7) continue;
            q[0] = t[1] * e1[2] - t[2] * e1[1]; q[1] = t[2] * e1[0] - t[0] * e1[2]; q[2] = t[0] * e1[1] - t[1] * e1[0];
            double v = (d[0] * q[0] + d[1] * q[1] + d[2] * q[2]) / det;
            if (v < -1e-7 || u + v > 1 + 1e-7) continue;
            double s = (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) / det;
            if (s >= 0 && s < hs[r]) { hs[r] = s; hit[r] = k; }
        }
    }
}

static double dot(const double *a, const double *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

/* Each point's nearest triangle, the distance, and the nearest place's shares of corners 1 and 2 (Ericson's). */
void nearest(const double *Q, int n, const double *V, const int *T, int nt, int *tri, double *dist, double *s1, double *s2) {
    for (int r = 0; r < n; r++) {
        const double *p = Q + 3 * r;
        double best = 1e30;
        for (int k = 0; k < nt; k++) {
            const double *a = V + 3 * T[3 * k], *b = V + 3 * T[3 * k + 1], *c = V + 3 * T[3 * k + 2];
            double ab[3], ac[3], ap[3], bp[3], cp[3], v, w;
            for (int i = 0; i < 3; i++) { ab[i] = b[i] - a[i]; ac[i] = c[i] - a[i]; ap[i] = p[i] - a[i]; bp[i] = p[i] - b[i]; cp[i] = p[i] - c[i]; }
            double d1 = dot(ab, ap), d2 = dot(ac, ap), d3 = dot(ab, bp), d4 = dot(ac, bp), d5 = dot(ab, cp), d6 = dot(ac, cp);
            double vc = d1 * d4 - d3 * d2, vb = d5 * d2 - d1 * d6, va = d3 * d6 - d5 * d4;
            if (d1 <= 0 && d2 <= 0) { v = 0; w = 0; }
            else if (d3 >= 0 && d4 <= d3) { v = 1; w = 0; }
            else if (vc <= 0 && d1 >= 0 && d3 <= 0) { v = d1 / (d1 - d3); w = 0; }
            else if (d6 >= 0 && d5 <= d6) { v = 0; w = 1; }
            else if (vb <= 0 && d2 >= 0 && d6 <= 0) { v = 0; w = d2 / (d2 - d6); }
            else if (va <= 0 && d4 - d3 >= 0 && d5 - d6 >= 0) { w = (d4 - d3) / (d4 - d3 + d5 - d6); v = 1 - w; }
            else { double den = va + vb + vc; if (fabs(den) < 1e-30) continue; v = vb / den; w = vc / den; }
            double e[3];
            for (int i = 0; i < 3; i++) e[i] = ap[i] - v * ab[i] - w * ac[i];
            double q = dot(e, e);
            if (q < best) { best = q; tri[r] = k; s1[r] = v; s2[r] = w; }
        }
        dist[r] = sqrt(best);
    }
}
